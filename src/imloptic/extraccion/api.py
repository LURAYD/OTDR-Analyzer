from __future__ import annotations

import os
from pypdf import PdfReader

from imloptic.extraccion.detectar import detectar_formato
from imloptic.extraccion.exfo_en import extraer_exfo_en
from imloptic.extraccion.exfo_es import extraer_exfo_es
from imloptic.extraccion.generico_xy import extraer_generico_xy
from imloptic.extraccion.manual import cargar_csv_manual
from imloptic.extraccion.sor_reader import cargar_sor
from imloptic.extraccion.validacion import validar_extraccion
from imloptic.extraccion.veex import extraer_veex
from imloptic.extraccion.viavi import extraer_viavi
from imloptic.modelo import Medicion
from imloptic.normalizacion import limpiar_texto


def cargar_pdf(ruta: str, tol_cierre_dB: float = 0.02) -> tuple[list[Medicion], str, str | None]:
    """
    Carga cualquier PDF OTDR de forma segura (Regla R8: nunca se cae).
    Retorna: (lista_mediciones, formato_detectado, mensaje_error_o_None)
    """
    if not os.path.exists(ruta):
        return [], "desconocido", f"El archivo no existe: {ruta}"

    try:
        reader = PdfReader(ruta)
        texto = "\n".join(limpiar_texto(p.extract_text() or "") for p in reader.pages)
    except Exception as exc:
        return [], "desconocido", f"No se pudo leer el PDF ({exc}). Use captura manual o CSV."

    formato = detectar_formato(texto)
    mediciones: list[Medicion] = []

    try:
        if formato == "viavi":
            mediciones = extraer_viavi(ruta, reader)
        elif formato == "veex":
            mediciones = extraer_veex(ruta, reader)
        elif formato == "exfo_en":
            mediciones = extraer_exfo_en(ruta, reader)
        elif formato == "exfo_es":
            mediciones = extraer_exfo_es(ruta, reader)
        else:
            mediciones = extraer_generico_xy(ruta, reader)
            if mediciones:
                formato = "generico_xy"
    except Exception as exc:
        return [], formato, f"Error extrayendo formato '{formato}': {exc}. Use captura manual o CSV."

    if not mediciones:
        return [], formato, (
            f"Formato '{formato}' no reconocido o sin tabla de eventos válida. "
            "Puede capturar o corregir la tabla manualmente o importar un CSV."
        )

    for m in mediciones:
        validar_extraccion(m, tol_cierre_dB=tol_cierre_dB)

    return mediciones, formato, None


def cargar_archivo(ruta: str, tol_cierre_dB: float = 0.02) -> tuple[list[Medicion], str, str | None]:
    """Carga PDF, CSV o SOR de forma unificada."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".csv":
        try:
            m = cargar_csv_manual(ruta)
            validar_extraccion(m, tol_cierre_dB=tol_cierre_dB)
            return [m], "manual", None
        except Exception as exc:
            return [], "manual", f"Error leyendo CSV: {exc}"
    if ext == ".sor":
        try:
            meds = cargar_sor(ruta)
            for m in meds:
                validar_extraccion(m, tol_cierre_dB=tol_cierre_dB)
            return meds, "sor", None
        except Exception as exc:
            return [], "sor", f"Error leyendo archivo .sor: {exc}"
    return cargar_pdf(ruta, tol_cierre_dB=tol_cierre_dB)
