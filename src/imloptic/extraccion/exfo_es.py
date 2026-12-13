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

FILA_SECCION_RE = re.compile(
    rf"^Secci[oó]n\s+({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})$"
)
FILA_EVENTO_RE = re.compile(
    rf"^(Primer conector|No reflexivo|Reflexivo|Positivo|"
    rf"Fibra continua|Final del an[aá]lisis|Eventos combinados)"
    rf"\s+(\d+)\s+({NUM_RE})\s+(.*)$"
)


def _valor_token(tok: str) -> tuple[float | None, bool]:
    return parsear_numero_con_estimado(tok)


def extraer_exfo_es(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    """Extractor para informes EXFO MAX-730C en español (Lecturas 1, 5, 6, 7, 8)."""
    if reader is None:
        reader = PdfReader(ruta)

    paginas = [limpiar_texto(p.extract_text() or "") for p in reader.pages]
    texto_completo = "\n".join(paginas)

    # Metadatos generales
    m_equipo = re.search(r"Modelo\s+([^\n]+)", texto_completo)
    equipo = m_equipo.group(1).strip() if m_equipo else "EXFO MAX-730C (ES)"
    m_serie = re.search(r"N[uú]mero de serie\s+([^\n]+)", texto_completo)
    serie = m_serie.group(1).strip() if m_serie else ""
    m_fecha = re.search(r"Fecha de la prueba:\s*(\d{2}/\d{2}/\d{4})", texto_completo)
    m_hora = re.search(r"Hora de la prueba:\s*(\d{2}:\d{2}:\d{2})", texto_completo)
    fecha = f"{m_fecha.group(1)} {m_hora.group(1)}".strip() if m_fecha and m_hora else (m_fecha.group(1) if m_fecha else "")

    m_cal = re.search(r"Fecha de calibraci[oó]n\s+(\d{2}/\d{2}/\d{4})", texto_completo)
    calibracion = m_cal.group(1) if m_cal else None

    m_fibra = re.search(r"ID de fibra:\s*([^\n]+)", texto_completo)
    fibra = m_fibra.group(1).strip() if m_fibra else ""
    m_cable = re.search(r"ID de cable:\s*(.*?)(?:\s+ID de fibra:|$)", texto_completo)
    cable = m_cable.group(1).strip() if m_cable else ""

    # Semáforo del equipo
    semaforo = None
    if re.search(r"\bIncorrecto\b", texto_completo):
        semaforo = "Incorrecto"
    elif re.search(r"\bCorrecto\b", texto_completo):
        semaforo = "Correcto"

    # Parámetros ópticos
    m_lam = re.search(r"Longitud de onda \(nm\)\s+(\d+)", texto_completo)
    if not m_lam:
        m_lam = re.search(r"Informe OTDR\s*\((\d+)\s*nm", texto_completo)
    lambda_nm = int(m_lam.group(1)) if m_lam else 1550

    m_alc = re.search(rf"Alcance \(km\)\s+({NUM_RE})", texto_completo)
    alcance_km = parsear_numero(m_alc.group(1)) if m_alc else 0.0

    m_pulso = re.search(rf"Pulso\s*\(([^)]+)\)\s+({NUM_RE})", texto_completo)
    if m_pulso:
        pulso_val = parsear_numero(m_pulso.group(2)) or 0.0
        pulso_ns = pulso_a_ns(pulso_val, m_pulso.group(1))
    else:
        pulso_ns = 0.0

    m_dur = re.search(r"Duraci[oó]n \(s\)\s+([^\n]+)", texto_completo)
    duracion_s = tiempo_a_segundos(m_dur.group(1)) if m_dur else None

    m_ior = re.search(rf"\bIOR\s+({NUM_RE})", texto_completo)
    ior = parsear_numero(m_ior.group(1)) if m_ior else 1.467

    m_rbs = re.search(rf"Retrodispersi[oó]n \(dB\)\s+({NUM_RE})", texto_completo)
    rbs_dB = parsear_numero(m_rbs.group(1)) if m_rbs else None

    m_long = re.search(rf"Longitud de tramo:\s+({NUM_RE})\s*km", texto_completo)
    longitud_km = parsear_numero(m_long.group(1)) if m_long else 0.0

    m_perd = re.search(rf"P[eé]rdida de tramo:\s+({NUM_RE})\s*dB", texto_completo)
    perdida_tramo_dB = parsear_numero(m_perd.group(1)) if m_perd else 0.0

    m_orl = re.search(rf"ORL de tramo:\s+({NUM_RE})\s*dB", texto_completo)
    orl_dB = parsear_numero(m_orl.group(1)) if m_orl else None

    # Umbrales propios del equipo (página 3)
    umbrales_equipo: dict[str, float] = {}
    for pat, key in [
        (rf"P[eé]rdida por empalme \(dB\)\s+({NUM_RE})", "empalme_dB"),
        (rf"P[eé]rdida por conector \(dB\)\s+({NUM_RE})", "conector_dB"),
        (rf"Reflectancia \(dB\)\s+({NUM_RE})", "reflectancia_dB"),
        (rf"Atenuaci[oó]n de la secci[oó]n de fibra \(dB/km\)\s+({NUM_RE})", "pendiente_dB_km"),
    ]:
        mu = re.search(pat, texto_completo)
        if mu:
            v = parsear_numero(mu.group(1))
            if v is not None:
                umbrales_equipo[key] = v

    # Extraer filas de la tabla de eventos (desde página 2 en adelante)
    eventos_raw: list[dict] = []
    secciones_raw: list[dict] = []

    en_tabla = False
    for pagina in paginas[1:]:
        for linea in pagina.splitlines():
            l = linea.strip()
            if not l:
                continue
            if "Tabla de eventos" in l or l.startswith("Tipo N.º") or l.startswith("Tipo N.°"):
                en_tabla = True
                continue
            if l.startswith("Macrocurvatura") or l.startswith("Umbrales de correcto"):
                en_tabla = False
                continue
            if not en_tabla:
                continue

            m_sec = FILA_SECCION_RE.match(l)
            if m_sec:
                secciones_raw.append({
                    "longitud_km": parsear_numero(m_sec.group(1)) or 0.0,
                    "perdida_dB": parsear_numero(m_sec.group(2)) or 0.0,
                    "pendiente_dB_km": parsear_numero(m_sec.group(3)) or 0.0,
                })
                continue

            m_ev = FILA_EVENTO_RE.match(l)
            if m_ev:
                tipo_orig = m_ev.group(1).strip()
                n_ev = int(m_ev.group(2))
                pos_km = parsear_numero(m_ev.group(3)) or 0.0
                resto = m_ev.group(4).strip().split()
                # En EXFO ES, resto tiene:
                # 3 tokens: perdida, reflectancia, acumulado
                # 2 tokens: perdida, acumulado
                # 1 token: acumulado
                perdida_dB, p_est = None, False
                refl_dB, r_est = None, False
                if len(resto) >= 3:
                    perdida_dB, p_est = _valor_token(resto[0])
                    refl_dB, r_est = _valor_token(resto[1])
                elif len(resto) == 2:
                    perdida_dB, p_est = _valor_token(resto[0])

                eventos_raw.append({
                    "n": n_ev,
                    "tipo_orig": tipo_orig,
                    "pos_km": pos_km,
                    "perdida_dB": perdida_dB,
                    "perdida_estimada": p_est,
                    "reflectancia_dB": refl_dB,
                    "reflectancia_estimada": r_est,
                })

    total_ev = len(eventos_raw)
    eventos: list[Evento] = []
    for idx, ev in enumerate(eventos_raw):
        es_ultimo = idx == total_ev - 1
        tipo_norm = clasificar_evento_por_valores(
            ev["tipo_orig"],
            ev["n"],
            total_ev,
            ev["perdida_dB"],
            ev["reflectancia_dB"],
            es_ultimo=es_ultimo,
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
    for idx, sec in enumerate(secciones_raw):
        ini = eventos[idx].pos_km if idx < len(eventos) else 0.0
        fin = eventos[idx + 1].pos_km if idx + 1 < len(eventos) else ini + sec["longitud_km"]
        secciones.append(
            Seccion(
                inicio_km=ini,
                fin_km=fin,
                longitud_km=sec["longitud_km"],
                perdida_dB=sec["perdida_dB"],
                pendiente_dB_km=sec["pendiente_dB_km"],
            )
        )

    return [
        Medicion(
            formato="exfo_es",
            equipo=equipo,
            serie=serie,
            fecha=fecha,
            calibracion=calibracion,
            lambda_nm=lambda_nm,
            pulso_ns=pulso_ns,
            alcance_km=alcance_km,
            ior=ior,
            longitud_km=longitud_km,
            perdida_tramo_dB=perdida_tramo_dB,
            orl_dB=orl_dB,
            fibra=fibra,
            cable=cable,
            archivo_origen=os.path.basename(ruta),
            duracion_s=duracion_s,
            rbs_dB=rbs_dB,
            semaforo_equipo=semaforo,
            umbrales_equipo=umbrales_equipo,
            eventos=eventos,
            secciones=secciones,
        )
    ]
