"""Controles del inspector, respaldo R8 y edición segura de configuración."""
import json
from copy import deepcopy
from math import isfinite
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea, QSpinBox, QTableWidgetItem,
    QVBoxLayout, QWidget,
)
from imloptic.extraccion.manual import (
    cargar_csv_manual, construir_desde_filas_manuales, exportar_csv_manual,
)
from .componentes import Tabla, boton, panel, titulo
from .sesion import CONFIG

IDENTIDAD = ("origen", "extremo", "fibra", "cable", "operario", "fecha")
PARAMETROS = {
    "pendiente_usuario_dB_km": "Pendiente (dB/km)",
    "bobina_lanzamiento_m": "Lanzamiento (m)",
    "bobina_recepcion_m": "Recepción (m)",
    "pmd_ps_raiz_km": "PMD (ps/√km)",
    "factor_helicoidal_pct": "Helicoidal (%)",
}


class _SpinSeguro(QDoubleSpinBox):
    """Evita cambiar valores accidentalmente al hacer scroll con la rueda del ratón."""

    def wheelEvent(self, evento):
        if self.hasFocus():
            super().wheelEvent(evento)
        else:
            evento.ignore()


def numero(valor, minimo=0, decimales=4, maximo=1000000):
    w = _SpinSeguro()
    w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    w.setDecimals(decimales)
    w.setRange(minimo, maximo)
    w.setSingleStep(10 ** -min(decimales, 2))
    w.setKeyboardTracking(False)
    w.setValue(valor)
    return w


