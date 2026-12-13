from __future__ import annotations

import os
import re
from collections import Counter
from statistics import median

from pypdf import PdfReader

from imloptic.extraccion.viavi import _agrupar_por_y, _extraer_tokens_xy
from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import (
    NUM_RE,
    clasificar_evento_por_valores,
    limpiar_texto,
    parsear_numero,
    parsear_numero_con_estimado,
    pulso_a_ns,
)

SINONIMOS_ENCABEZADO = {
    "n": ("no.", "n.", "n.°", "n.º", "#", "event", "evento", "idx"),
    "pos": ("loc.", "loc", "dist", "distancia", "position", "pos", "pos./l."),
    "perdida": ("loss", "pérdida", "perdida", "aten", "splice"),
    "refl": ("refl", "reflect", "reflectancia", "reflectance"),
    "pend": ("att.", "atenuación", "pend", "slope", "db/km"),
    "acum": ("cumul", "acum", "pérd. t", "total"),
}


def _fuente_fila(fila: list[dict]) -> float:
    conteo = Counter(tok["fs"] for tok in fila)
    return conteo.most_common(1)[0][0]


def _fusionar_por_hueco(fila: list[dict], factor_esp: float = 0.8) -> list[dict]:
    if not fila:
        return []
    celdas = [dict(fila[0])]
    for tok in fila[1:]:
        prev = celdas[-1]
        hueco = tok["x0"] - prev["x1"]
        umbral = factor_esp * prev["fs"]
        if hueco <= umbral:
            separador = "" if prev["text"] == "~" else " "
            prev["text"] = prev["text"] + separador + tok["text"]
            prev["x1"] = max(prev["x1"], tok["x1"])
            prev["xc"] = (prev["x0"] + prev["x1"]) / 2.0
        else:
            celdas.append(dict(tok))
    return celdas


def _filtrar_bloque_tabla(
    filas_post: list[list[dict]],
    tol_fs: float = 0.5,
    factor_salto: float = 2.2,
) -> list[list[dict]]:
    if not filas_post:
        return []

    fuentes_num = [
        _fuente_fila(f)
        for f in filas_post[:10]
        if any(any(ch.isdigit() for ch in t["text"]) for t in f)
    ]
    if not fuentes_num:
        return []
    fs_tabla = Counter(fuentes_num).most_common(1)[0][0]

    bloque: list[list[dict]] = []
    deltas: list[float] = []

    for fila in filas_post:
        fs_actual = _fuente_fila(fila)

        if abs(fs_actual - fs_tabla) > tol_fs:
            if bloque:
                break
            continue

        if bloque:
            y_prev = bloque[-1][0]["y"]
            y_act = fila[0]["y"]
            dy = abs(y_act - y_prev)

            salto_max = (factor_salto * median(deltas)) if len(deltas) >= 2 else (3.5 * fs_tabla)
            if dy > salto_max:
                break
            deltas.append(dy)

        bloque.append(fila)
    return bloque


def _identificar_col(texto: str) -> str | None:
    t = texto.strip().lower()
    for clave, sins in SINONIMOS_ENCABEZADO.items():
        if any(s in t for s in sins):
            return clave
    return None


def _expandir_encabezado(fila: list[dict]) -> list[dict]:
    out: list[dict] = []
    for tok in fila:
        palabras = tok["text"].split()
        if len(palabras) <= 1 or tok["text"].lower() in ("pérd. t", "event type"):
            out.append(tok)
            continue
        cols_en_tok = [_identificar_col(p) for p in palabras]
        if sum(1 for c in cols_en_tok if c is not None) >= 2:
            ancho_tot = max(tok["x1"] - tok["x0"], 1.0)
            n_chars = max(len(tok["text"]), 1)
            cursor = 0
            for p in palabras:
                idx = tok["text"].find(p, cursor)
                x0 = tok["x0"] + (idx / n_chars) * ancho_tot
                x1 = tok["x0"] + ((idx + len(p)) / n_chars) * ancho_tot
                out.append({
                    "x0": x0,
                    "x1": x1,
                    "xc": (x0 + x1) / 2.0,
                    "y": tok["y"],
                    "fs": tok["fs"],
                    "text": p,
                })
                cursor = idx + len(p)
        else:
            out.append(tok)
    return out


def _asignar_columna(tok: dict, mapa_cols: dict[str, dict], tol_x: float = 24.0) -> str | None:
    mejor_col = None
    mejor_dist = float("inf")
    for clave, ref in mapa_cols.items():
        d = min(
            abs(tok["x0"] - ref["x0"]),
            abs(tok["xc"] - ref["xc"]),
            abs(tok["x1"] - ref["x1"]),
        )
        solapa = min(tok["x1"], ref["x1"]) >= max(tok["x0"], ref["x0"])
        if solapa:
            d = min(d, tol_x * 0.5)
        if d < mejor_dist:
            mejor_dist = d
            mejor_col = clave
    if mejor_dist <= tol_x:
        return mejor_col
    return None


