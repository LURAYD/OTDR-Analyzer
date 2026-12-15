"""Vistas bajo demanda. Ningún módulo opcional condiciona el arranque."""
from tempfile import TemporaryDirectory
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QWidget, QVBoxLayout

from .componentes import boton, color_estado, panel, titulo


class Mapa(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.aviso = titulo("Abra una traza para ver el mapa.")
        self.pagina = panel(panel(self.aviso, None, boton("−", lambda: self.zoom(.8)),
                                  boton("+", lambda: self.zoom(1.25)), boton("Ajustar", self.ajustar),
                                  horizontal=True), self)
        self.auto = True

    def ajustar(self):
        self.auto = True
        if self.scene().items():
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self.auto:
            self.ajustar()

    def zoom(self, k):
        self.auto = False
        self.scale(k, k)

    def wheelEvent(self, evento):
        self.zoom(1.2 if evento.angleDelta().y() > 0 else 1/1.2)

    def mostrar(self, res):
        self.scene().clear()
        try:
            from imloptic.unifilar import generar_unifilar_png
            with TemporaryDirectory() as tmp:
                ruta = str(Path(tmp) / "mapa.png")
                generar_unifilar_png(res, ruta)
                imagen = QPixmap(ruta)
            if imagen.isNull():
                raise ValueError("PNG no válido")
            self.scene().addPixmap(imagen)
            self.setSceneRect(self.scene().itemsBoundingRect())
            self.ajustar()
            self.aviso.setText("Rueda para ampliar · Arrastre para desplazar")
        except Exception as exc:
            self.aviso.setText(f"Mapa no disponible · {exc}")


def perfil_acumulado(m):
    # El salto vertical corresponde a la pérdida puntual del evento intermedio.
    x, y = [], []
    total = 0.
    for i, ev in enumerate(m.eventos):
        if i:
            if i > len(m.secciones):
                raise ValueError("Faltan secciones para reconstruir el perfil")
            sec = m.secciones[i-1]
            total += sec.perdida_por_niveles_dB if (
                m.viavi_modo_columna == "pendiente" and sec.perdida_por_niveles_dB is not None
            ) else sec.perdida_dB
        x.append(ev.pos_km)
        y.append(total)
        if 0 < i < len(m.eventos)-1:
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

    def mostrar(self, m, oscuro):
        try:
            import pyqtgraph as pg
            if self.grafica is None:
                self.grafica = pg.PlotWidget()
                self.layout().addWidget(self.grafica)
            g = self.grafica
            g.clear()
            g.setBackground("#1e1f22" if oscuro else "white")
            for lado in ("bottom", "left"):
                g.getAxis(lado).setTextPen("#c4ced8" if oscuro else "#263448")
            g.showGrid(x=True, y=True, alpha=.28)
            real = len(m.curva_km) > 0 and len(m.curva_km) == len(m.curva_dB)
            x, y = (m.curva_km, m.curva_dB) if real else perfil_acumulado(m)
            g.setLabel("bottom", "Distancia", units="km")
            g.setLabel("left", "Nivel SOR" if real else "Pérdida acumulada", units="dB")
            g.plot(x, y, pen=pg.mkPen("#39c7f2" if oscuro else "#0067a0", width=2))
            for e in m.eventos:
                linea = pg.InfiniteLine(e.pos_km, pen=pg.mkPen(color_estado(e.estado) or "#89959f",
                                                             style=Qt.DashLine))
                linea.setToolTip(f"#{e.n} · {e.tipo} · {e.pos_km} km · {e.estado}")
                g.addItem(linea)
            g.autoRange()
            self.aviso.setText(("Curva SOR" if real else "Perfil calculado por secciones") +
                               "   ·   Verde  Cumple     Ámbar  Tolerancia / No concluyente     Rojo  No cumple")
        except Exception as exc:
            self.aviso.setText(f"Perfil no disponible · {exc}")