class Inspector(QScrollArea):
    def __init__(self, cambio, editar):
        super().__init__()
        self.setWidgetResizable(True)
        interior = QWidget()
        self.setWidget(interior)
        f = QFormLayout(interior)
        f.setContentsMargins(7, 4, 7, 4)
        f.setVerticalSpacing(5)
        f.addRow(titulo("PARÁMETROS DE EVALUACIÓN"))
        self.con = QComboBox()
        self.con.addItems(["SC/APC", "FC/UPC", "FC/SPC"])
        self.con.setToolTip("Tipo de conector del enlace: define el límite de reflectancia (SC/APC ≤ -55 dB, FC/UPC ≤ -40 dB, FC/SPC ≤ -35 dB).")
        f.addRow("Conector", self.con)
        self.onda = QSpinBox()
        self.onda.setRange(1, 9999)
        self.onda.setKeyboardTracking(False)
        self.onda.setToolTip("Longitud de onda de prueba en nanómetros (1310 nm = 2.ª ventana, 1550 nm = 3.ª ventana).")
        f.addRow("λ (nm)", self.onda)
        self.ior = numero(1.467, 1, 7)
        self.ior.setMaximum(3)
        self.ior.setToolTip("IOR (Índice de Refracción de Grupo): propiedad del vidrio usada por el OTDR para convertir tiempo en kilómetros.")
        f.addRow("IOR", self.ior)
        ayudas_param = {
            "pendiente_usuario_dB_km": "Pendiente máxima de atenuación (dB/km) declarada por el fabricante. Déjelo en 'Sin definir' para usar la Norma.",
            "bobina_lanzamiento_m": "Longitud de la bobina de lanzamiento al inicio (Norma pide ≥ 1000 m para poder evaluar el conector de origen).",
            "bobina_recepcion_m": "Longitud de la bobina de recepción al final (necesaria para evaluar el conector del extremo).",
            "pmd_ps_raiz_km": "PMD (Dispersión por Modo de Polarización, ps/√km): ensanchamiento del pulso por imperfecciones de la fibra (límite ≤ 0.5).",
            "factor_helicoidal_pct": "Factor helicoidal (%): porcentaje extra de fibra enrollada dentro del cable respecto a la distancia física.",
        }
        self.param = {}
        rangos_param = {
            "pendiente_usuario_dB_km": (-0.01, 2.0, 0.01),
            "bobina_lanzamiento_m": (0.0, 20000.0, 100.0),
            "bobina_recepcion_m": (0.0, 20000.0, 100.0),
            "pmd_ps_raiz_km": (-0.01, 10.0, 0.05),
            "factor_helicoidal_pct": (0.0, 10.0, 0.1),
        }
        for nombre, etiqueta in PARAMETROS.items():
            opcional = nombre.startswith(("pendiente", "pmd"))
            vmin, vmax, paso = rangos_param[nombre]
            w = numero(vmin if opcional else 0.0, vmin, 4, vmax)
            w.setSingleStep(paso)
            if opcional:
                w.setSpecialValueText("Sin definir")
            w.setToolTip(ayudas_param.get(nombre, ""))
            self.param[nombre] = w
            f.addRow(etiqueta, w)
        self.uni = QCheckBox("Unidireccional autorizada")
        self.uni.setToolTip("Marque esta casilla solo si el proyecto autorizó oficialmente medir desde un solo extremo (quita el aviso 'preliminar').")
        f.addRow(self.uni)
        f.addRow(boton("Editar umbrales JSON…", editar))
        f.addRow(titulo("IDENTIFICACIÓN   /   ANEXO I"))
        self.campos = {}
        for nombre in IDENTIDAD:
            w = QLineEdit()
            w.setAlignment(Qt.AlignmentFlag.AlignLeft)
            f.addRow(nombre.capitalize(), w)
            self.campos[nombre] = w
            w.editingFinished.connect(cambio)
        self.nombre_rep = QLineEdit()
        self.nombre_rep.setPlaceholderText("Automático (Anexo I)")
        self.nombre_rep.setToolTip("Nombre personalizado con el que se guardará el PDF, Excel, HTML o Mapa al exportar.")
        f.addRow("Nombre archivo", self.nombre_rep)
        self.nombre_rep.editingFinished.connect(cambio)
        self.con.currentIndexChanged.connect(cambio)
        self.uni.toggled.connect(cambio)
        for w in [self.onda, self.ior, *self.param.values()]:
            w.valueChanged.connect(cambio)
        self.setEnabled(False)

    def limpiar(self):
        self.setEnabled(False)
        for w in self.campos.values():
            w.clear()
        self.nombre_rep.clear()

    def mostrar(self, t, cfg):
        self.setEnabled(True)
        self.onda.setValue(t.base.lambda_nm)
        self.ior.setValue(t.base.ior)
        self.con.setCurrentText(t.opciones.get("tipo_conector", "SC/APC"))
        self.uni.setChecked(t.opciones.get("unidir_autorizada", cfg["medicion_unidireccional_autorizada"]))
        for nombre, w in self.param.items():
            defecto = cfg["factor_helicoidal_por_defecto"] if nombre.startswith("factor") else w.minimum()
            valor = t.opciones.get(nombre, defecto)
            w.setValue(defecto if valor is None else valor)
        for nombre, w in self.campos.items():
            w.setText(getattr(t.base, nombre) or "")
            w.setCursorPosition(0)
        self.nombre_rep.setText(t.nombre_reporte or "")
        if t.resultado and t.resultado.nombre_reporte_sugerido:
            self.nombre_rep.setPlaceholderText(t.resultado.nombre_reporte_sugerido)
        self.nombre_rep.setCursorPosition(0)

    def aplicar(self, t):
        t.base.lambda_nm = self.onda.value()
        t.base.ior = self.ior.value()
        for nombre, w in self.campos.items():
            setattr(t.base, nombre, w.text().strip())
        t.nombre_reporte = self.nombre_rep.text().strip()
        t.opciones = {k: w.value() if w.value() > w.minimum() or not k.startswith(("pendiente", "pmd")) else None for k, w in self.param.items()}
        t.opciones.update(tipo_conector=self.con.currentText(), unidir_autorizada=self.uni.isChecked())


