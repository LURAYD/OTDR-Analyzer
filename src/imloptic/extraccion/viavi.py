from __future__ import annotations

import os
import re
from pypdf import PdfReader

from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import (
    NUM_RE,
    clasificar_evento_por_valores,
    limpiar_texto,
    parsear_numero,
    parsear_numero_con_estimado,
    pulso_a_ns,
    tiempo_a_segundos,
)


def _extraer_tokens_xy(pagina) -> list[dict]:
    """Extrae tokens con coordenadas aproximadas usando pypdf visitor_text."""
    tokens: list[dict] = []

    def visitor(text, cm, tm, font_dict, font_size):
        t = limpiar_texto(text).strip()
        if not t:
            return
        x0 = float(tm[4])
        y = float(tm[5])
        fs = float(font_size) if font_size else 8.0
        # Estimación de ancho para centrar mejor la proyección en x
        ancho = max(len(t) * fs * 0.45, 4.0)
        tokens.append({"x0": x0, "xc": x0 + ancho / 2.0, "y": y, "text": t})

    pagina.extract_text(visitor_text=visitor)
    return tokens


def _agrupar_por_y(tokens: list[dict], tol_y: float = 3.5) -> list[list[dict]]:
    if not tokens:
        return []
    ordenados = sorted(tokens, key=lambda t: (t["y"], t["x0"]))
    filas: list[list[dict]] = []
    fila_actual: list[dict] = [ordenados[0]]
    y_ref = ordenados[0]["y"]
    for tok in ordenados[1:]:
        if abs(tok["y"] - y_ref) <= tol_y:
            fila_actual.append(tok)
        else:
            filas.append(sorted(fila_actual, key=lambda t: t["x0"]))
            fila_actual = [tok]
            y_ref = tok["y"]
    if fila_actual:
        filas.append(sorted(fila_actual, key=lambda t: t["x0"]))
    return filas


def _fusionar_tildes(fila: list[dict]) -> list[dict]:
    """Si '~' aparece como token separado, lo une al número siguiente."""
    out: list[dict] = []
    pendiente_tilde = False
    for tok in fila:
        if tok["text"] == "~":
            pendiente_tilde = True
            continue
        if pendiente_tilde:
            tok = dict(tok)
            tok["text"] = "~" + tok["text"]
            pendiente_tilde = False
        out.append(tok)
    return out


