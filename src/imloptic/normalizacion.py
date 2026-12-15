from __future__ import annotations

import re
from typing import Optional

C_KM_POR_S = 299792.458

REEMPLAZOS_UNICODE = {
    "\u00ad": "-",
    "\u2212": "-",
    "\u2013": "-",
    "\u00a0": " ",
    "\u03bc": "\u00b5",
}   
   
NUM_RE = r"-?\d+(?:[.,]\d+)?"


def limpiar_texto(texto: str) -> str:
    for origen, destino in REEMPLAZOS_UNICODE.items():
        texto = texto.replace(origen, destino)
    return texto


def parsear_numero_con_estimado(valor: Optional[str]) -> tuple[Optional[float], bool]:
    if valor is None:
        return None, False
    s = limpiar_texto(str(valor)).strip()
    if s in ("", "-", "---", "- - -", "--", "N/A", "n/a"):
        return None, False

    estimado = False
    if "~" in s:
        estimado = True
        s = s.replace("~", "").strip()

    s = s.replace(" ", "")
    if s in ("", "-", "---"):
        return None, estimado

    if "," in s and "." not in s:
        s = s.replace(",", ".")
    elif "," in s and "." in s:
        s = s.replace(",", "")

    try:
        return float(s), estimado
    except ValueError:
        return None, estimado


def parsear_numero(valor: Optional[str]) -> Optional[float]:
    num, _ = parsear_numero_con_estimado(valor)
    return num


def pulso_a_ns(valor: float, unidad: str) -> float:
    u = limpiar_texto(unidad).strip().lower()
    if "us" in u or "\u00b5s" in u:
        return valor * 1000.0
    if "ms" in u:
        return valor * 1_000_000.0
    return valor


def tiempo_a_segundos(texto: str) -> Optional[float]:
    s = limpiar_texto(texto).strip().lower()
    if not s:
        return None
    m_mmss = re.match(r"^(\d+):(\d+(?:\.\d+)?)$", s)
    if m_mmss:
        return int(m_mmss.group(1)) * 60 + float(m_mmss.group(2))
    total = 0.0
    encontrado = False
    m_min = re.search(r"(\d+(?:\.\d+)?)\s*min", s)
    if m_min:
        total += float(m_min.group(1)) * 60.0
        encontrado = True
    m_sec = re.search(r"(\d+(?:\.\d+)?)\s*s\b", s)
    if m_sec:
        total += float(m_sec.group(1))
        encontrado = True
    if encontrado:
        return total
    return parsear_numero(s)


def delta_z_km(pulso_ns: float, ior: float) -> float:
    if pulso_ns <= 0 or ior <= 0:
        return 0.0
    tau_s = pulso_ns * 1e-9
    return (C_KM_POR_S * tau_s) / (2.0 * ior)


def adz_estimada_km(
    pulso_ns: float,
    ior: float,
    reflectancia_dB: Optional[float] = None,
) -> float:
    """
    Estima la Zona Muerta de Atenuación (ADZ, km) conforme a IEC 61746-1:2009.
    Para una reflexión de referencia de -45 dB, la cola de recuperación del
    fotodiodo se aproxima a ~3 * delta_z; reflexiones más fuertes (> -45 dB)
    prolongan la saturación hasta ~5 * delta_z.
    """
    dz = delta_z_km(pulso_ns, ior)
    if dz <= 0.0:
        return 0.0
    factor = 3.0
    if reflectancia_dB is not None and reflectancia_dB > -45.0:
        exceso = min(reflectancia_dB - (-45.0), 30.0)
        factor = 3.0 + 2.0 * (exceso / 30.0)
    return dz * factor


def distancia_fisica_km(distancia_optica_km: float, factor_helicoidal_pct: float = 0.0) -> float:
    if factor_helicoidal_pct <= 0:
        return distancia_optica_km
    return distancia_optica_km / (1.0 + factor_helicoidal_pct / 100.0)


def clasificar_evento_por_valores(
    tipo_raw: str,
    n: int,
    total_eventos: int,
    perdida_dB: Optional[float],
    reflectancia_dB: Optional[float],
    es_ultimo: bool = False,
) -> str:
    t = limpiar_texto(tipo_raw).strip().lower()

    if "fibra continua" in t or "end of range" in t or "fin_alcance" in t:
        return "fin_alcance"
    if (
        "primer conector" in t
        or "eventos combinados" in t
        or "launch level" in t
        or t == "inicio"
        or t == "launch"
        or t == "start"
    ):
        return "inicio"
    if "final del análisis" in t or "final del analisis" in t or t == "fin" or "fiber end" in t:
        return "fin"
    if es_ultimo or n == total_eventos:
        if "final" in t or "fin" in t or "reflective fault" in t or "reflexivo" in t or t == "":
            return "fin"

    if reflectancia_dB is not None:
        return "conector"
    if "reflexivo" in t and "no reflexivo" not in t:
        return "conector"
    if "reflective" in t and "non-reflective" not in t:
        return "conector"
    if "conector" in t or "connector" in t:
        return "conector"

    if perdida_dB is not None and perdida_dB < 0.0:
        return "ganancia"
    if "positivo" in t or "positive" in t or "ganancia" in t or "gainer" in t:
        if perdida_dB is None or perdida_dB < 0.0:
            return "ganancia"

    return "empalme"