class Manual(QWidget):
    claves = ("n", "tipo", "pos_km", "perdida_dB", "reflectancia_dB", "seccion_long_km", "seccion_perdida_dB")

    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.tabla = Tabla("Nº|Tipo|Pos. km|Pérd. dB|Refl. dB|Sección km|Sección dB", True)
        self.tabla.setRowCount(6)
        self.onda = QSpinBox()
        self.onda.setRange(1, 9999)
        self.onda.setValue(1550)
        self.pulso = numero(300, .001, 3)
        self.alcance = numero(80, .001, 3)
        self.total = QLineEdit()
        self.total.setPlaceholderText("Automática")
        self.origen = None
        self.nombre = "manual.csv"
        self.aviso = titulo("R8   /   La sección de cada fila comienza en el evento anterior.")
        layout = QVBoxLayout(self)
        layout.addWidget(self.aviso)
        layout.addWidget(panel(boton("Copiar activa", self.copiar), boton("Importar CSV", self.importar),
                               boton("Exportar CSV", lambda: self.procesar(True)),
                               boton("Evaluar tabla manual", self.procesar), None, horizontal=True))
        layout.addWidget(panel(titulo("λ nm"), self.onda, titulo("Pulso ns"), self.pulso,
                               titulo("Alcance km"), self.alcance, titulo("Total dB"), self.total,
                               horizontal=True))
        layout.addWidget(self.tabla)
        layout.addWidget(panel(boton("+ Fila", lambda: self.tabla.insertRow(self.tabla.rowCount())),
                               boton("Eliminar fila", self.eliminar), boton("Nueva tabla", self.nueva),
                               None, horizontal=True))

    def nueva(self):
        self.origen = None
        self.nombre = "manual.csv"
        self.tabla.clearContents()
        self.tabla.setRowCount(6)
        self.total.clear()
        self.aviso.setText("R8 · Nueva medición")

    def eliminar(self):
        if self.tabla.currentRow() >= 0:
            self.tabla.removeRow(self.tabla.currentRow())

    def copiar(self):
        t = self.ventana.sesion.activa
        if t:
            self.cargar(t.base)
        else:
            self.aviso.setText("Seleccione primero una medición en el explorador.")

    def importar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar tabla", "", "CSV (*.csv)")
        if ruta:
            try:
                self.cargar(cargar_csv_manual(ruta))
                self.total.clear()
            except Exception as exc:
                self.aviso.setText(str(exc))

    def cargar(self, m):
        self.origen = deepcopy(m)
        self.nombre = m.archivo_origen or "manual.csv"
        self.aviso.setText(f"Copia editable · {self.nombre}")
        self.onda.setValue(m.lambda_nm)
        self.pulso.setValue(m.pulso_ns)
        self.alcance.setValue(m.alcance_km)
        self.total.setText(str(m.perdida_tramo_dB))
        self.tabla.clearContents()
        self.tabla.setRowCount(len(m.eventos))
        for i, ev in enumerate(m.eventos):
            sec = m.secciones[i-1] if 0 < i <= len(m.secciones) else None
            valores = (i+1, ev.tipo, ev.pos_km, ev.perdida_dB, ev.reflectancia_dB,
                       sec.longitud_km if sec else None, sec.perdida_dB if sec else None)
            for j, v in enumerate(valores):
                if v is not None:
                    self.tabla.setItem(i, j, QTableWidgetItem(str(v)))

    def construir(self):
        filas = []
        for i in range(self.tabla.rowCount()):
            valores = [(self.tabla.item(i, j).text().strip() if self.tabla.item(i, j) else "")
                       for j in range(7)]
            if not any(valores):
                continue
            for j in (0, 2, 3, 4, 5, 6):
                valores[j] = valores[j].replace(",", ".")
                if valores[j] and not isfinite(float(valores[j])):
                    raise ValueError(f"Fila {i+1} · Número inválido")
            if not valores[2] or (filas and not valores[6]):
                raise ValueError(f"Fila {i+1} · Complete posición y pérdida de sección.")
            if filas and not valores[5]:
                valores[5] = str(float(valores[2]) - float(filas[-1]["pos_km"]))
            if filas and (float(valores[5]) <= 0 or float(valores[2]) <= float(filas[-1]["pos_km"])):
                raise ValueError(f"Fila {i+1} · Revise el orden de las distancias.")
            filas.append(dict(zip(self.claves, valores)))
        if len(filas) < 2:
            raise ValueError("Ingrese al menos dos eventos.")
        filas[0]["tipo"] = filas[0]["tipo"] or "inicio"
        filas[-1]["tipo"] = filas[-1]["tipo"] or "fin"
        total = self.total.text().strip().replace(",", ".")
        if total and not isfinite(float(total)):
            raise ValueError("Total inválido")
        m = construir_desde_filas_manuales(
            filas, self.onda.value(), self.pulso.value(), self.alcance.value(),
            self.origen.ior if self.origen else self.ventana.sesion.cfg["ior_por_defecto"],
            float(total) if total else None, archivo_origen=Path(self.nombre).stem + "_R8.csv")
        if self.origen:
            for k in IDENTIDAD:
                setattr(m, k, getattr(self.origen, k))
        for e, fila in zip(m.eventos, filas):
            tipo = fila["tipo"].lower()
            if tipo in ("empalme", "ganancia", "conector"):
                e.tipo = tipo
        return m

    def procesar(self, exportar=False):
        try:
            m = self.construir()
            if exportar:
                ruta, _ = QFileDialog.getSaveFileName(self, "Exportar CSV", m.archivo_origen, "CSV (*.csv)")
                if ruta:
                    exportar_csv_manual(m, ruta)
                    self.ventana.registrar(f"CSV guardado · {ruta}")
            else:
                self.ventana.agregar_manual(m)
        except Exception as exc:
            self.aviso.setText(f"Revise la tabla · {exc}")


