from __future__ import annotations

import glob
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.correlacion import comparar_ventanas
from imloptic.extraccion.api import cargar_pdf
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion
from imloptic.reporte import exportar_reporte_excel, exportar_reporte_html, exportar_reporte_pdf


def main() -> None:
    carpeta_in = os.path.join(BASE, "trazas_ejemplo")
    if not os.path.isdir(carpeta_in):
        carpeta_in = os.path.join(
            os.path.dirname(BASE),
            "DOCUMENTOS_ASIGNACION_INDICACIONES_DATOS",
            "Lecturas OTDR - Para Semestral",
        )
    carpeta_out = os.path.join(BASE, "docs", "reportes_12_trazas")
    os.makedirs(carpeta_out, exist_ok=True)

    cfg = cargar_configuracion()
    cat = CatalogoObservaciones()
    pdfs = sorted(glob.glob(os.path.join(carpeta_in, "*.pdf")))

    generados = 0
    for ruta in pdfs:
        meds, fmt, err = cargar_pdf(ruta)
        if err or not meds:
            print(f"[ERROR] {os.path.basename(ruta)}: {err}")
            continue

        res_vent = None
        if fmt == "viavi" and len(meds) == 2:
            m13 = next((m for m in meds if abs(m.lambda_nm - 1310) <= 35), None)
            m15 = next((m for m in meds if abs(m.lambda_nm - 1550) <= 35), None)
            if m13 and m15:
                res_vent = comparar_ventanas(m13, m15, cfg, cat)

        stem = os.path.splitext(os.path.basename(ruta))[0].replace(" ", "_")
        for m in meds:
            res = evaluar_medicion(m, cfg=cfg, catalogo=cat, tipo_conector="SC/APC")
            prefijo = f"{stem}_{m.lambda_nm}nm"
            p_pdf = os.path.join(carpeta_out, f"{prefijo}.pdf")
            p_xlsx = os.path.join(carpeta_out, f"{prefijo}.xlsx")
            p_html = os.path.join(carpeta_out, f"{prefijo}.html")
            exportar_reporte_pdf(res, p_pdf, res_ventanas=res_vent)
            exportar_reporte_excel(res, p_xlsx, res_ventanas=res_vent)
            exportar_reporte_html(res, p_html, res_ventanas=res_vent)
            generados += 1
            print(f"[OK] {prefijo} -> PDF + XLSX + HTML")

    print(f"\nTotal mediciones exportadas: {generados} en {carpeta_out}")


if __name__ == "__main__":
    main()