def _es_grilla_valida(bloque: list[list[dict]], mapa_cols: dict[str, dict], tol_x: float = 24.0) -> bool:
    if len(bloque) < 2:
        return False
    filas_con_grilla = 0
    for f in bloque:
        celdas = _fusionar_por_hueco(f)
        if len(celdas) == 1 and len(celdas[0]["text"].split()) >= 3:
            filas_con_grilla += 1
            continue
        cols_hit = set()
        for t in celdas:
            col = _asignar_columna(t, mapa_cols, tol_x=tol_x)
            if col is not None:
                cols_hit.add(col)
        if len(cols_hit) >= 2:
            filas_con_grilla += 1
    return filas_con_grilla >= 2 and (filas_con_grilla / len(bloque)) >= 0.4


def _parsear_fila_compacta(texto_fila: str) -> dict | None:
    s = texto_fila.replace("- - -", "---").strip()
    if s.lower().startswith(("fiber section", "sección", "seccion")):
        return None
    partes = s.split()
    if len(partes) < 3:
        return None
    n_v, _ = parsear_numero_con_estimado(partes[0])
    pos_v, _ = parsear_numero_con_estimado(partes[1])
    if n_v is None or pos_v is None:
        return None

    tipo_tokens: list[str] = []
    idx_val = 2
    while idx_val < len(partes):
        v, _ = parsear_numero_con_estimado(partes[idx_val])
        if v is not None or partes[idx_val] == "---":
            break
        tipo_tokens.append(partes[idx_val])
        idx_val += 1

    vals = partes[idx_val:]
    p_v, p_est = None, False
    r_v, r_est = None, False
    if len(vals) >= 3:
        p_v, p_est = parsear_numero_con_estimado(vals[0])
        r_v, r_est = parsear_numero_con_estimado(vals[1])
    elif len(vals) == 2:
        p_v, p_est = parsear_numero_con_estimado(vals[0])

    return {
        "n": int(round(n_v)),
        "pos_km": float(pos_v),
        "perdida_dB": p_v,
        "perdida_estimada": p_est,
        "reflectancia_dB": r_v,
        "reflectancia_estimada": r_est,
        "pend_dB_km": None,
        "acum_dB": parsear_numero(vals[-1]) if vals else None,
        "tipo_orig": " ".join(tipo_tokens) or "Genérico",
    }


def _construir_medicion(
    eventos_raw: list[dict],
    ruta: str,
    lambda_nm: int,
    pulso_ns: float,
    alcance_km: float,
    ior: float,
) -> Medicion:
    total_ev = len(eventos_raw)
    eventos: list[Evento] = []
    for idx, ev in enumerate(eventos_raw):
        tipo_norm = clasificar_evento_por_valores(
            ev["tipo_orig"],
            ev["n"],
            total_ev,
            ev["perdida_dB"],
            ev["reflectancia_dB"],
            es_ultimo=(idx == total_ev - 1),
        )
        eventos.append(
            Evento(
                n=ev["n"],
                tipo=tipo_norm,
                pos_km=ev["pos_km"],
                perdida_dB=ev["perdida_dB"],
                reflectancia_dB=ev["reflectancia_dB"],
                tipo_original=ev["tipo_orig"],
                perdida_estimada=ev["perdida_estimada"],
                reflectancia_estimada=ev["reflectancia_estimada"],
            )
        )

    secciones: list[Seccion] = []
    for i in range(1, len(eventos)):
        l_km = max(0.0, eventos[i].pos_km - eventos[i - 1].pos_km)
        pend = eventos_raw[i].get("pend_dB_km")
        acum_act = eventos_raw[i].get("acum_dB")
        acum_prev = eventos_raw[i - 1].get("acum_dB")
        if pend is not None and 0.0 <= pend <= 2.0:
            perd_sec = pend * l_km
        elif acum_act is not None and acum_prev is not None and l_km > 0:
            perd_prev = 0.0 if i == 1 else (eventos[i - 1].perdida_dB or 0.0)
            perd_sec = max(0.0, acum_act - acum_prev - perd_prev)
            pend = perd_sec / l_km
        else:
            pend = 0.22
            perd_sec = pend * l_km
        secciones.append(
            Seccion(
                inicio_km=eventos[i - 1].pos_km,
                fin_km=eventos[i].pos_km,
                longitud_km=l_km,
                perdida_dB=perd_sec,
                pendiente_dB_km=pend,
            )
        )

    longitud_km = eventos[-1].pos_km
    acum_final = eventos_raw[-1].get("acum_dB")
    if acum_final is not None and acum_final > 0:
        perd_total = acum_final
    else:
        perd_total = sum(s.perdida_dB for s in secciones) + sum(e.perdida_dB or 0.0 for e in eventos[1:-1])

    return Medicion(
        formato="generico_xy",
        equipo="Genérico (Extracción 2D)",
        serie="",
        fecha="",
        calibracion=None,
        lambda_nm=lambda_nm,
        pulso_ns=pulso_ns,
        alcance_km=alcance_km,
        ior=ior,
        longitud_km=longitud_km,
        perdida_tramo_dB=round(perd_total, 3),
        orl_dB=None,
        archivo_origen=os.path.basename(ruta),
        eventos=eventos,
        secciones=secciones,
    )