def _parsear_pagina_viavi(pagina, texto_p1: str, ruta: str) -> Medicion | None:
    texto_pag = limpiar_texto(pagina.extract_text() or "")
    if "Evento" not in texto_pag or "Config." not in texto_pag:
        return None

    # Identificación general (combinando pág 1 y pág actual)
    ref_txt = texto_pag + "\n" + texto_p1

    m_sn = re.search(r"SmartOTDR\s*\(S/N\s*([^)]+)\)", texto_pag)
    serie = m_sn.group(1).strip() if m_sn else ""
    m_mod = re.search(r"(E\d+[A-Z0-9]*)\s*\(S/N", texto_pag)
    modelo = f"VIAVI SmartOTDR {m_mod.group(1)}" if m_mod else "VIAVI SmartOTDR"

    m_fecha = re.search(r"Fecha\s*:\s*(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})", texto_pag)
    fecha = m_fecha.group(1).strip() if m_fecha else ""

    # Metadatos por coordenadas o regex en texto de página
    m_cable = re.search(r"ID Cable\s*:\s*([^\n]+)", texto_pag)
    cable = m_cable.group(1).strip() if m_cable else ""
    # En pypdf, ID Cable/Fibra a veces salen en líneas separadas; usamos coordenadas de la cabecera
    tokens = _extraer_tokens_xy(pagina)
    filas = _agrupar_por_y(tokens)

    origen, extremo, fibra, operario = "", "", "", ""
    for f in filas:
        txt_f = " ".join(t["text"] for t in f)
        if "ID Fibra" in txt_f and "ID Cable" not in txt_f:
            pass
    # Extracción robusta de cabecera superior usando pares clave-valor cercanos en y
    for idx_f, f in enumerate(filas):
        for idx_t, t in enumerate(f):
            if t["text"].startswith("ID Cable") and idx_t + 1 < len(f):
                pass

    # Regex limpia sobre texto_pag para campos VIAVI estándar
    def _campo_linea(label: str) -> str:
        for i_f, f in enumerate(filas):
            for t in f:
                if label in t["text"]:
                    # Buscar valor en la misma fila a la derecha antes del siguiente label
                    vals = [
                        x["text"]
                        for x in f
                        if x["x0"] > t["x0"] + 20 and ":" not in x["text"]
                        and not any(k in x["text"] for k in ("ID ", "Origen", "Fin", "Técnico", "ID Puesto"))
                    ]
                    if vals and not cable:
                        pass
        return ""

    # Extracción directa de fila por y en cabecera VIAVI
    for f in filas:
        if any("ID Cable" in t["text"] for t in f):
            # Buscar valor de cable (x entre 300 y 550) y fibra (x > 600)
            c_parts = [t["text"] for t in f if 290 <= t["x0"] <= 550 and "ID" not in t["text"]]
            f_parts = [t["text"] for t in f if t["x0"] >= 620 and "ID" not in t["text"]]
            if c_parts:
                cable = " ".join(c_parts)
            if f_parts:
                fibra = " ".join(f_parts)
        elif any(t["text"].startswith("Origen") for t in f):
            o_parts = [t["text"] for t in f if 290 <= t["x0"] <= 580 and "Origen" not in t["text"] and "Fin" not in t["text"]]
            e_parts = [t["text"] for t in f if t["x0"] >= 640 and "Fin" not in t["text"]]
            if o_parts:
                origen = " ".join(o_parts)
            if e_parts:
                extremo = " ".join(e_parts)
        elif any("Técnico" in t["text"] for t in f):
            op_parts = [t["text"] for t in f if t["x0"] >= 620 and "Técnico" not in t["text"]]
            if op_parts:
                operario = " ".join(op_parts)

    # Config: "OTDR EXPERT 1310nm 100ns 20km 2.5m 30.0s 1.46750(G652 G657) -79.0 dB"
    m_lam = re.search(r"(\d{3,4})\s*nm", texto_pag)
    lambda_nm = int(m_lam.group(1)) if m_lam else 1310

    m_pulso = re.search(rf"({NUM_RE})\s*(ns|\u00b5s|us)\s+({NUM_RE})\s*km", texto_pag)
    if m_pulso:
        pulso_ns = pulso_a_ns(parsear_numero(m_pulso.group(1)) or 0.0, m_pulso.group(2))
        alcance_km = parsear_numero(m_pulso.group(3)) or 0.0
    else:
        pulso_ns, alcance_km = 0.0, 0.0

    m_dur = re.search(rf"({NUM_RE})\s*s\s+({NUM_RE})\s*\(", texto_pag)
    duracion_s = tiempo_a_segundos(m_dur.group(1) + "s") if m_dur else None
    ior = parsear_numero(m_dur.group(2)) if m_dur else None
    if ior is None:
        m_ior2 = re.search(rf"({NUM_RE})\s*\(G65", texto_pag)
        ior = parsear_numero(m_ior2.group(1)) if m_ior2 else 1.467

    m_rbs = re.search(rf"(-{NUM_RE})\s*dB", texto_pag)
    rbs_dB = parsear_numero(m_rbs.group(1)) if m_rbs else None

    # Umbrales (None / USER)
    m_umb = re.search(r"Umbrales\s+([A-Za-z0-9_]+)", texto_pag)
    semaforo = m_umb.group(1).strip() if m_umb else None

    # Resumen de página: Láser, Pérdida Total, ORL, Final de Fibra, Dirección
    sentido = "OE"
    longitud_km = 0.0
    perdida_tramo_dB = 0.0
    orl_dB = None
    for idx_f, f in enumerate(filas):
        txt_f = " ".join(t["text"] for t in f)
        if "Láser nm" in txt_f and idx_f > 0:
            # En pypdf y crece hacia abajo en VIAVI: la fila de datos está justo antes (idx_f - 1) o después
            # Revisamos fila anterior y siguiente buscando lambda_nm
            for cand in (filas[idx_f - 1], filas[idx_f + 1] if idx_f + 1 < len(filas) else []):
                cand_txt = " ".join(t["text"] for t in cand)
                if str(lambda_nm) in cand_txt:
                    # Buscar números y dirección
                    if "<-" in cand_txt:
                        sentido = "EO"
                    elif "->" in cand_txt:
                        sentido = "OE"
                    # Extraer valores por posición x relativa a columnas del resumen
                    # Columnas: Láser(274), Pérdida Total(366), ORL(480), Final Fibra(595)
                    col_res = {}
                    for h in f:
                        if "Láser" in h["text"]:
                            col_res["lam"] = h["xc"]
                        elif "Pérdida Total" in h["text"]:
                            col_res["perd"] = h["xc"]
                        elif "ORL" in h["text"]:
                            col_res["orl"] = h["xc"]
                        elif "Final" in h["text"]:
                            col_res["long"] = h["xc"]
                        elif "Dirección" in h["text"]:
                            col_res["dir"] = h["xc"]
                        elif "promedio" in h["text"]:
                            col_res["prom"] = h["xc"]
                        elif "Evento" in h["text"]:
                            col_res["ev"] = h["xc"]
                    if col_res:
                        for t in cand:
                            v = parsear_numero(t["text"])
                            if v is None:
                                continue
                            clave = min(col_res.keys(), key=lambda k: abs(col_res[k] - t["xc"]))
                            if clave == "perd":
                                perdida_tramo_dB = v
                            elif clave == "orl":
                                orl_dB = v
                            elif clave == "long":
                                longitud_km = v
            break

    # Localizar encabezado de la tabla de eventos
    idx_enc = None
    for idx_f, f in enumerate(filas):
        txts = [t["text"] for t in f]
        if "Evento" in txts and "Distancia" in txts:
            idx_enc = idx_f
            break
    if idx_enc is None:
        return None

    enc_fila = filas[idx_enc]
    unid_fila = filas[idx_enc + 1] if idx_enc + 1 < len(filas) else []

    # Determinar modo: "pendiente" (Pend. dB/km) o "atenuacion" (Sección Atenuac. dB)
    txt_enc = " ".join(t["text"] for t in enc_fila)
    txt_unid = " ".join(t["text"] for t in unid_fila)
    modo_columna = "pendiente" if ("dB/km" in txt_unid or "Pend." in txt_enc) else "atenuacion"

    # Construir centros x de las 7 columnas usando la fila de encabezado
    # Si "Sección Atenuac." vino en dos tokens ("Sección" y "Atenuac."), los unimos por proximidad
    cols_x: list[float] = []
    # Columnas esperadas: 0=Evento, 1=Distancia, 2=Pérdida, 3=Reflect., 4=Pend|Sección Atenuac, 5=Sección, 6=Pérd. T
    # Usamos las unidades (6 columnas) + "Evento" (columna 0) exactamente como sugiere el Anexo A.9.3
    tok_evento = [t for t in enc_fila if t["text"] == "Evento"]
    tok_unidades = [t for t in unid_fila if t["text"] in ("Km", "dB", "dB/km")]
    if tok_evento and len(tok_unidades) == 6:
        cols_x = [tok_evento[0]["xc"]] + [u["xc"] for u in sorted(tok_unidades, key=lambda u: u["x0"])]
    else:
        # Fallback por palabras del encabezado
        mapa_x = {}
        for t in enc_fila:
            if t["text"] == "Evento":
                mapa_x[0] = t["xc"]
            elif "Distancia" in t["text"]:
                mapa_x[1] = t["xc"]
            elif "Pérdida" in t["text"]:
                mapa_x[2] = t["xc"]
            elif "Reflect" in t["text"]:
                mapa_x[3] = t["xc"]
            elif "Pend" in t["text"] or "Atenuac" in t["text"]:
                mapa_x[4] = t["xc"]
            elif t["text"] == "Sección" and 4 in mapa_x:
                mapa_x[5] = t["xc"]
            elif "Pérd." in t["text"] or t["text"] == "T":
                mapa_x[6] = t["xc"]
        cols_x = [mapa_x[i] for i in sorted(mapa_x)]

    if len(cols_x) != 7:
        return None

    filas_datos: list[dict[int, tuple[float | None, bool]]] = []
    for f in filas[idx_enc + 2 :]:
        txt_f = " ".join(t["text"] for t in f)
        if txt_f.startswith("Page:"):
            continue
        f_limpia = _fusionar_tildes(f)
        celdas: dict[int, tuple[float | None, bool]] = {}
        for t in f_limpia:
            val, est = parsear_numero_con_estimado(t["text"])
            if val is None:
                continue
            col_idx = min(range(len(cols_x)), key=lambda i: abs(cols_x[i] - t["xc"]))
            celdas[col_idx] = (val, est)
        if 0 in celdas and 1 in celdas:
            filas_datos.append(celdas)

    if not filas_datos:
        return None

    total_ev = len(filas_datos)
    eventos: list[Evento] = []
    secciones: list[Seccion] = []
    perd_t_lista: list[float | None] = []

    for idx, celdas in enumerate(filas_datos):
        n_ev = int(round(celdas[0][0] or (idx + 1)))
        pos_km = float(celdas[1][0] or 0.0)
        perdida_dB, p_est = celdas.get(2, (None, False))
        refl_dB, r_est = celdas.get(3, (None, False))
        val_col4 = celdas.get(4, (None, False))[0]
        sec_long = celdas.get(5, (None, False))[0]
        perd_t = celdas.get(6, (None, False))[0]
        perd_t_lista.append(perd_t)

        es_primero = idx == 0
        es_ultimo = idx == total_ev - 1

        if es_primero:
            tipo_norm = "inicio"
            tipo_orig = "Evento 1 (Origen)"
        elif es_ultimo:
            tipo_norm = "fin"
            tipo_orig = "Final de Fibra"
        elif refl_dB is not None:
            tipo_norm = "conector"
            tipo_orig = "Reflexivo"
        elif perdida_dB is not None and perdida_dB < 0:
            tipo_norm = "ganancia"
            tipo_orig = "Pérdida negativa"
        else:
            tipo_norm = "empalme"
            tipo_orig = "No reflexivo"

        eventos.append(
            Evento(
                n=n_ev,
                tipo=tipo_norm,
                pos_km=pos_km,
                perdida_dB=perdida_dB,
                reflectancia_dB=refl_dB,
                tipo_original=tipo_orig,
                perdida_estimada=p_est,
                reflectancia_estimada=r_est,
            )
        )

        # Sección en VIAVI va en la fila del evento que la cierra (idx >= 1)
        if idx >= 1 and sec_long is not None and (val_col4 is not None or perd_t is not None):
            pos_ini = eventos[idx - 1].pos_km
            pos_fin = pos_km

            # Calcular pendiente por diferencia de niveles usando Pérd. T (OBS-S05)
            pend_niveles = None
            perd_niveles = None
            if perd_t is not None:
                perd_t_prev = perd_t_lista[idx - 1]
                if perd_t_prev is None and idx == 1:
                    perd_t_prev = 0.0
                if perd_t_prev is not None:
                    perd_ev_prev = 0.0 if idx == 1 else (eventos[idx - 1].perdida_dB or 0.0)
                    perd_niveles = perd_t - perd_t_prev - perd_ev_prev
                    if sec_long > 0:
                        pend_niveles = perd_niveles / sec_long

            if val_col4 is None:
                sec_perdida = perd_niveles if perd_niveles is not None else 0.0
                sec_pendiente = pend_niveles if pend_niveles is not None else 0.0
            elif modo_columna == "atenuacion":
                sec_perdida = val_col4
                sec_pendiente = (sec_perdida / sec_long) if sec_long > 0 else 0.0
            else:
                sec_pendiente = val_col4
                sec_perdida = sec_pendiente * sec_long

            secciones.append(
                Seccion(
                    inicio_km=pos_ini,
                    fin_km=pos_fin,
                    longitud_km=sec_long,
                    perdida_dB=sec_perdida,
                    pendiente_dB_km=sec_pendiente,
                    pendiente_por_niveles_dB_km=pend_niveles,
                    perdida_por_niveles_dB=perd_niveles,
                )
            )

    if longitud_km == 0.0 and eventos:
        longitud_km = eventos[-1].pos_km
    if perdida_tramo_dB == 0.0 and perd_t_lista and perd_t_lista[-1] is not None:
        perdida_tramo_dB = perd_t_lista[-1]

    return Medicion(
        formato="viavi",
        equipo=modelo,
        serie=serie,
        fecha=fecha,
        calibracion=None,
        lambda_nm=lambda_nm,
        pulso_ns=pulso_ns,
        alcance_km=alcance_km,
        ior=ior,
        longitud_km=longitud_km,
        perdida_tramo_dB=perdida_tramo_dB,
        orl_dB=orl_dB,
        origen=origen,
        extremo=extremo,
        fibra=fibra,
        cable=cable,
        operario=operario,
        archivo_origen=os.path.basename(ruta),
        sentido=sentido,
        duracion_s=duracion_s,
        rbs_dB=rbs_dB,
        semaforo_equipo=semaforo,
        viavi_modo_columna=modo_columna,
        eventos=eventos,
        secciones=secciones,
    )


def extraer_viavi(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    """Extractor por coordenadas 2D para VIAVI SmartOTDR (devuelve 1 Medicion por longitud de onda)."""
    if reader is None:
        reader = PdfReader(ruta)

    texto_p1 = limpiar_texto(reader.pages[0].extract_text() or "") if reader.pages else ""
    mediciones: list[Medicion] = []
    for pag in reader.pages[1:]:
        med = _parsear_pagina_viavi(pag, texto_p1, ruta)
        if med is not None:
            mediciones.append(med)
    return mediciones
