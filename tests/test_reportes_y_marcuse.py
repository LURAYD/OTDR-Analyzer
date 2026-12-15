from __future__ import annotations

import os
import sys
import tempfile
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.correlacion import (
    coeficiente_curvatura_marcuse,
    comparar_ventanas,
    estimar_radio_curvatura_marcuse_mm,
)
from imloptic.extraccion.api import cargar_pdf
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion
from imloptic.reporte import exportar_reporte_excel, exportar_reporte_html, exportar_reporte_pdf
from imloptic.unifilar import generar_unifilar_png

CARPETA_TRAZAS = os.path.join(BASE, "trazas_ejemplo")
if not os.path.isdir(CARPETA_TRAZAS):
    CARPETA_TRAZAS = os.path.join(
        os.path.dirname(BASE),
        "DOCUMENTOS_ASIGNACION_INDICACIONES_DATOS",
        "Lecturas OTDR - Para Semestral",
    )


class TestReportesYMarcuse(unittest.TestCase):
    def test_marcuse_fisica_g652(self) -> None:
        # En G.652 a un mismo radio cerrado (10 mm), 1550 nm pierde mucho más que 1310 nm
        a13 = coeficiente_curvatura_marcuse(1310.0, 10.0)
        a15 = coeficiente_curvatura_marcuse(1550.0, 10.0)
        self.assertGreater(a15, a13)
        # Caso real Traza 15 km 6.74: 0.173 dB (1310) -> 0.876 dB (1550)
        r_mm = estimar_radio_curvatura_marcuse_mm(0.173, 0.876)
        self.assertIsNotNone(r_mm)
        self.assertGreaterEqual(r_mm, 4.0)
        self.assertLessEqual(r_mm, 32.0)

    def test_exportacion_completa_traza15(self) -> None:
        cfg = cargar_configuracion()
        cat = CatalogoObservaciones()
        ruta = os.path.join(CARPETA_TRAZAS, "Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf")
        meds, _fmt, err = cargar_pdf(ruta)
        self.assertIsNone(err)
        self.assertEqual(len(meds), 2)

        res15 = evaluar_medicion(meds[1], cfg=cfg, catalogo=cat, tipo_conector="SC/APC")
        res_v = comparar_ventanas(meds[0], meds[1], cfg, cat)

        with tempfile.TemporaryDirectory() as tmp:
            png = generar_unifilar_png(res15, os.path.join(tmp, "unifilar.png"))
            pdf = exportar_reporte_pdf(res15, os.path.join(tmp, "rep.pdf"), res_ventanas=res_v)
            xlsx = exportar_reporte_excel(res15, os.path.join(tmp, "rep.xlsx"), res_ventanas=res_v)
            html_f = exportar_reporte_html(res15, os.path.join(tmp, "rep.html"), res_ventanas=res_v)

            for fpath in (png, pdf, xlsx, html_f):
                self.assertTrue(os.path.exists(fpath))
                self.assertGreater(os.path.getsize(fpath), 1000)


if __name__ == "__main__":
    unittest.main()