def validar_json(valor, modelo, clave="config"):
    if isinstance(modelo, dict):
        if not isinstance(valor, dict):
            raise ValueError(clave)
        for k, v in modelo.items():
            validar_json(valor[k], v, f"{clave}.{k}")
    elif isinstance(modelo, list):
        if not isinstance(valor, list) or not valor:
            raise ValueError(clave)
        for v in valor:
            validar_json(v, modelo[0], clave)
    elif modelo is None and valor is None:
        return
    elif modelo is None or type(modelo) in (int, float):
        if type(valor) not in (int, float) or not isfinite(valor):
            raise ValueError(f"Número inválido en {clave}")
    elif type(valor) != type(modelo):
        raise ValueError(f"Tipo inválido en {clave}")


def editar_config(ventana):
    sesion = ventana.sesion
    dialogo = QDialog(ventana)
    dialogo.setWindowTitle("Umbrales normativos · umbrales_norma.json")
    dialogo.resize(720, 620)
    layout = QVBoxLayout(dialogo)
    editor = QPlainTextEdit(json.dumps(sesion.cfg, indent=2, ensure_ascii=False))
    layout.addWidget(editor)

    def guardar():
        try:
            cfg = json.loads(editor.toPlainText())
            validar_json(cfg, sesion.cfg)
            for t in sesion.trazas:
                sesion.evaluar(t, cfg)
            archivo = QSaveFile(str(CONFIG))
            datos = (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode()
            if not archivo.open(QIODevice.WriteOnly) or archivo.write(datos) != len(datos) or not archivo.commit():
                raise OSError(archivo.errorString())
            sesion.recalcular(cfg)
            dialogo.accept()
        except Exception as exc:
            QMessageBox.warning(dialogo, "No se pudo guardar", str(exc))

    layout.addWidget(panel(None, boton("Cancelar", dialogo.reject),
                           boton("Guardar y recalcular", guardar), horizontal=True))
    return dialogo.exec()
