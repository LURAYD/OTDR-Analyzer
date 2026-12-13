from __future__ import annotations

from imloptic.normalizacion import limpiar_texto


def detectar_formato(texto: str) -> str:
    """
    Identifica el formato del informe PDF a partir de las huellas textuales (Anexo A.5.2).
    Retorna: 'viavi', 'veex', 'exfo_en', 'exfo_es', o 'desconocido'.
    """
    t = limpiar_texto(texto)
    if "SmartOTDR" in t or "OTDR EXPERT" in t:
        return "viavi"
    if "Mapa Unifilar" in t or "Resultado Prueba OTDR" in t:
        return "veex"
    if "Events table" in t and ("Launch Level" in t or "OTDR report" in t):
        return "exfo_en"
    if "Tabla de eventos" in t or "Informe OTDR" in t:
        return "exfo_es"
    return "desconocido"
