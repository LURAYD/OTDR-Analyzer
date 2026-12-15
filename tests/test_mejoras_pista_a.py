from __future__ import annotations

import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.cable_lote import agrupar_fallas_1d
from imloptic.correlacion import (
    FACTOR_ELASTO_OPTICO_SILICE,
    coeficiente_curvatura_marcuse,
    estimar_radio_curvatura_marcuse_mm,
)
from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import adz_estimada_km, delta_z_km
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion


class TestMejorasPistaA(unittest.TestCase):
    def test_deteccion_ghost_fresnel_y_salvaguarda(self) -> None:
        cfg = cargar_configuracion()
        cat = CatalogoObservaciones()

        med = Medicion(
            formato="manual",
            equipo="OTDR-Test",
            serie="S001",
            fecha="15/12/2026",
            calibracion="01/06/2026",
            lambda_nm=1550,
            pulso_ns=100.0,
            alcance_km=20.0,
            ior=1.468,
            longitud_km=10.0,
            perdida_tramo_dB=2.5,
            orl_dB=None,
            eventos=[
                Evento(n=1, tipo="inicio", pos_km=0.0, perdida_dB=None, reflectancia_dB=-58.0, tipo_original="Inicio"),
                Evento(n=2, tipo="conector", pos_km=4.0, perdida_dB=0.30, reflectancia_dB=-28.0, tipo_original="Conector"),
                Evento(n=3, tipo="conector", pos_km=8.0, perdida_dB=0.01, reflectancia_dB=-42.0, tipo_original="Conector"),
                Evento(n=4, tipo="fin", pos_km=10.0, perdida_dB=None, reflectancia_dB=-14.5, tipo_original="Fin"),
            ],
            secciones=[
                Seccion(inicio_km=0.0, fin_km=4.0, longitud_km=4.0, perdida_dB=0.80, pendiente_dB_km=0.20),
                Seccion(inicio_km=4.0, fin_km=8.0, longitud_km=4.0, perdida_dB=0.80, pendiente_dB_km=0.20),
                Seccion(inicio_km=8.0, fin_km=10.0, longitud_km=2.0, perdida_dB=0.40, pendiente_dB_km=0.20),
            ],
        )

        res = evaluar_medicion(med, cfg=cfg, catalogo=cat)
        codigos = [o.codigo for o in res.observaciones]
        self.assertIn("OBS-G01", codigos)
        self.assertTrue(any(h.codigo == "POSIBLE-GHOST" for h in res.hallazgos_integridad))

        # Salvaguarda: si el evento en 8.0 km tiene pérdida real (0.45 dB), NO debe marcarse como ghost
        med.eventos[2].perdida_dB = 0.45
        res_real = evaluar_medicion(med, cfg=cfg, catalogo=cat)
        self.assertNotIn("OBS-G01", [o.codigo for o in res_real.observaciones])

    def test_alerta_zona_muerta_adz_iec_61746(self) -> None:
        cfg = cargar_configuracion()
        cat = CatalogoObservaciones()

        dz = delta_z_km(500.0, 1.468)
        adz = adz_estimada_km(500.0, 1.468, reflectancia_dB=-30.0)
        self.assertGreater(adz, dz * 3.0)

        med = Medicion(
            formato="manual",
            equipo="OTDR-Test",
            serie="S002",
            fecha="15/12/2026",
            calibracion="01/06/2026",
            lambda_nm=1550,
            pulso_ns=500.0,
            alcance_km=20.0,
            ior=1.468,
            longitud_km=10.0,
            perdida_tramo_dB=2.4,
            orl_dB=None,
            eventos=[
                Evento(n=1, tipo="inicio", pos_km=0.0, perdida_dB=None, reflectancia_dB=-58.0, tipo_original="Inicio"),
                Evento(n=2, tipo="conector", pos_km=5.000, perdida_dB=0.30, reflectancia_dB=-30.0, tipo_original="Conector"),
                Evento(n=3, tipo="empalme", pos_km=5.140, perdida_dB=0.08, reflectancia_dB=None, tipo_original="Empalme"),
                Evento(n=4, tipo="fin", pos_km=10.0, perdida_dB=None, reflectancia_dB=-14.5, tipo_original="Fin"),
            ],
            secciones=[
                Seccion(inicio_km=0.0, fin_km=5.000, longitud_km=5.0, perdida_dB=1.0, pendiente_dB_km=0.20),
                Seccion(inicio_km=5.000, fin_km=5.140, longitud_km=0.140, perdida_dB=0.03, pendiente_dB_km=0.21),
                Seccion(inicio_km=5.140, fin_km=10.0, longitud_km=4.860, perdida_dB=0.97, pendiente_dB_km=0.20),
            ],
        )

        res = evaluar_medicion(med, cfg=cfg, catalogo=cat)
        codigos = [o.codigo for o in res.observaciones]
        self.assertIn("OBS-D01", codigos)
        self.assertNotIn("OBS-L12", codigos)

    def test_schermer_cole_correccion_elasto_optica(self) -> None:
        a_corr = coeficiente_curvatura_marcuse(1550.0, 10.0, correccion_elasto_optica=True)
        a_sin = coeficiente_curvatura_marcuse(
            1550.0, 10.0 * FACTOR_ELASTO_OPTICO_SILICE, correccion_elasto_optica=False
        )
        self.assertAlmostEqual(a_corr, a_sin, places=10)
        r_est = estimar_radio_curvatura_marcuse_mm(0.173, 0.876)
        self.assertIsNotNone(r_est)
        self.assertGreaterEqual(r_est, 4.0)
        self.assertLessEqual(r_est, 32.0)

    def test_clustering_1d_single_linkage(self) -> None:
        cands = [
            (4.00, "h1.pdf", 0.6),
            (4.08, "h2.pdf", 0.7),
            (4.16, "h3.pdf", 0.5),
            (9.50, "h1.pdf", 0.8),
        ]
        grupos = agrupar_fallas_1d(cands, tolerancia_km=0.10)
        self.assertEqual(len(grupos), 2)
        self.assertEqual(len(grupos[0]), 3)
        self.assertEqual(len(grupos[1]), 1)


if __name__ == "__main__":
    unittest.main()