def extraer_generico_xy(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    try:
        if reader is None:
            reader = PdfReader(ruta)
    except Exception:
        return []

    texto_completo = "\n".join(limpiar_texto(p.extract_text() or "") for p in reader.pages)

    m_lam_global = re.search(r"\b(1310|1550|1625|1490)\s*nm", texto_completo)
    lambda_global = int(m_lam_global.group(1)) if m_lam_global else 1550

    m_pulso = re.search(rf"(?:Pulse|Pulso|AP)\s*[:=]?\s*({NUM_RE})\s*(ns|\u00b5s|us)", texto_completo, re.I)
    pulso_ns = pulso_a_ns(parsear_numero(m_pulso.group(1)) or 0.0, m_pulso.group(2)) if m_pulso else 0.0

    m_alc = re.search(rf"(?:Range|Alcance|Dist)\s*[:=]?\s*({NUM_RE})\s*km", texto_completo, re.I)
    alcance_km = parsear_numero(m_alc.group(1)) or 0.0 if m_alc else 0.0

    m_ior = re.search(rf"(?:IOR|IR|Group\s*index)\s*[:=]?\s*({NUM_RE})", texto_completo, re.I)
    ior = parsear_numero(m_ior.group(1)) or 1.467 if m_ior else 1.467

    mediciones: list[Medicion] = []
    eventos_acum: list[dict] = []
    lambda_actual = lambda_global

    for pag in reader.pages:
        texto_pag = limpiar_texto(pag.extract_text() or "")
        m_lam_pag = re.search(r"\b(1310|1550|1625|1490)\s*nm", texto_pag)
        lam_pag = int(m_lam_pag.group(1)) if m_lam_pag else lambda_global

        filas = _agrupar_por_y(_extraer_tokens_xy(pag), tol_y=4.0)
        mapa_cols: dict[str, dict] = {}
        idx_enc = None
        for idx_f, f in enumerate(filas):
            f_exp = _expandir_encabezado(f)
            hits: dict[str, dict] = {}
            for t in f_exp:
                c = _identificar_col(t["text"])
                if c and c not in hits:
                    hits[c] = {"x0": t["x0"], "xc": t["xc"], "x1": t["x1"]}
            if "pos" in hits and ("perdida" in hits or "refl" in hits):
                mapa_cols = hits
                idx_enc = idx_f
                break

        if idx_enc is None:
            continue

        bloque = _filtrar_bloque_tabla(filas[idx_enc + 1 :])
        if not _es_grilla_valida(bloque, mapa_cols):
            continue

        eventos_pag: list[dict] = []
        for f in bloque:
            f_limpia = _fusionar_por_hueco(f)
            if len(f_limpia) == 1 and len(f_limpia[0]["text"].split()) >= 3:
                ev_comp = _parsear_fila_compacta(f_limpia[0]["text"])
                if ev_comp is not None:
                    eventos_pag.append(ev_comp)
                continue

            vals_col: dict[str, tuple[float | None, bool]] = {}
            tipo_txt = ""
            for t in f_limpia:
                v, est = parsear_numero_con_estimado(t["text"])
                if v is None:
                    if not any(ch.isdigit() for ch in t["text"]):
                        tipo_txt += (" " + t["text"])
                    continue
                col = _asignar_columna(t, mapa_cols)
                if col is not None:
                    vals_col[col] = (v, est)
            if "pos" in vals_col:
                pos_v = vals_col["pos"][0]
                if pos_v is None:
                    continue
                n_v = int(round(vals_col["n"][0])) if "n" in vals_col and vals_col["n"][0] is not None else len(eventos_pag) + 1
                p_v, p_est = vals_col.get("perdida", (None, False))
                r_v, r_est = vals_col.get("refl", (None, False))
                pend_v = vals_col.get("pend", (None, False))[0]
                acum_v = vals_col.get("acum", (None, False))[0]
                eventos_pag.append({
                    "n": n_v,
                    "pos_km": float(pos_v),
                    "perdida_dB": p_v,
                    "perdida_estimada": p_est,
                    "reflectancia_dB": r_v,
                    "reflectancia_estimada": r_est,
                    "pend_dB_km": pend_v,
                    "acum_dB": acum_v,
                    "tipo_orig": tipo_txt.strip() or "Genérico",
                })

        if not eventos_pag:
            continue

        if eventos_acum and eventos_pag[0]["pos_km"] < eventos_acum[-1]["pos_km"]:
            if len(eventos_acum) >= 2:
                mediciones.append(_construir_medicion(eventos_acum, ruta, lambda_actual, pulso_ns, alcance_km, ior))
            eventos_acum = eventos_pag
            lambda_actual = lam_pag
        else:
            if not eventos_acum:
                lambda_actual = lam_pag
            eventos_acum.extend(eventos_pag)

    if len(eventos_acum) >= 2:
        mediciones.append(_construir_medicion(eventos_acum, ruta, lambda_actual, pulso_ns, alcance_km, ior))

    return mediciones
