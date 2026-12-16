from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from imloptic.clausulas import explicar_clausula
from imloptic.correlacion import comparar_ventanas
from imloptic.extraccion.api import cargar_pdf
from imloptic.observaciones import CatalogoObservaciones
from imloptic.recomendaciones import generar_recomendaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion
from imloptic.reporte import exportar_reporte_html
from imloptic.unifilar import generar_unifilar_svg, generar_unifilar_svg_texto

CARPETA_TRAZAS = os.path.join(BASE, "trazas_ejemplo")


class TestRecomendacionesYVectorial(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = cargar_configuracion()
        cls.cat = CatalogoObservaciones()
        ruta = os.path.join(
            CARPETA_TRAZAS,
            "Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf",
        )
        cls.ruta15 = ruta
        meds, _fmt, err = cargar_pdf(ruta)
        assert err is None and len(meds) == 2
        cls.med13 = meds[0]
        cls.med15 = meds[1]
        cls.res13 = evaluar_medicion(cls.med13, cfg=cls.cfg, catalogo=cls.cat, tipo_conector="SC/APC")
        cls.res15 = evaluar_medicion(cls.med15, cfg=cls.cfg, catalogo=cls.cat, tipo_conector="SC/APC")
        cls.res_v = comparar_ventanas(cls.med13, cls.med15, cls.cfg, cls.cat)

    def test_recomendaciones_generadas_y_priorizadas(self) -> None:
        resumen = generar_recomendaciones(
            self.res15,
            cfg=self.cfg,
            res_ventanas=self.res_v,
            factor_helicoidal_pct=1.0,
        )
        self.assertGreater(len(resumen.recomendaciones), 0)
        self.assertGreater(resumen.criticas + resumen.altas + resumen.medias, 0)
        self.assertTrue(any(r.codigo == "REC-CURV-MV" for r in resumen.recomendaciones))
        self.assertIn("recomendacion", resumen.resumen_ejecutivo.lower())

    def test_explicacion_clausulas(self) -> None:
        tit1, cuerpo1 = explicar_clausula("7.1")
        self.assertIn("7.1", tit1)
        self.assertIn("0,36", cuerpo1)

        tit2, cuerpo2 = explicar_clausula("7.1, 7.2")
        self.assertIn("7.1", cuerpo2)
        self.assertIn("7.2", cuerpo2)

        tit3, cuerpo3 = explicar_clausula("8.1.2, IEC 61746-1")
        self.assertIn("8.1.2", cuerpo3)
        self.assertIn("IEC 61746-1", cuerpo3)

    def test_unifilar_svg_vectorial_valido(self) -> None:
        for oscuro in (False, True):
            for prop in (False, True):
                svg = generar_unifilar_svg_texto(
                    self.res15,
                    tema_oscuro=oscuro,
                    escala_proporcional=prop,
                    mostrar_detalle=True,
                    mostrar_recomendaciones=True,
                    fuente="Verdana",
                )
                raiz = ET.fromstring(svg)
                self.assertTrue(raiz.tag.endswith("svg"))
                self.assertIn("IMLOptic", svg)
                self.assertIn("Verdana", svg)
                self.assertIn("➜", svg)

        svg_sin_rec = generar_unifilar_svg_texto(self.res15, mostrar_recomendaciones=False)
        self.assertNotIn("➜", svg_sin_rec)

        with tempfile.TemporaryDirectory() as tmp:
            ruta_svg = generar_unifilar_svg(self.res15, os.path.join(tmp, "mapa.svg"))
            self.assertTrue(os.path.exists(ruta_svg))
            self.assertGreater(os.path.getsize(ruta_svg), 1500)

            ruta_html = exportar_reporte_html(self.res15, os.path.join(tmp, "rep.html"), res_ventanas=self.res_v)
            contenido = open(ruta_html, "r", encoding="utf-8").read()
            self.assertIn("<svg ", contenido)


class TestInterfazEscritorio(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication
        from imloptic.interfaz.componentes import tema

        cls.app = QApplication.instance() or QApplication([])
        tema(True)

    def test_menus_eliminacion_recomendaciones_paneles_teclado_y_fuentes(self) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtWidgets import QMessageBox
        from imloptic.interfaz.sesion import Traza
        from imloptic.interfaz.ventana import Ventana

        v = Ventana()
        try:
            # 1. Barra de menús superior y marca en negrita negra sin color azul
            titulos_menu = [a.text().replace("&", "") for a in v.menuBar().actions()]
            self.assertEqual(titulos_menu, ["Archivo", "Herramientas", "Reportes", "Paneles", "Ver"])
            self.assertEqual(v.lbl_marca.text(), "IMLOptic")
            self.assertEqual(v.lbl_marca.objectName(), "marca")
            qss = self.app.styleSheet()
            self.assertIn("font-weight:900", qss)
            self.assertIn("color:#000000", qss)
            self.assertNotIn("#54d2ff", qss)
            self.assertNotIn("#006695", qss)

            # 2. Barra sin opciones duplicadas fuera de Archivo / Herramientas / Reportes / Ver
            textos_barra = [a.text() for a in v.barra.actions() if a.text()]
            self.assertEqual(textos_barra, [])

            # Ambos paneles derechos ocultos por defecto hasta elegirlos en Paneles; Bidireccional oculto por defecto
            self.assertTrue(v.dock_inspector.isHidden())
            self.assertTrue(v.dock_recomendaciones.isHidden())
            self.assertFalse(v.recomendaciones_activas)
            self.assertEqual(v.dockWidgetArea(v.dock_recomendaciones), Qt.DockWidgetArea.RightDockWidgetArea)
            self.assertFalse(v.vistas.pestana_visible("bidir"))
            self.assertFalse(v.act_bidireccional.isChecked())

            # Encender y apagar Bidireccional desde Herramientas
            v.act_bidireccional.setChecked(True)
            self.assertTrue(v.vistas.pestana_visible("bidir"))
            v.act_bidireccional.setChecked(False)
            self.assertFalse(v.vistas.pestana_visible("bidir"))

            # Explorador siempre alineado al inicio a la izquierda (elipsis derecha) y EVENTOS compacto (doble clic para ver todo)
            self.assertEqual(v.arbol.textElideMode(), Qt.TextElideMode.ElideRight)
            self.assertEqual(v.arbol.objectName(), "explorador")
            self.assertFalse(v.vistas.ev.wordWrap())
            self.assertIn("QTreeWidget#explorador", self.app.styleSheet())
            self.assertIn("QFrame#tarjeta", self.app.styleSheet())

            textos_ver = [a.text() for a in v.menu_ver.actions() if a.text()]
            self.assertIn("Tema oscuro", textos_ver)
            self.assertIn("Tipo de letra", textos_ver)

            # Cambiar fuente y tamaño desde el menú
            v.establecer_fuente("Verdana", 11)
            self.assertEqual(v.fuente_familia, "Verdana")
            self.assertEqual(v.fuente_tamano, 11)
            self.assertIn("font-family:'Verdana'", self.app.styleSheet())
            self.assertIn("font-size:11pt", self.app.styleSheet())

            # Alternar tema oscuro conserva la fuente elegida
            v.tema_accion.setChecked(False)
            self.assertFalse(v.oscuro)
            self.assertIn("font-family:'Verdana'", self.app.styleSheet())
            v.tema_accion.setChecked(True)
            self.assertTrue(v.oscuro)

            # 3. Pestañas centrales fijas (sin botón X para eliminarlas)
            self.assertFalse(v.vistas.tabs.tabsClosable())

            # 4. Cargar trazas de prueba y verificar recomendaciones + doble clic en Cláusula
            ruta = os.path.join(
                CARPETA_TRAZAS,
                "Lectura OTDR - Traza #15 - Fernandez cordoba - corozal.msor.pdf",
            )
            meds, _fmt, err = cargar_pdf(ruta)
            self.assertIsNone(err)
            grupo = v.sesion.reservar_grupos(1)
            for m in meds:
                t = Traza(m, ruta, grupo)
                t.resultado = v.sesion.evaluar(t, v.sesion.cfg)
                v.sesion.trazas.append(t)
            v.sesion.activa = v.sesion.trazas[1]
            v.refrescar()

            self.assertEqual(len(v.sesion.trazas), 2)
            # Recomendaciones apagadas y ocultas hasta que el usuario las active
            self.assertIsNone(v.resumen_rec)
            self.assertTrue(v.vistas.banner_rec.isHidden())
            self.assertTrue(v.dock_recomendaciones.isHidden())
            self.assertTrue(v.dock_inspector.isHidden())
            self.assertTrue(v.vistas.btn_calculos.isEnabled())
            self.assertEqual(v.vistas.tarjetas["cierre"].text(), "OK")
            self.assertIn("nm", v.vistas.tarjetas["lambda"].text())

            # Caso especial VeEX / 1625 nm abre automáticamente el Inspector de propiedades
            ruta_veex = os.path.join(CARPETA_TRAZAS, "Lectura OTDR - #4 - VEEX.pdf")
            meds_vx, _fmt_vx, err_vx = cargar_pdf(ruta_veex)
            self.assertIsNone(err_vx)
            t_vx = Traza(meds_vx[0], ruta_veex, v.sesion.reservar_grupos(1))
            t_vx.resultado = v.sesion.evaluar(t_vx, v.sesion.cfg)
            v.sesion.trazas.append(t_vx)
            v.seleccionar(t_vx)
            self.assertFalse(v.dock_inspector.isHidden())
            self.assertTrue(v._inspector_auto)
            # Al volver a una traza normal 1550 nm, el Inspector auto-abierto se vuelve a ocultar
            v.seleccionar(v.sesion.trazas[1])
            self.assertTrue(v.dock_inspector.isHidden())
            v.eliminar_trazas([t_vx])

            # Bloqueo de archivos duplicados por nombre (sin importar ruta ni mayúsculas)
            nuevas, dups = v._filtrar_duplicados([ruta, ruta.upper(), "/otra/carpeta/nueva.pdf"])
            self.assertEqual(len(nuevas), 1)
            self.assertEqual(len(dups), 2)

            # Memoria de cálculos paso a paso
            from imloptic.interfaz.calculos import DialogoCalculos, construir_resumen_calculos

            bloques = construir_resumen_calculos(
                v.sesion.activa.resultado,
                v.sesion.cfg,
                res_ventanas=v.ventanas,
                res_bidir=v.bidir,
            )
            self.assertGreaterEqual(len(bloques), 6)
            dlg_calc = DialogoCalculos(v, v.sesion.activa.resultado, v.sesion.cfg, res_ventanas=v.ventanas)
            dlg_calc.close()

            # Doble clic en fila de EVENTOS muestra toda la información completa
            with patch.object(QMessageBox, "information") as mock_ev_msg:
                v.vistas.ev._al_doble_clic_celda(0, 0)
                self.assertEqual(mock_ev_msg.call_count, 1)
                self.assertIn("Observación:", mock_ev_msg.call_args[0][2])

            # Doble clic en columna Cláusula de Secciones dispara mensaje con detalle normativo
            with patch.object(QMessageBox, "information") as mock_msg:
                col_cl = v.vistas.sec._col_clausula
                self.assertIsNotNone(col_cl)
                v.vistas.sec._al_doble_clic_celda(0, col_cl)
                self.assertEqual(mock_msg.call_count, 1)
                args = mock_msg.call_args[0]
                self.assertIn("7.1", args[1])

            # Encender recomendaciones desde Herramientas/Paneles (tarjetas desplegables) y luego volver a apagar
            v.establecer_recomendaciones(True)
            self.assertTrue(v.recomendaciones_activas)
            self.assertIsNotNone(v.resumen_rec)
            self.assertGreater(len(v.vistas.panel_rec.tarjetas), 0)
            self.assertTrue(v.vistas.panel_rec.tarjetas[0].cuerpo.isHidden())
            v.vistas.panel_rec.tarjetas[0].establecer_abierta(True)
            self.assertFalse(v.vistas.panel_rec.tarjetas[0].cuerpo.isHidden())
            self.assertFalse(v.vistas.banner_rec.isHidden())
            self.assertFalse(v.dock_recomendaciones.isHidden())

            # Filtros en Salto por Salto (EVENTOS)
            v.vistas.filtro_ev.setCurrentText("Solo fallas (NO CUMPLE)")
            ocultas = sum(v.vistas.ev.isRowHidden(i) for i in range(v.vistas.ev.rowCount()))
            self.assertGreater(ocultas, 0)
            v.vistas.filtro_ev.setCurrentText("Todos los eventos")
            self.assertEqual(sum(v.vistas.ev.isRowHidden(i) for i in range(v.vistas.ev.rowCount())), 0)

            v.establecer_recomendaciones(False)
            self.assertFalse(v.recomendaciones_activas)
            self.assertIsNone(v.resumen_rec)
            self.assertTrue(v.vistas.banner_rec.isHidden())
            self.assertTrue(v.dock_recomendaciones.isHidden())

            v.establecer_recomendaciones(True)
            self.assertTrue(v.recomendaciones_activas)
            self.assertIsNotNone(v.resumen_rec)
            self.assertFalse(v.vistas.banner_rec.isHidden())

            # 5. Mapa vectorial SVG + comandos de teclado (Home, End, PgUp, PgDn, Flechas, +/-, 0, 1)
            v.vistas.enfocar_pestana("mapa")
            self.assertGreater(len(v.vistas.mapa.scene().items()), 0)
            self.assertIn("Verdana", v.vistas.mapa._svg_actual)
            v.vistas.mapa.escala_real()
            for tecla in (
                Qt.Key.Key_End,
                Qt.Key.Key_Home,
                Qt.Key.Key_PageDown,
                Qt.Key.Key_PageUp,
                Qt.Key.Key_Right,
                Qt.Key.Key_Left,
                Qt.Key.Key_Plus,
                Qt.Key.Key_Minus,
                Qt.Key.Key_1,
                Qt.Key.Key_0,
            ):
                ev = QKeyEvent(QKeyEvent.Type.KeyPress, tecla, Qt.KeyboardModifier.NoModifier)
                v.vistas.mapa.keyPressEvent(ev)
                self.assertTrue(ev.isAccepted())

            with tempfile.TemporaryDirectory() as tmp:
                svg_out = v.vistas.mapa.exportar_svg(os.path.join(tmp, "gui_mapa.svg"))
                png_out = v.vistas.mapa.exportar_png(os.path.join(tmp, "gui_mapa.png"))
                self.assertIsNotNone(svg_out)
                self.assertIsNotNone(png_out)
                self.assertTrue(os.path.exists(svg_out))
                self.assertTrue(os.path.exists(png_out))
                self.assertGreater(os.path.getsize(png_out), 1000)

            # 6. Abrir y ocultar Inspector de propiedades (oculto por defecto) desde Paneles/Herramientas
            v.show()
            self.app.processEvents()
            v.enfocar_inspector()
            self.app.processEvents()
            self.assertFalse(v.dock_inspector.isHidden())
            v.dock_inspector.toggleViewAction().trigger()
            self.app.processEvents()
            self.assertTrue(v.dock_inspector.isHidden())

            # 7. Eliminar una traza y luego eliminar todas las restantes
            primera = v.sesion.trazas[0]
            v.eliminar_trazas([primera])
            self.assertEqual(len(v.sesion.trazas), 1)
            self.assertIsNotNone(v.sesion.activa)

            v.vaciar_trazas(confirmar=False)
            self.assertEqual(len(v.sesion.trazas), 0)
            self.assertIsNone(v.sesion.activa)
            self.assertEqual(v.arbol.topLevelItemCount(), 0)
            self.assertEqual(v.vistas.lote.rowCount(), 0)
            self.assertFalse(v.btn_elim_arbol.isEnabled())
            self.assertFalse(v.btn_vaciar_arbol.isEnabled())
        finally:
            v.close()


if __name__ == "__main__":
    unittest.main()
