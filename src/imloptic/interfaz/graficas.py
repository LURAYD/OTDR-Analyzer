"""Vistas gráficas bajo demanda. Mapa Unifilar vectorial SVG y Perfil Óptico."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGraphicsScene, QGraphicsView,
    QMessageBox, QVBoxLayout, QWidget,
)

from .componentes import boton, color_estado, panel, titulo


class Mapa(QGraphicsView):
    def __init__(self, al_registrar=None):
        super().__init__()
        self._al_registrar = al_registrar
        self._resultado = None
        self._oscuro = True
        self._mostrar_rec = True
        self._fuente = "Calibri"
        self._svg_actual = ""
        self._renderer = None
        self.setScene(QGraphicsScene(self))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)

        self.aviso = titulo("Abra una traza para ver el mapa unifilar vectorial.")
        self.modo = QComboBox()
        self.modo.addItems(["LinkMap uniforme", "Proporcional (km)"])
        self.modo.setToolTip("Cambia entre espaciado uniforme legible o escala proporcional a la distancia")
        self.modo.currentIndexChanged.connect(self._redibujar)

        self.chk_detalle = QCheckBox("Detalle")
        self.chk_detalle.setChecked(True)
        self.chk_detalle.setToolTip("Mostrar estado y reflectancia en las tarjetas de evento")
        self.chk_detalle.toggled.connect(self._redibujar)

        self.btn_svg = boton("Guardar SVG", self.exportar_svg)
        self.btn_svg.setToolTip("Exportar mapa unifilar como imagen vectorial SVG (Ctrl+S)")
        self.btn_svg.setEnabled(False)
        self.btn_png = boton("Guardar PNG", self.exportar_png)
        self.btn_png.setToolTip("Exportar mapa unifilar en PNG de alta resolución")
        self.btn_png.setEnabled(False)

        self.pagina = panel(
            panel(
                self.aviso,
                None,
                self.modo,
                self.chk_detalle,
                boton("−", lambda: self.zoom(0.8)),
                boton("+", lambda: self.zoom(1.25)),
                boton("100%", self.escala_real),
                boton("Ajustar", self.ajustar),
                self.btn_svg,
                self.btn_png,
                horizontal=True,
            ),
            self,
        )
        self.auto = True

    def ajustar(self):
        self.auto = True
        if self.scene().items():
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def escala_real(self):
        self.auto = False
        self.resetTransform()

    def ir_inicio(self):
        """Desplaza el mapa al inicio del enlace (tecla Home / Fn+Izquierda)."""
        self.auto = False
        hsb = self.horizontalScrollBar()
        if hsb.maximum() <= hsb.minimum() and self.scene().items():
            self.resetTransform()
        hsb.setValue(hsb.minimum())
        vsb = self.verticalScrollBar()
        vsb.setValue((vsb.minimum() + vsb.maximum()) // 2)

    def ir_fin(self):
        """Desplaza el mapa al extremo final del enlace (tecla End / Fn+Derecha)."""
        self.auto = False
        hsb = self.horizontalScrollBar()
        if hsb.maximum() <= hsb.minimum() and self.scene().items():
            self.resetTransform()
        hsb.setValue(hsb.maximum())
        vsb = self.verticalScrollBar()
        vsb.setValue((vsb.minimum() + vsb.maximum()) // 2)

    def desplazar(self, dx: int, dy: int = 0):
        self.auto = False
        hsb = self.horizontalScrollBar()
        vsb = self.verticalScrollBar()
        if dx:
            hsb.setValue(hsb.value() + dx)
        if dy:
            vsb.setValue(vsb.value() + dy)

    def mousePressEvent(self, evento):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(evento)

    def keyPressEvent(self, evento):
        tecla = evento.key()
        mods = evento.modifiers()
        paso = 220 if (mods & Qt.KeyboardModifier.ShiftModifier) else 90
        pagina = max(240, int(self.viewport().width() * 0.75))

        if tecla == Qt.Key.Key_Home:
            if mods & Qt.KeyboardModifier.ControlModifier:
                self.ajustar()
            else:
                self.ir_inicio()
            evento.accept()
            return
        if tecla == Qt.Key.Key_End:
            self.ir_fin()
            evento.accept()
            return
        if tecla == Qt.Key.Key_PageUp:
            self.desplazar(-pagina, 0)
            evento.accept()
            return
        if tecla == Qt.Key.Key_PageDown:
            self.desplazar(pagina, 0)
            evento.accept()
            return
        if tecla == Qt.Key.Key_Left:
            self.desplazar(-paso, 0)
            evento.accept()
            return
        if tecla == Qt.Key.Key_Right:
            self.desplazar(paso, 0)
            evento.accept()
            return
        if tecla == Qt.Key.Key_Up:
            self.desplazar(0, -paso)
            evento.accept()
            return
        if tecla == Qt.Key.Key_Down:
            self.desplazar(0, paso)
            evento.accept()
            return
        if tecla in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(1.25)
            evento.accept()
            return
        if tecla in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
            self.zoom(0.8)
            evento.accept()
            return
        if tecla in (Qt.Key.Key_0, Qt.Key.Key_F, Qt.Key.Key_Escape):
            self.ajustar()
            evento.accept()
            return
        if tecla == Qt.Key.Key_1:
            self.escala_real()
            evento.accept()
            return
        if tecla == Qt.Key.Key_S and (mods & Qt.KeyboardModifier.ControlModifier):
            self.exportar_svg()
            evento.accept()
            return

        super().keyPressEvent(evento)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self.auto:
            self.ajustar()

    def zoom(self, k):
        self.auto = False
        self.scale(k, k)

    def wheelEvent(self, evento):
        self.zoom(1.2 if evento.angleDelta().y() > 0 else 1 / 1.2)

    def limpiar(self):
        self._resultado = None
        self._svg_actual = ""
        self._renderer = None
        self.scene().clear()
        self.btn_svg.setEnabled(False)
        self.btn_png.setEnabled(False)
        self.aviso.setText("Abra una traza para ver el mapa unifilar vectorial.")

    def _redibujar(self):
        if self._resultado is not None:
            self.mostrar(
                self._resultado,
                oscuro=self._oscuro,
                mostrar_recomendaciones=self._mostrar_rec,
                fuente=self._fuente,
            )

    def mostrar(self, res, oscuro=True, mostrar_recomendaciones=False, fuente="Calibri"):
        self._resultado = res
        self._oscuro = oscuro
        self._mostrar_rec = mostrar_recomendaciones
        self._fuente = fuente or "Calibri"
        self.scene().clear()
        try:
            from imloptic.unifilar import generar_unifilar_svg_texto

            proporcional = self.modo.currentIndex() == 1
            detalle = self.chk_detalle.isChecked()
            svg_texto = generar_unifilar_svg_texto(
                res,
                tema_oscuro=oscuro,
                escala_proporcional=proporcional,
                mostrar_detalle=detalle,
                mostrar_recomendaciones=mostrar_recomendaciones,
                fuente=self._fuente,
            )
            self._svg_actual = svg_texto
            datos = QByteArray(svg_texto.encode("utf-8"))
            renderer = QSvgRenderer(datos)
            if not renderer.isValid():
                raise ValueError("SVG vectorial no válido")
            self._renderer = renderer
            item = QGraphicsSvgItem()
            item.setSharedRenderer(renderer)
            self.scene().addItem(item)
            rect = QRectF(renderer.viewBoxF())
            if rect.isEmpty():
                rect = item.boundingRect()
            self.setSceneRect(rect)
            self.setBackgroundBrush(QColor("#1b1d21" if oscuro else "#ffffff"))
            self.btn_svg.setEnabled(True)
            self.btn_png.setEnabled(True)
            self.ajustar()
            self.aviso.setText(
                "Vectorial SVG · Teclado: Home/End, RePág/AvPág, Flechas, +/−, 0 (Ajustar), 1 (100%) · Rueda zoom"
            )
        except Exception as exc:
            self.btn_svg.setEnabled(False)
            self.btn_png.setEnabled(False)
            self.aviso.setText(f"Mapa no disponible · {exc}")

    def exportar_svg(self, ruta=None):
        if not self._resultado:
            return None
        sugerido = f"{self._resultado.nombre_reporte_sugerido}_unifilar.svg"
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Guardar Mapa Unifilar Vectorial (SVG)", sugerido, "SVG vectorial (*.svg)"
            )
        if not ruta:
            return None
        if not ruta.lower().endswith(".svg"):
            ruta += ".svg"
        try:
            from imloptic.unifilar import generar_unifilar_svg

            generar_unifilar_svg(
                self._resultado,
                ruta,
                tema_oscuro=self._oscuro,
                escala_proporcional=(self.modo.currentIndex() == 1),
                mostrar_detalle=self.chk_detalle.isChecked(),
                mostrar_recomendaciones=self._mostrar_rec,
                fuente=self._fuente,
            )
            if self._al_registrar:
                self._al_registrar(f"Mapa vectorial SVG guardado · {ruta}")
            return ruta
        except Exception as exc:
            QMessageBox.warning(self, "Error al exportar SVG", str(exc))
            return None

    def exportar_png(self, ruta=None):
        if not self._resultado:
            return None
        sugerido = f"{self._resultado.nombre_reporte_sugerido}_unifilar.png"
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Guardar Mapa Unifilar (PNG alta resolución)", sugerido, "Imagen PNG (*.png)"
            )
        if not ruta:
            return None
        if not ruta.lower().endswith(".png"):
            ruta += ".png"
        try:
            from imloptic.unifilar import generar_unifilar_svg_texto

            svg_texto = self._svg_actual or generar_unifilar_svg_texto(
                self._resultado,
                tema_oscuro=self._oscuro,
                escala_proporcional=(self.modo.currentIndex() == 1),
                mostrar_detalle=self.chk_detalle.isChecked(),
                mostrar_recomendaciones=self._mostrar_rec,
                fuente=self._fuente,
            )
            renderer = QSvgRenderer(QByteArray(svg_texto.encode("utf-8")))
            tam = renderer.defaultSize()
            escala = 2
            img = QImage(
                max(1, tam.width() * escala),
                max(1, tam.height() * escala),
                QImage.Format.Format_ARGB32,
            )
            img.fill(QColor("#1b1d21" if self._oscuro else "#ffffff"))
            painter = QPainter(img)
            painter.setRenderHints(
                QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
            )
            renderer.render(painter)
            painter.end()
            if not img.save(ruta, "PNG"):
                raise OSError("No se pudo escribir el archivo PNG.")
            if self._al_registrar:
                self._al_registrar(f"Mapa PNG alta resolución guardado · {ruta}")
            return ruta
        except Exception as exc:
            QMessageBox.warning(self, "Error al exportar PNG", str(exc))
            return None


def perfil_acumulado(m):
    # El salto vertical corresponde a la pérdida puntual del evento intermedio.
    x, y = [], []
    total = 0.0
    for i, ev in enumerate(m.eventos):
        if i:
            if i > len(m.secciones):
                raise ValueError("Faltan secciones para reconstruir el perfil")
            sec = m.secciones[i - 1]
            total += (
                sec.perdida_por_niveles_dB
                if (m.viavi_modo_columna == "pendiente" and sec.perdida_por_niveles_dB is not None)
                else sec.perdida_dB
            )
        x.append(ev.pos_km)
        y.append(total)
        if 0 < i < len(m.eventos) - 1:
            total += ev.perdida_dB or 0
            x.append(ev.pos_km)
            y.append(total)
    return x, y


class Perfil(QWidget):
    def __init__(self):
        super().__init__()
        self.aviso = titulo("Abra una medición para ver el perfil.")
        self.grafica = None
        QVBoxLayout(self).addWidget(self.aviso)

    def limpiar(self):
        if self.grafica is not None:
            self.grafica.clear()
        self.aviso.setText("Abra una medición para ver el perfil.")

    def mostrar(self, m, oscuro):
        try:
            import pyqtgraph as pg

            if self.grafica is None:
                self.grafica = pg.PlotWidget()
                self.layout().addWidget(self.grafica)
            g = self.grafica
            g.clear()
            g.setBackground("#18191c" if oscuro else "#ffffff")
            for lado in ("bottom", "left"):
                g.getAxis(lado).setTextPen("#d1d5db" if oscuro else "#1f2937")
            g.showGrid(x=True, y=True, alpha=0.28)
            real = len(m.curva_km) > 0 and len(m.curva_km) == len(m.curva_dB)
            x, y = (m.curva_km, m.curva_dB) if real else perfil_acumulado(m)
            g.setLabel("bottom", "Distancia", units="km")
            g.setLabel("left", "Nivel SOR" if real else "Pérdida acumulada", units="dB")
            g.plot(x, y, pen=pg.mkPen("#e5e7eb" if oscuro else "#1f2937", width=2))
            for e in m.eventos:
                linea = pg.InfiniteLine(
                    e.pos_km,
                    pen=pg.mkPen(color_estado(e.estado) or "#89959f", style=Qt.DashLine),
                )
                linea.setToolTip(f"#{e.n} · {e.tipo} · {e.pos_km} km · {e.estado}")
                g.addItem(linea)
            g.autoRange()
            self.aviso.setText(
                ("Curva SOR" if real else "Perfil calculado por secciones")
                + "   ·   Verde  Cumple     Ámbar  Tolerancia / No concluyente     Rojo  No cumple"
            )
        except Exception as exc:
            self.aviso.setText(f"Perfil no disponible · {exc}")
