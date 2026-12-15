"""Paleta neutra sin azul, tipografía configurable, tablas técnicas y controles compactos."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from imloptic.clausulas import explicar_clausula

FUENTES_DISPONIBLES = (
    "Calibri",
    "Segoe UI",
    "Arial",
    "Verdana",
    "Trebuchet MS",
    "Candara",
    "Georgia",
    "Consolas",
)

FUENTE_ACTUAL = "Calibri"
TAMANO_ACTUAL = 10
colores = ("#39d98a", "#ffb747", "#ff4d4f", "#492226")


def tema(oscuro, fuente=None, tamano=None):
    global colores, FUENTE_ACTUAL, TAMANO_ACTUAL
    if fuente:
        FUENTE_ACTUAL = fuente
    if tamano:
        TAMANO_ACTUAL = int(tamano)
    f_esc = FUENTE_ACTUAL.replace("'", "\\'")
    sz = TAMANO_ACTUAL
    sz_marca = max(sz + 2, 11)
    sz_datos = max(sz, 9)

    if oscuro:
        fondo, panel_c, borde, texto, acento, seleccion, borde_acento, btn_bg = (
            "#18191c", "#222428", "#363a42", "#eceef2", "#f2f4f7", "#343840", "#8c939f", "#2c3037"
        )
        marca_css = (
            f"background:#f2f4f7;color:#000000;font-family:'{f_esc}';"
            f"font-size:{sz_marca}pt;font-weight:900;padding:3px 10px;"
            "border-radius:4px;letter-spacing:0.4px;"
        )
        colores = ("#39d98a", "#ffb747", "#ff4d4f", "#492226")
    else:
        fondo, panel_c, borde, texto, acento, seleccion, borde_acento, btn_bg = (
            "#ffffff", "#f3f4f6", "#d1d5db", "#111827", "#111827", "#e5e7eb", "#4b5563", "#e8eaee"
        )
        marca_css = (
            f"background:transparent;color:#000000;font-family:'{f_esc}';"
            f"font-size:{sz_marca}pt;font-weight:900;padding:3px 8px;"
            "letter-spacing:0.4px;"
        )
        colores = ("#0f7a44", "#9a5b00", "#b91c1c", "#fee2e2")

    paleta = QPalette()
    for rol, color in {
        "Window": panel_c,
        "WindowText": texto,
        "Base": fondo,
        "AlternateBase": panel_c,
        "Text": texto,
        "Button": panel_c,
        "ButtonText": texto,
        "Highlight": seleccion,
        "HighlightedText": texto,
        "ToolTipBase": panel_c,
        "ToolTipText": texto,
    }.items():
        paleta.setColor(getattr(QPalette.ColorRole, rol), QColor(color))

    app = QApplication.instance()
    if app is None:
        return
    app.setFont(QFont(FUENTE_ACTUAL, sz))
    app.setPalette(paleta)
    app.setStyleSheet(f"""
    QWidget {{font-family:'{f_esc}';font-size:{sz}pt;}}
    QMainWindow::separator, QSplitter::handle {{background:{borde};width:3px;height:3px;}}
    QDockWidget::title, QLabel#titulo {{padding:5px;color:{acento};font-weight:700;}}
    QLabel#marca {{{marca_css}}}
    QLabel#submarca {{color:{borde_acento};font-weight:600;padding:0 6px;}}
    QToolBar {{spacing:3px;padding:4px 6px;border-bottom:1px solid {borde};}}
    QMenuBar {{background:{panel_c};border-bottom:1px solid {borde};spacing:2px;}}
    QMenuBar::item {{padding:5px 10px;border-radius:4px;background:transparent;}}
    QMenuBar::item:selected {{background:{btn_bg};}}
    QToolButton,QPushButton {{padding:5px 9px;border:1px solid transparent;border-radius:4px;}}
    QPushButton {{background:{btn_bg};border-color:{borde};}}
    QToolButton:hover,QPushButton:hover {{background:{seleccion};border-color:{borde_acento};}}
    QToolButton:disabled,QPushButton:disabled {{color:#818894;background:{panel_c};}}
    QTableWidget,QTreeWidget,QPlainTextEdit,QScrollArea,QTabWidget::pane {{
        border:1px solid {borde};gridline-color:{borde};}}
    QTableWidget,QPlainTextEdit,QAbstractSpinBox,QLabel#datos {{
        font-family:'{f_esc}';font-size:{sz_datos}pt;}}
    QHeaderView::section {{background:{panel_c};padding:4px 6px;border:0;border-right:1px solid {borde};
        border-bottom:1px solid {borde};font-weight:700;}}
    QTabBar::tab {{padding:6px 11px;border-top:2px solid transparent;}}
    QTabBar::tab:selected {{color:{acento};background:{fondo};border-top-color:{acento};font-weight:700;}}
    QLineEdit,QComboBox,QAbstractSpinBox {{padding:3px 5px;border:1px solid {borde};background:{fondo};}}
    QTreeWidget::item {{padding:4px 1px;}}
    QStatusBar {{border-top:1px solid {borde};}}
    """)


def color_estado(estado):
    s = estado.upper()
    if "NO CUMPLE" in s or "NO CONFORME" in s or s in ("FAIL", "CRÍTICA", "CRITICA"):
        return colores[2]
    if "TOLERANCIA" in s or "NO CONCLUYENTE" in s or s in ("ALTA", "MEDIA"):
        return colores[1]
    if "CUMPLE" in s or "EN BUENAS" in s or s in ("OK", "PREVENTIVA"):
        return colores[0]
    return None


def panel(*hijos, horizontal=False):
    w = QWidget()
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    layout.setContentsMargins(4, 3, 4, 3)
    layout.setSpacing(4)
    for hijo in hijos:
        if hijo is None:
            layout.addStretch()
        else:
            layout.addWidget(hijo)
    return w


def titulo(texto):
    w = QLabel(texto)
    w.setObjectName("titulo")
    w.setWordWrap(True)
    return w


def boton(texto, funcion):
    w = QPushButton(texto)
    w.clicked.connect(lambda: funcion())
    return w


class Tabla(QTableWidget):
    def __init__(self, cabecera, editable=False):
        campos = cabecera.split("|")
        super().__init__(0, len(campos))
        self._campos = campos
        self._col_clausula = next(
            (i for i, c in enumerate(campos) if c.strip().lower() in ("cláusula", "clausula")),
            None,
        )
        self._col_observacion = next(
            (i for i, c in enumerate(campos) if c.strip().lower() in ("observación", "observacion")),
            None,
        )
        self.setHorizontalHeaderLabels(campos)
        self.horizontalHeader().setStretchLastSection(True)
        self.verticalHeader().setVisible(editable)
        self.verticalHeader().setDefaultSectionSize(27)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollMode(self.ScrollMode.ScrollPerPixel)
        if not editable:
            self.setEditTriggers(self.EditTrigger.NoEditTriggers)
            self.setSelectionBehavior(self.SelectionBehavior.SelectRows)
        if (self._col_clausula is not None or self._col_observacion is not None) and not editable:
            self.cellDoubleClicked.connect(self._al_doble_clic_celda)

    def habilitar_ajuste_texto(self, ajustar_ultima=True):
        self.setWordWrap(True)
        self.verticalHeader().setSectionResizeMode(self.verticalHeader().ResizeMode.ResizeToContents)
        if ajustar_ultima and self.columnCount() > 0:
            self._ajustar_ultima = True
            self.horizontalHeader().setSectionResizeMode(
                self.columnCount() - 1, QHeaderView.ResizeMode.Stretch
            )

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self.wordWrap() and self.rowCount():
            self.resizeRowsToContents()

    def _al_doble_clic_celda(self, fila, col):
        item = self.item(fila, col)
        if item is None:
            return
        if col == self._col_clausula:
            self.mostrar_mensaje_clausula(item.text())
        elif col == self._col_observacion and item.text().strip() not in ("", "—"):
            QMessageBox.information(self, "Detalle de observación", item.text())

    def mostrar_mensaje_clausula(self, texto_clausula):
        titulo_dlg, detalle = explicar_clausula(texto_clausula)
        QMessageBox.information(self, titulo_dlg, detalle)

    def llenar(self, filas, fallos=()):
        scroll = self.verticalScrollBar().value()
        filas = list(filas)
        self.setRowCount(0)
        self.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            for j, valor in enumerate(fila):
                texto = "—" if valor is None else (
                    f"{valor:.4f}" if isinstance(valor, float) else str(valor)
                )
                item = QTableWidgetItem(texto)
                if j == self._col_clausula and texto not in ("", "—"):
                    item.setToolTip(f"Cláusula {texto} · Doble clic para ver explicación normativa")
                    f = item.font()
                    f.setUnderline(True)
                    item.setFont(f)
                else:
                    item.setToolTip(texto)
                if isinstance(valor, (float, int)):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                color = color_estado(texto) if len(texto) < 55 else None
                if i in fallos or color == colores[2]:
                    item.setBackground(QColor(colores[3]))
                    color = colores[2]
                if color:
                    item.setForeground(QColor(color))
                self.setItem(i, j, item)
        self.resizeColumnsToContents()
        ajustar_ultima = getattr(self, "_ajustar_ultima", False)
        for j in range(self.columnCount()):
            ancho = self.columnWidth(j) + 12
            es_ultima = j == self.columnCount() - 1
            cab = self.horizontalHeaderItem(j).text()
            if es_ultima:
                if ajustar_ultima:
                    continue
                if cab == "Cláusula":
                    ancho = 96
                else:
                    ancho = max(ancho, 220)
                self.setColumnWidth(j, ancho)
            else:
                self.setColumnWidth(j, min(ancho, 220))
        if self.wordWrap():
            self.resizeRowsToContents()
        self.verticalScrollBar().setValue(scroll)
