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
        fondo, panel_c, panel_exp, borde, texto, acento, seleccion, borde_acento, btn_bg, tarjeta_bg, titulo_dock, tab_inact = (
            "#18191c", "#212328", "#1f2228", "#363a42", "#eceef2", "#f2f4f7", "#343840", "#8c939f", "#2c3037",
            "#24272e", "#282b33", "#23262d"
        )
        marca_css = (
            f"background:#f2f4f7;color:#000000;font-family:'{f_esc}';"
            f"font-size:{sz_marca}pt;font-weight:900;padding:3px 10px;"
            "border-radius:4px;letter-spacing:0.4px;"
        )
        colores = ("#39d98a", "#ffb747", "#ff5a5f", "#2b2124")
    else:
        fondo, panel_c, panel_exp, borde, texto, acento, seleccion, borde_acento, btn_bg, tarjeta_bg, titulo_dock, tab_inact = (
            "#ffffff", "#e9ebef", "#eef0f3", "#c8cdd6", "#111827", "#111827", "#d9dde5", "#4b5563", "#e2e5eb",
            "#f1f3f6", "#dfe2e8", "#e4e7ec"
        )
        marca_css = (
            f"background:transparent;color:#000000;font-family:'{f_esc}';"
            f"font-size:{sz_marca}pt;font-weight:900;padding:3px 8px;"
            "letter-spacing:0.4px;"
        )
        colores = ("#0f7a44", "#9a5b00", "#b91c1c", "#fff1f2")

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
    QMainWindow, QDialog {{background:{panel_c};}}
    QMainWindow::separator, QSplitter::handle {{background:{borde};width:3px;height:3px;}}
    QDockWidget {{background:{panel_c};}}
    QDockWidget::title {{background:{titulo_dock};padding:6px 8px;color:{acento};font-weight:700;
        border-bottom:1px solid {borde};}}
    QLabel#titulo {{padding:4px 5px;color:{acento};font-weight:700;}}
    QLabel#marca {{{marca_css}}}
    QLabel#submarca {{color:{borde_acento};font-weight:600;padding:0 6px;}}
    QWidget#panel_explorador {{background:{panel_exp};}}
    QTreeWidget#explorador, QListWidget#explorador {{background:{panel_exp};alternate-background-color:{tab_inact};
        border:1px solid {borde};}}
    QTreeWidget#explorador::item:selected, QListWidget#explorador::item:selected {{background:{seleccion};color:{texto};font-weight:700;}}
    QListWidget#explorador::item {{padding:7px 8px;border-radius:4px;}}
    QFrame#tarjeta, QFrame#tarjeta_calc {{background:{tarjeta_bg};border:1px solid {borde};
        border-radius:6px;}}
    QLabel#tarjeta_etq {{color:{borde_acento};font-size:{max(sz - 2, 7)}pt;font-weight:700;}}
    QLabel#tarjeta_val {{color:{acento};font-size:{max(sz + 1, 9)}pt;font-weight:700;}}
    QToolBar {{background:{panel_c};spacing:3px;padding:4px 6px;border-bottom:1px solid {borde};}}
    QMenuBar {{background:{titulo_dock};border-bottom:1px solid {borde};spacing:2px;}}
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
    QHeaderView::section {{background:{titulo_dock};padding:4px 6px;border:0;border-right:1px solid {borde};
        border-bottom:1px solid {borde};font-weight:700;}}
    QTabBar::tab {{background:{tab_inact};padding:6px 11px;border-top:2px solid transparent;
        border-right:1px solid {borde};}}
    QTabBar::tab:selected {{color:{acento};background:{fondo};border-top-color:{acento};font-weight:700;}}
    QLineEdit,QComboBox,QAbstractSpinBox {{padding:3px 5px;border:1px solid {borde};background:{fondo};}}
    QTreeWidget::item {{padding:4px 1px;}}
    QStatusBar {{background:{titulo_dock};border-top:1px solid {borde};}}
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
            (
                i
                for i, c in enumerate(campos)
                if c.strip().lower() in ("observación", "observacion", "recomendación", "recomendacion", "detalle")
            ),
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
            return
        if self._col_observacion is not None:
            partes = []
            for j, cab in enumerate(self._campos):
                w = self.cellWidget(fila, j)
                if w is not None and hasattr(w, "currentText"):
                    val = w.currentText()
                else:
                    it = self.item(fila, j)
                    val = it.text().strip() if it is not None else ""
                if val and val != "—":
                    partes.append(f"{cab}: {val}")
            if partes:
                QMessageBox.information(self, "Detalle completo", "\n\n".join(partes))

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
                if i in fallos:
                    item.setBackground(QColor(colores[3]))
                if color == colores[2]:
                    f_crit = item.font()
                    f_crit.setBold(True)
                    item.setFont(f_crit)
                    item.setForeground(QColor(colores[2]))
                elif color:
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
                    ancho = min(max(ancho, 180), 260)
                self.setColumnWidth(j, ancho)
            else:
                self.setColumnWidth(j, min(ancho, 220))
        if self.wordWrap():
            self.resizeRowsToContents()
        self.verticalScrollBar().setValue(scroll)
        self.horizontalScrollBar().setValue(0)
