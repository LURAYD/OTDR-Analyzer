from __future__ import annotations

import os
import sys
import tempfile
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.correlacion import analizar_bidireccional
from imloptic.extraccion.api import cargar_pdf
from imloptic.extraccion.manual import cargar_csv_manual, exportar_csv_manual
from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion


class TestEsquinasEstres(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = cargar_configuracion()
        cls.cat = CatalogoObservaciones()

    def _crear_enlace_sano(self, n_secciones: int = 10, en_tolerancia: int = 1) -> Medicion:
        eventos = [Evento(1, "inicio", 0.0, None, -60.0, "Inicio")]
        secciones = []
        pos = 0.0
        for i in range(n_secciones):
            long_km = 2.0
            pend = 0.28 if i < en_tolerancia else 0.20
            perd_s = pend * long_km
            secciones.append(Seccion(pos, pos + long_km, long_km, perd_s, pend))
            pos += long_km
            if i < n_secciones - 1:
                eventos.append(Evento(i + 2, "empalme", pos, 0.05, None, "Empalme"))
        eventos.append(Evento(n_secciones + 1, "fin", pos, None, -60.0, "Fin"))
        return Medicion(
            formato="manual",
            equipo="Test",
            serie="001",
            fecha="01/12/2026",
            calibracion="01/06/2026",
            lambda_nm=1550,
            pulso_ns=300.0,
            alcance_km=50.0,
            ior=1.467,
            longitud_km=pos,
            perdida_tramo_dB=sum(s.perdida_dB for s in secciones) + 0.05 * (n_secciones - 1),
            orl_dB=35.0,
            eventos=eventos,
            secciones=secciones,
        )

    def test_esquina_regla_10_porciento_exacto_vs_excedido(self) -> None:
        # 1 de 10 (10.0 %) en tolerancia con media < 0.25 -> EN BUENAS CONDICIONES
        m_ok = self._crear_enlace_sano(n_secciones=10, en_tolerancia=1)
        r_ok = evaluar_medicion(m_ok, self.cfg, self.cat, bobina_lanzamiento_m=1200, bobina_recepcion_m=1200, es_bidireccional=True)
        self.assertEqual(r_ok.veredicto_base, "EN BUENAS CONDICIONES")

        # 2 de 10 (20.0 %) en tolerancia aunque media < 0.25 -> NO CONFORME
        m_fail = self._crear_enlace_sano(n_secciones=10, en_tolerancia=2)
        r_fail = evaluar_medicion(m_fail, self.cfg, self.cat, bobina_lanzamiento_m=1200, bobina_recepcion_m=1200, es_bidireccional=True)
        self.assertEqual(r_fail.veredicto_base, "NO CONFORME")
        self.assertEqual(r_fail.secciones_en_tolerancia, 2)

    def test_esquina_reflectancia_signos(self) -> None:
        m = self._crear_enlace_sano(n_secciones=4, en_tolerancia=0)
        # Insertar conector intermedio con -45 dB: cumple FC/UPC (<= -40) pero NO cumple SC/APC (<= -55)
        m.eventos[1] = Evento(2, "conector", 2.0, 0.25, -45.0, "Conector")
        r_apc = evaluar_medicion(m, self.cfg, self.cat, tipo_conector="SC/APC")
        self.assertEqual(r_apc.veredicto_base, "NO CONFORME")
        r_upc = evaluar_medicion(m, self.cfg, self.cat, tipo_conector="FC/UPC", es_bidireccional=True)
        self.assertEqual(r_upc.veredicto_base, "EN BUENAS CONDICIONES")

    def test_esquina_bidireccional_ganancia_aparente_y_mfd(self) -> None:
        # A->B mide +0.28 dB (aparenta malo), B->A mide -0.12 dB (ganancia) -> Media real = 0.08 dB (CUMPLE)
        m_ab = Medicion(
            "manual", "Eq", "1", "01/12/2026", None, 1550, 300, 40, 1.467, 10.0, 2.28, 30.0,
            eventos=[
                Evento(1, "inicio", 0.0, None, -60.0, "Inicio"),
                Evento(2, "empalme", 4.0, 0.28, None, "Empalme"),
                Evento(3, "fin", 10.0, None, -60.0, "Fin"),
            ],
            secciones=[Seccion(0.0, 4.0, 4.0, 0.8, 0.2), Seccion(4.0, 10.0, 6.0, 1.2, 0.2)],
        )
        m_ba = Medicion(
            "manual", "Eq", "1", "01/12/2026", None, 1550, 300, 40, 1.467, 10.0, 1.88, 30.0,
            sentido="EO",
            eventos=[
                Evento(1, "inicio", 0.0, None, -60.0, "Inicio"),
                Evento(2, "ganancia", 6.0, -0.12, None, "Ganancia"),  # L - 4.0 = 6.0 km
                Evento(3, "fin", 10.0, None, -60.0, "Fin"),
            ],
            secciones=[Seccion(0.0, 6.0, 6.0, 1.2, 0.2), Seccion(6.0, 10.0, 4.0, 0.8, 0.2)],
        )
        rb = analizar_bidireccional(m_ab, m_ba, self.cfg, self.cat)
        self.assertEqual(rb.ganancias_resueltas, 1)
        self.assertAlmostEqual(rb.media_empalmes_real_dB, 0.08, places=3)
        self.assertEqual(rb.pares[0].estado, "CUMPLE")
        self.assertGreater(rb.pares[0].delta_mfd_pct, 0.0)

    def test_esquina_archivo_inexistente_y_respaldo_csv_r8(self) -> None:
        meds, fmt, err = cargar_pdf("C:\\no_existe_esta_traza.pdf")
        self.assertEqual(meds, [])
        self.assertIsNotNone(err)

        m = self._crear_enlace_sano(n_secciones=3, en_tolerancia=0)
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tf:
            ruta_csv = tf.name
        try:
            exportar_csv_manual(m, ruta_csv)
            m2 = cargar_csv_manual(ruta_csv)
            self.assertEqual(len(m2.eventos), len(m.eventos))
            self.assertEqual(len(m2.secciones), len(m.secciones))
        finally:
            os.remove(ruta_csv)


if __name__ == "__main__":
    unittest.main()
