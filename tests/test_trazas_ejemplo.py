from __future__ import annotations

import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.correlacion import comparar_ventanas
from imloptic.extraccion.api import cargar_pdf
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion

CARPETA_TRAZAS = os.path.join(BASE, "trazas_ejemplo")
if not os.path.isdir(CARPETA_TRAZAS):
    CARPETA_TRAZAS = os.path.join(
        os.path.dirname(BASE),
        "DOCUMENTOS_ASIGNACION_INDICACIONES_DATOS",
        "Lecturas OTDR - Para Semestral",
    )


class TestTrazasEjemplo(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = cargar_configuracion()
        cls.cat = CatalogoObservaciones()
        cls.resultados: dict[tuple[str, int], object] = {}
        cls.mediciones_por_archivo: dict[str, list] = {}

        for fn in sorted(os.listdir(CARPETA_TRAZAS)):
            if not fn.lower().endswith(".pdf"):
                continue
            ruta = os.path.join(CARPETA_TRAZAS, fn)
            meds, _fmt, err = cargar_pdf(ruta, tol_cierre_dB=0.02)
            assert err is None, f"Error cargando {fn}: {err}"
            cls.mediciones_por_archivo[fn] = meds
            for m in meds:
                res = evaluar_medicion(m, cfg=cls.cfg, catalogo=cls.cat, tipo_conector="SC/APC")
                cls.resultados[(fn, m.lambda_nm)] = res

    def test_todas_las_mediciones_cierran_perdidas(self) -> None:
        self.assertEqual(len(self.resultados), 15)
        for (fn, lam), res in self.resultados.items():
            vc = res.medicion.validacion_cierre
            self.assertIsNotNone(vc, f"Sin validación de cierre en {fn} {lam}")
            self.assertTrue(vc.valido, f"Cierre falló en {fn} ({lam} nm): {vc.detalle}")

    def test_tabla_a8_referencia(self) -> None:
        # (archivo, lambda): (emp_sobre_010, emp_total, media_emp, gan, tol, eval_sec, fuera, incompleta)
        esperado = {
            ("Lectura OTDR - #1 - despues rx.pdf", 1550): (12, 20, 0.214, 3, 1, 16, 1, False),
            ("Lectura OTDR - #1 - despues tx.pdf", 1550): (15, 20, 0.320, 1, 1, 15, 0, False),
            ("Lectura OTDR - #2 - F1.pdf", 1550): (12, 12, 0.389, 0, 1, 12, 0, False),
            ("Lectura OTDR - #3 - F2.pdf", 1550): (14, 15, 0.553, 1, 2, 16, 0, False),
            ("Lectura OTDR - #4 - VEEX.pdf", 1625): (17, 17, 0.614, 0, 0, 17, 0, False),
            ("Lectura OTDR - #5 - valle rx 5us 40km.pdf", 1550): (15, 23, 0.244, 2, 1, 16, 1, True),
            ("Lectura OTDR - #6 - valle rx 275ns 10km.pdf", 1550): (3, 4, 0.144, 1, 0, 4, 0, True),
            ("Lectura OTDR - #7 - valle rx 50ns 5km.pdf", 1550): (0, 1, -0.067, 1, 0, 2, 0, True),
            ("Lectura OTDR - #8 - valle rx 10us 80km.pdf", 1550): (22, 25, 0.293, 0, 0, 18, 0, True),
            ("Lectura OTDR - Traza #14 - El dorado.msor.pdf", 1310): (1, 2, 0.163, 0, 0, 4, 0, False),
            ("Lectura OTDR - Traza #14 - El dorado.msor.pdf", 1550): (2, 6, 0.149, 0, 1, 6, 0, False),
            ("Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf", 1310): (4, 8, 0.115, 1, 0, 10, 0, False),
            ("Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf", 1550): (8, 13, 0.162, 3, 1, 13, 0, False),
            ("Lectura OTDR - Traza #16 - hilo 2 metro park.msor (1).pdf", 1310): (10, 15, 0.147, 2, 1, 16, 0, False),
            ("Lectura OTDR - Traza #16 - hilo 2 metro park.msor (1).pdf", 1550): (12, 16, 0.189, 2, 1, 15, 0, False),
        }
        for key, (e_010, e_tot, med_e, gan, tol, n_eval, fuera, incomp) in esperado.items():
            res = self.resultados[key]
            self.assertEqual(res.empalmes_sobre_010, e_010, f"emp>0.10 en {key}")
            self.assertEqual(res.empalmes_total, e_tot, f"emp_total en {key}")
            self.assertAlmostEqual(res.media_empalmes_dB, med_e, delta=0.002, msg=f"media_emp en {key}")
            self.assertEqual(res.ganancias_count, gan, f"ganancias en {key}")
            self.assertEqual(res.secciones_en_tolerancia, tol, f"sec_tol en {key}")
            self.assertEqual(res.secciones_evaluables, n_eval, f"sec_eval en {key}")
            self.assertEqual(res.secciones_fuera, fuera, f"sec_fuera en {key}")
            self.assertEqual(res.medicion_incompleta, incomp, f"incompleta en {key}")
            self.assertEqual(res.veredicto_base, "NO CONFORME", f"veredicto en {key}")

    def test_veex_es_referencial_y_reloj_invalido(self) -> None:
        res = self.resultados[("Lectura OTDR - #4 - VEEX.pdf", 1625)]
        self.assertTrue(res.es_referencial)
        self.assertEqual(res.conectores_intermedios_total, 2)
        self.assertEqual(res.conectores_intermedios_no_cumplen, 2)
        codigos = {o.codigo for o in res.observaciones}
        self.assertIn("OBS-L06", codigos)
        self.assertIn("OBS-L10", codigos)
        self.assertIn("OBS-C03", codigos)

    def test_traza15_comparacion_ventanas_a72(self) -> None:
        meds = self.mediciones_por_archivo["Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf"]
        m13 = next(m for m in meds if m.lambda_nm == 1310)
        m15 = next(m for m in meds if m.lambda_nm == 1550)
        rv = comparar_ventanas(m13, m15, self.cfg, self.cat)
        # Tabla A.7.2: 4 curvaturas confirmadas (6.74, 13.32, 13.47, 17.58 km) y 4 eventos solo a 1550 nm
        self.assertEqual(rv.curvaturas_confirmadas, 4)
        self.assertEqual(rv.solo_1550_count, 4)


if __name__ == "__main__":
    unittest.main()
