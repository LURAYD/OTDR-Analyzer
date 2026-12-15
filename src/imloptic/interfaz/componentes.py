"""Paleta común, tablas técnicas y controles compactos."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)


def tema(oscuro):
    global colores
    if oscuro:
        fondo, panel, borde, texto, acento, seleccion = (
            "#1e1f22", "#2b2d30", "#3c3f41", "#e1e5ea", "#54d2ff", "#164866")
        colores = ("#39d98a", "#ffb747", "#ff4d4f", "#492226")
    else:
        fondo, panel, borde, texto, acento, seleccion = (
            "#ffffff", "#eef2f6", "#c6d0dc", "#182536", "#006695", "#c5e9ff")
        colores = ("#006638", "#8a5200", "#ad1321", "#ffe3e5")
    paleta = QPalette()
    for rol, color in {"Window": panel, "WindowText": texto, "Base": fondo, "AlternateBase": panel,
                       "Text": texto, "Button": panel, "ButtonText": texto, "Highlight": seleccion,
                       "HighlightedText": texto, "ToolTipBase": panel, "ToolTipText": texto}.items():
        paleta.setColor(getattr(QPalette.ColorRole, rol), QColor(color))
    app = QApplication.instance()
    app.setPalette(paleta)
    app.setStyleSheet(f"""
    QWidget {{font: 9pt 'Segoe UI';}}
    QMainWindow::separator, QSplitter::handle {{background:{borde};width:3px;height:3px;}}
    QDockWidget::title, QLabel#titulo {{padding:5px;color:{acento};font-weight:600;}}
    QToolBar {{spacing:2px;padding:4px;border-bottom:1px solid {borde};}}
    QToolButton,QPushButton {{padding:5px;border:1px solid transparent;border-radius:3px;}}
    QPushButton {{border-color:{borde};}}
    QToolButton:hover,QPushButton:hover {{background:{seleccion};border-color:{acento};}}
    QToolButton:disabled,QPushButton:disabled {{color:#818894;}}
    QTableWidget,QTreeWidget,QPlainTextEdit,QScrollArea,QTabWidget::pane {{
        border:1px solid {borde};gridline-color:{borde};}}
    QTableWidget,QPlainTextEdit,QAbstractSpinBox,QLabel#datos {{font:10pt Consolas;}}
    QHeaderView::section {{background:{panel};padding:4px;border:0;border-right:1px solid {borde};
        border-bottom:1px solid {borde};font-weight:600;}}
    QTabBar::tab {{padding:6px 9px;border-top:2px solid transparent;}}
    QTabBar::tab:selected {{color:{acento};background:{fondo};border-top-color:{acento};}}
    QLineEdit,QComboBox,QAbstractSpinBox {{padding:3px;border:1px solid {borde};background:{fondo};}}
    QTreeWidget::item {{padding:4px 1px;}}
    QStatusBar {{border-top:1px solid {borde};}}
    """)


def color_estado(estado):
    s = estado.upper()
    if "NO CUMPLE" in s or "NO CONFORME" in s or s == "FAIL":
        return colores[2]
    if "TOLERANCIA" in s or "NO CONCLUYENTE" in s:
        return colores[1]
    if "CUMPLE" in s or "EN BUENAS" in s or s == "OK":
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
        self.setHorizontalHeaderLabels(campos)
        self.horizontalHeader().setStretchLastSection(True)
        self.verticalHeader().setVisible(editable)
        self.verticalHeader().setDefaultSectionSize(27)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        if not editable:
            self.setEditTriggers(self.EditTrigger.NoEditTriggers)
            self.setSelectionBehavior(self.SelectionBehavior.SelectRows)

    def llenar(self, filas, fallos=()):
        scroll = self.verticalScrollBar().value()
        filas = list(filas)
        self.setRowCount(0)
        self.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            for j, valor in enumerate(fila):
                texto = "—" if valor is None else (
                    f"{valor:.4f}" if isinstance(valor, float) else str(valor))
                item = QTableWidgetItem(texto)
                item.setToolTip(texto)
                if isinstance(valor, (float, int)):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                color = color_estado(texto) if len(texto) < 55 else None
                if i in fallos or color == colores[2]:
                    item.setBackground(QColor(colores[3]))
                    color = colores[2]
                if color:
                    item.setForeground(QColor(color))
                self.setItem(i, j, item)
        self.resizeColumnsToContents()
        for j in range(self.columnCount()):
            ancho = self.columnWidth(j) + 9
            if j == self.columnCount() - 1:
                ancho = 300 if self.wordWrap() else min(ancho, 600)
                if self.horizontalHeaderItem(j).text() == "Cláusula":
                    ancho = 92
            self.setColumnWidth(j, min(ancho, 600))
        self.verticalScrollBar().setValue(scroll)
