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

# En EXFO AXS:
# "1 0.0000 Launch Level - - - -45.2 0.000"
# "2 5.0992 Non-Reflective Fault 0.403 1.153"
# "Fiber Section (5.0992 km) 0.750 0.147 0.750"
FILA_SECCION_EN_RE = re.compile(
    rf"^Fiber Section\s*\(({NUM_RE})\s*km\)\s+({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})$"
)
FILA_EVENTO_EN_RE = re.compile(
    rf"^(\d+)\s+({NUM_RE})\s+(Launch Level|Non-Reflective Fault|Reflective Fault|Positive Fault)\s+(.*)$"
)


def _consumir_tokens_valores(resto_str: str) -> list[str]:
    """Agrupa '- - -' como un solo token de valor faltante y separa el resto por espacio."""
    s = resto_str.replace("- - -", "---")
    return s.split()


def extraer_exfo_en(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    """Extractor para informes EXFO AXS-100 en inglés (Lecturas 2 F1 y 3 F2)."""
    if reader is None:
        reader = PdfReader(ruta)

    paginas = [limpiar_texto(p.extract_text() or "") for p in reader.pages]
    texto_completo = "\n".join(paginas)

    m_hw = re.search(r"Hardware\s*:\s*([^\n]+)", texto_completo)
    equipo = m_hw.group(1).strip() if m_hw else "EXFO AXS-100 (EN)"
    m_sn = re.search(r"Serial number\s*:\s*([^\n]+)", texto_completo)
    serie = m_sn.group(1).strip() if m_sn else ""

    m_fecha = re.search(r"Test date\s*:\s*([^\n]+?)\s+File\s*:", texto_completo)
    fecha_raw = m_fecha.group(1).strip() if m_fecha else ""
    fecha_ambigua = False
    m_d = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", fecha_raw)
    if m_d:
        a, b = int(m_d.group(1)), int(m_d.group(2))
        if a <= 12 and b <= 12 and a != b:
            fecha_ambigua = True

    m_fibra = re.search(r"Fiber ID\s*:\s*([^\n]+?)(?:\s+Cable ID|$)", texto_completo)
    fibra = m_fibra.group(1).strip() if m_fibra else ""
    m_cable = re.search(r"Cable ID\s*:\s*([^\n]+)", texto_completo)
    cable = m_cable.group(1).strip() if m_cable else ""

    m_lam = re.search(r"Wavelength\s*:\s*(\d+)\s*nm", texto_completo)
    lambda_nm = int(m_lam.group(1)) if m_lam else 1550

    m_alc = re.search(rf"Range\s*:\s*({NUM_RE})\s*km", texto_completo)
    alcance_km = parsear_numero(m_alc.group(1)) if m_alc else 0.0

    m_pulso = re.search(rf"Pulse width\s*:\s*({NUM_RE})\s*([a-zA-Z\u00b5]+)", texto_completo)
    if m_pulso:
        pulso_ns = pulso_a_ns(parsear_numero(m_pulso.group(1)) or 0.0, m_pulso.group(2))
    else:
        pulso_ns = 0.0

    m_acq = re.search(r"Acq\.\s*time\s*:\s*([^\n]+?)(?:\s+Pulse width|$)", texto_completo)
    duracion_s = tiempo_a_segundos(m_acq.group(1)) if m_acq else None

    m_ior = re.search(rf"IOR\s*:\s*({NUM_RE})", texto_completo)
    ior = parsear_numero(m_ior.group(1)) if m_ior else 1.467

    m_rbs = re.search(rf"RBS\s*:\s*({NUM_RE})", texto_completo)
    rbs_dB = parsear_numero(m_rbs.group(1)) if m_rbs else None

    m_loss = re.search(rf"Span loss\s*:\s*({NUM_RE})\s*dB", texto_completo)
    perdida_tramo_dB = parsear_numero(m_loss.group(1)) if m_loss else 0.0

    m_len = re.search(rf"Span length\s*:\s*({NUM_RE})\s*km", texto_completo)
    longitud_km = parsear_numero(m_len.group(1)) if m_len else 0.0

    m_orl = re.search(rf"Span ORL\s*:\s*({NUM_RE})\s*dB", texto_completo)
    orl_dB = parsear_numero(m_orl.group(1)) if m_orl else None

    umbrales_equipo: dict[str, float] = {}
    m_sp_th = re.search(rf"Splice loss threshold\s*:\s*({NUM_RE})", texto_completo)
    if m_sp_th and parsear_numero(m_sp_th.group(1)) is not None:
        umbrales_equipo["empalme_dB"] = float(parsear_numero(m_sp_th.group(1)))
    m_rf_th = re.search(rf"Reflectance threshold\s*:\s*({NUM_RE})", texto_completo)
    if m_rf_th and parsear_numero(m_rf_th.group(1)) is not None:
        umbrales_equipo["reflectancia_dB"] = float(parsear_numero(m_rf_th.group(1)))

    # Localizar la tabla a partir de "Events table" (ignorando los números sueltos de la gráfica en pág 1)
    eventos_raw: list[dict] = []
    secciones_raw: list[dict] = []
    en_tabla = False

    for pagina in paginas:
        for linea in pagina.splitlines():
            l = linea.strip()
            if not l:
                continue
            if "Events table" in l:
                en_tabla = True
                continue
            if "Marker info" in l:
                en_tabla = False
                continue
            if not en_tabla:
                continue

            m_sec = FILA_SECCION_EN_RE.match(l)
            if m_sec:
                secciones_raw.append({
                    "longitud_km": parsear_numero(m_sec.group(1)) or 0.0,
                    "perdida_dB": parsear_numero(m_sec.group(2)) or 0.0,
                    "pendiente_dB_km": parsear_numero(m_sec.group(3)) or 0.0,
                })
                continue

            m_ev = FILA_EVENTO_EN_RE.match(l)
            if m_ev:
                n_ev = int(m_ev.group(1))
                pos_km = parsear_numero(m_ev.group(2)) or 0.0
                tipo_orig = m_ev.group(3).strip()
                tokens = _consumir_tokens_valores(m_ev.group(4))
                perdida_dB, p_est = None, False
                refl_dB, r_est = None, False
                if len(tokens) >= 3:
                    perdida_dB, p_est = parsear_numero_con_estimado(tokens[0])
                    refl_dB, r_est = parsear_numero_con_estimado(tokens[1])
                elif len(tokens) == 2:
                    perdida_dB, p_est = parsear_numero_con_estimado(tokens[0])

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
            formato="exfo_en",
            equipo=equipo,
            serie=serie,
            fecha=fecha_raw,
            calibracion=None,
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
            fecha_ambigua=fecha_ambigua,
            umbrales_equipo=umbrales_equipo,
            eventos=eventos,
            secciones=secciones,
        )
    ]
