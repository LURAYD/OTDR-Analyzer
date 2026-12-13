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
    tiempo_a_segundos,
)

TIPOS_VEEX = {"Inicio", "Empalme", "Conector", "Fin", "Fibra", "Ganancia"}


def extraer_veex(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    """Extractor por máquina de estados para informes verticales VeEX (ES) (Lectura 4)."""
    if reader is None:
        reader = PdfReader(ruta)

    paginas = [limpiar_texto(p.extract_text() or "") for p in reader.pages]
    texto_completo = "\n".join(paginas)

    # Identificación
    m_sn = re.search(r"N[uú]mero Serial\s+([^\n]+)", texto_completo)
    serie = m_sn.group(1).strip() if m_sn else ""
    m_fecha = re.search(r"Fecha y hora almacenaje resultados\s+([^\n]+)", texto_completo)
    fecha = m_fecha.group(1).strip() if m_fecha else ""

    m_fibra = re.search(r"Id Fibra\s+([^\n]+)", texto_completo)
    fibra = m_fibra.group(1).strip() if m_fibra else ""
    m_cable = re.search(r"Id Cable\s+([^\n]+)", texto_completo)
    cable = m_cable.group(1).strip() if m_cable else ""
    m_orig = re.search(r"Ubicaci[oó]n Orig\.\s+([^\n]+)", texto_completo)
    origen = m_orig.group(1).strip() if m_orig else ""
    m_ext = re.search(r"Ubicaci[oó]n Final\s+([^\n]+)", texto_completo)
    extremo = m_ext.group(1).strip() if m_ext else ""

    # Totales: "Falla 1625 17.879 15.303 0.000 32.7"
    m_tot = re.search(
        rf"^(Falla|Pasa|Pass|Fail)\s+(\d+)\s+({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})",
        texto_completo,
        re.MULTILINE,
    )
    semaforo = m_tot.group(1) if m_tot else None
    lambda_nm = int(m_tot.group(2)) if m_tot else 1625
    longitud_km = parsear_numero(m_tot.group(3)) if m_tot else 0.0
    perdida_tramo_dB = parsear_numero(m_tot.group(4)) if m_tot else 0.0
    orl_dB = parsear_numero(m_tot.group(6)) if m_tot else None

    # Config (pág. final): "Dist, km AP, ns Res, m Tiempo, mm:ss ..."
    # "80.349 300 2.55 00:31 ZM X"
    m_cfg = re.search(
        rf"Dist,\s*km\s+AP,\s*ns[^\n]*\n\s*({NUM_RE})\s+({NUM_RE})\s+({NUM_RE})\s+(\d+:\d+)",
        texto_completo,
    )
    alcance_km = parsear_numero(m_cfg.group(1)) if m_cfg else 0.0
    pulso_ns = parsear_numero(m_cfg.group(2)) if m_cfg else 0.0
    duracion_s = tiempo_a_segundos(m_cfg.group(4)) if m_cfg else None

    # IR / CR: "1.4686 -81.0"
    m_ir = re.search(rf"IR\s+CR\s*\n\s*({NUM_RE})\s+({NUM_RE})", texto_completo)
    ior = parsear_numero(m_ir.group(1)) if m_ir else 1.467
    rbs_dB = parsear_numero(m_ir.group(2)) if m_ir else None

    umbrales_equipo: dict[str, float] = {}
    for pat, key in [
        (rf"Aten\.\s*Empalme,\s*dB\s+({NUM_RE})", "empalme_dB"),
        (rf"Aten\.\s*Conec\.,\s*dB\s+({NUM_RE})", "conector_dB"),
        (rf"Refl,\s*dB\s+({NUM_RE})", "reflectancia_dB"),
    ]:
        mu = re.search(pat, texto_completo)
        if mu and parsear_numero(mu.group(1)) is not None:
            umbrales_equipo[key] = float(parsear_numero(mu.group(1)))

    # Máquina de estados sobre sección "Eventos" hasta "Config."
    lineas_eventos: list[str] = []
    capturando = False
    for pagina in paginas:
        for linea in pagina.splitlines():
            l = linea.strip()
            if not l:
                continue
            if l == "Eventos":
                capturando = True
                continue
            if l == "Config.":
                capturando = False
                continue
            if not capturando:
                continue
            # Descartar encabezados repetidos y Continued
            if (
                l == "Continued"
                or l.startswith("# Tipo")
                or l.startswith("[Long")
                or l.startswith("[Coef")
                or l == "Atn. Acum., dB"
            ):
                continue
            lineas_eventos.append(l)

    eventos_raw: list[dict] = []
    secciones_raw: list[dict] = []
    i = 0
    while i < len(lineas_eventos):
        l = lineas_eventos[i]
        # Caso 1: Fibra (sección) -> línea "Fibra", siguiente "[2.449] 0.490 [0.200] 0.490"
        if l == "Fibra" and i + 1 < len(lineas_eventos):
            vals = lineas_eventos[i + 1]
            m_fib = re.match(
                rf"^\[({NUM_RE})\]\s+({NUM_RE})\s+\[({NUM_RE})\]\s+({NUM_RE})$",
                vals,
            )
            if m_fib:
                secciones_raw.append({
                    "longitud_km": parsear_numero(m_fib.group(1)) or 0.0,
                    "perdida_dB": parsear_numero(m_fib.group(2)) or 0.0,
                    "pendiente_dB_km": parsear_numero(m_fib.group(3)) or 0.0,
                })
                i += 2
                continue

        # Caso 2: Evento -> número entero solo, luego tipo, luego valores
        if re.match(r"^\d+$", l) and i + 2 < len(lineas_eventos):
            n_ev = int(l)
            tipo_orig = lineas_eventos[i + 1]
            vals = lineas_eventos[i + 2].split()
            # vals puede tener 3 tokens (dist, aten, acum) o 4 tokens (dist, aten, refl, acum)
            pos_km = parsear_numero(vals[0]) or 0.0 if len(vals) >= 1 else 0.0
            perdida_dB = parsear_numero(vals[1]) if len(vals) >= 2 else None
            refl_dB = parsear_numero(vals[2]) if len(vals) >= 4 else None
            eventos_raw.append({
                "n": n_ev,
                "tipo_orig": tipo_orig,
                "pos_km": pos_km,
                "perdida_dB": perdida_dB,
                "reflectancia_dB": refl_dB,
            })
            i += 3
            continue

        i += 1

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
        # En VeEX el evento Inicio y Fin traen 0.000 de pérdida; para consistencia
        # mantenemos None si es 0.000 en inicio/fin o dejamos el valor pero validacion solo suma intermedios
        eventos.append(
            Evento(
                n=ev["n"],
                tipo=tipo_norm,
                pos_km=ev["pos_km"],
                perdida_dB=ev["perdida_dB"],
                reflectancia_dB=ev["reflectancia_dB"],
                tipo_original=ev["tipo_orig"],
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
            formato="veex",
            equipo="VeEX (ES)",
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
            archivo_origen=os.path.basename(ruta),
            duracion_s=duracion_s,
            rbs_dB=rbs_dB,
            semaforo_equipo=semaforo,
            umbrales_equipo=umbrales_equipo,
            eventos=eventos,
            secciones=secciones,
        )
    ]
