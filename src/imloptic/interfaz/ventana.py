"""Ventana principal y coordinación de la sesión de escritorio."""
from datetime import datetime
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QFileDialog, QLabel, QMainWindow, QMessageBox, QTreeWidget,
    QTreeWidgetItem, QToolBar,
)

from .componentes import color_estado, tema
from .edicion import Inspector, editar_config
from .sesion import Carga, EXTENSIONES, Sesion, Traza
from .vistas import Vistas

FILTRO = "Mediciones OTDR (*.pdf *.csv *.sor)"


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IMLOptic · OTDR Compliance Workbench")
        opciones = QMainWindow.DockOption
        self.setDockOptions(opciones.AllowNestedDocks | opciones.AllowTabbedDocks | opciones.AnimatedDocks)
        self.sesion = Sesion()
        self.carga = None
        self.actualizando = False
        self.oscuro = True
        self.ventanas = self.bidir = None
        self.vistas = Vistas(self)
        self.setCentralWidget(self.vistas)
        self.arbol = QTreeWidget()
        self.arbol.setHeaderLabels(["Archivo / λ", "Cierre", "Dictamen"])
        self.arbol.setIndentation(13)
        self.arbol.setColumnWidth(0, 121)
        self.arbol.setColumnWidth(1, 52)
        self.arbol.currentItemChanged.connect(self.elegir)
        self.inspector = Inspector(self.cambio, self.umbrales)
        self.paneles = []
        self.acoplar("Explorador de trazas", self.arbol, Qt.LeftDockWidgetArea)
        self.acoplar("Inspector de propiedades", self.inspector, Qt.RightDockWidgetArea)
        self.acoplar("Consola de auditoría", self.vistas.consola, Qt.BottomDockWidgetArea)
        self.barra = QToolBar("Herramientas")
        self.barra.setObjectName("herramientas")
        self.addToolBar(self.barra)
        marca = QLabel("  IMLOptic   /   OTDR   ")
        marca.setObjectName("titulo")
        self.barra.addWidget(marca)
        self.barra.addSeparator()
        self.acciones = []
        self.exportadores = []
        archivo = self.menuBar().addMenu("&Archivo")
        analisis = self.menuBar().addMenu("&Análisis")
        reportes = self.menuBar().addMenu("&Reportes")
        ver = self.menuBar().addMenu("&Ver")
        self.accion(archivo, "Abrir archivo", self.abrir, "Ctrl+O")
        self.accion(archivo, "Par A↔B", self.par, "Ctrl+B")
        self.accion(archivo, "Carpeta", self.carpeta, "Ctrl+Shift+O")
        self.barra.addSeparator()
        self.accion(analisis, "Recalcular", self.recalcular, "F5")
        self.accion(analisis, "Umbrales JSON", self.umbrales)
        self.barra.addSeparator()
        for tipo in ("PDF", "Excel", "HTML"):
            a = self.accion(reportes, "Exportar " + tipo, lambda k=tipo: self.exportar(k))
            self.exportadores.append(a)
            a.setEnabled(False)
        self.barra.addSeparator()
        self.accion(ver, "Restaurar layout", self.restaurar)
        self.tema_accion = self.accion(ver, "Tema claro", self.alternar)
        for dock in self.paneles:
            ver.addAction(dock.toggleViewAction())
        self.statusBar().addPermanentWidget(QLabel("  IMLOptic    /    Norma Ed. 6    /    Offline    "))
        self.resize(1480, 910)
        self.distribuir()
        self.inicial = self.saveState()
        self.registrar("Listo · Abra PDF, CSV, SOR o seleccione Captura Manual.")

    def acoplar(self, nombre, widget, posicion):
        dock = QDockWidget(nombre, self)
        dock.setObjectName(nombre)
        dock.setWidget(widget)
        self.addDockWidget(posicion, dock)
        self.paneles.append(dock)

    def distribuir(self):
        self.resizeDocks(self.paneles[:2], [266, 276], Qt.Horizontal)
        self.resizeDocks(self.paneles[2:], [196], Qt.Vertical)

    def restaurar(self):
        self.restoreState(self.inicial)
        self.distribuir()

    def accion(self, menu, texto, funcion, atajo=None):
        a = self.barra.addAction(texto)
        a.triggered.connect(lambda: funcion())
        if atajo:
            a.setShortcut(atajo)
        menu.addAction(a)
        self.acciones.append(a)
        return a

    def registrar(self, texto):
        self.vistas.log.appendPlainText(f"{datetime.now():%H:%M:%S}  {texto}")
        self.statusBar().showMessage(texto[:120], 9000)

    def alternar(self):
        self.oscuro = not self.oscuro
        tema(self.oscuro)
        self.tema_accion.setText("Tema claro" if self.oscuro else "Tema oscuro")
        self.refrescar()

    def abrir(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Abrir mediciones", "", FILTRO)
        if rutas:
            self.cargar(rutas)

    def par(self):
        rutas = []
        for sentido in ("A → B", "B → A"):
            ruta, _ = QFileDialog.getOpenFileName(self, f"Seleccionar traza {sentido}", "", FILTRO)
            if not ruta:
                return
            if ruta in rutas:
                QMessageBox.warning(self, "Par inválido", "Seleccione dos archivos distintos.")
                return
            rutas.append(ruta)
        self.cargar(rutas, "par")

    def carpeta(self):
        ruta = QFileDialog.getExistingDirectory(self, "Abrir lote de cable")
        if ruta:
            rutas = sorted(str(p) for p in Path(ruta).iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES)
            if rutas:
                self.cargar(rutas, "lote")
            else:
                self.registrar("La carpeta no contiene archivos PDF, CSV o SOR.")

    def cargar(self, rutas, modo="archivo"):
        if self.carga:
            return
        self.carga = Carga([str(Path(r).resolve()) for r in rutas], modo, self.sesion)
        self.carga.progreso.connect(self.registrar)
        self.carga.finished.connect(self.incorporar)
        for a in self.acciones:
            a.setEnabled(False)
        self.vistas.manual.setEnabled(False)
        self.inspector.setDisabled(True)
        self.carga.start()

    def incorporar(self):
        carga = self.carga
        self.carga = None
        for a in self.acciones:
            a.setEnabled(True)
        self.vistas.manual.setEnabled(True)
        s = self.sesion
        s.lote = carga.lote
        s.trazas.extend(carga.nuevas)
        validas = []
        for t in carga.nuevas:
            try:
                t.resultado = s.evaluar(t, s.cfg)
                validas.append(t)
                self.registrar(f"{t.titulo} · {t.base.formato} · {t.resultado.medicion.validacion_cierre.detalle}")
            except Exception as exc:
                s.trazas.remove(t)
                carga.errores.append(f"{t.titulo} · {exc}")
        if validas:
            s.activa = validas[0]
            self.vistas.setCurrentIndex({"par": 4, "lote": 5}.get(carga.modo, 0))
            self.registrar(f"{len(validas)} mediciones cargadas · {len(s.trazas)} en el proyecto")
        self.refrescar()
        if carga.errores:
            for error in carga.errores:
                self.registrar(error)
            self.vistas.manual.aviso.setText(f"Respaldo R8 · {carga.errores[0]} · Consulte el log.")
            self.vistas.setCurrentWidget(self.vistas.manual)
            self.vistas.consola.setCurrentWidget(self.vistas.log)
        carga.deleteLater()

    def agregar_manual(self, m):
        s = self.sesion
        t = Traza(m, m.archivo_origen, len(s.trazas))
        t.resultado = s.evaluar(t, s.cfg)
        s.trazas.append(t)
        s.activa = t
        self.vistas.setCurrentIndex(0)
        self.refrescar()
        self.registrar(f"Captura R8 · {m.archivo_origen} · {t.resultado.medicion.validacion_cierre.detalle}")

    def elegir(self, item, anterior):
        if item and not self.actualizando:
            if item.childCount():
                item = item.child(0)
            t = item.data(0, Qt.UserRole)
            if t and t is not self.sesion.activa:
                self.seleccionar(t)

    def seleccionar(self, t):
        self.sesion.activa = t
        self.refrescar()

    def armar_arbol(self):
        self.arbol.clear()
        grupos = {}
        for t in self.sesion.trazas:
            m = t.resultado.medicion
            if t.grupo not in grupos:
                padre = QTreeWidgetItem(self.arbol, [f"{m.formato.upper()}  ·  {Path(t.archivo).name}"])
                padre.setFirstColumnSpanned(True)
                padre.setToolTip(0, t.archivo)
                padre.setExpanded(True)
                grupos[t.grupo] = padre
            cierre = "OK" if m.validacion_cierre.valido else "FAIL"
            bueno = t.resultado.veredicto_base == "EN BUENAS CONDICIONES"
            etiqueta = ("A→B " if m.sentido == "OE" else "B→A ") if t.par is not None else ""
            item = QTreeWidgetItem(grupos[t.grupo], [f"{etiqueta}{m.lambda_nm} nm", cierre,
                                                    "Conforme" if bueno else "No conforme"])
            item.setData(0, Qt.UserRole, t)
            item.setToolTip(1, m.validacion_cierre.detalle)
            item.setToolTip(2, t.resultado.veredicto)
            item.setForeground(1, QColor(color_estado(cierre)))
            item.setForeground(2, QColor(color_estado(t.resultado.veredicto_base)))
            item.setTextAlignment(1, Qt.AlignCenter)
            if t is self.sesion.activa:
                self.arbol.setCurrentItem(item)

    def refrescar(self):
        t = self.sesion.activa
        for a in self.exportadores:
            a.setEnabled(t is not None and not self.carga)
        if not t:
            return
        self.actualizando = True
        try:
            self.armar_arbol()
            self.inspector.mostrar(t, self.sesion.cfg)
            self.inspector.setEnabled(not self.carga)
            self.ventanas = self.bidir = None
            try:
                self.ventanas, self.bidir = self.sesion.comparar()
            except Exception as exc:
                self.registrar(f"Comparación no disponible · {exc}")
            self.vistas.mostrar(t, self.ventanas, self.bidir)
        finally:
            self.actualizando = False

    def cambio(self, *_):
        if not self.actualizando and self.sesion.activa and not self.carga:
            self.inspector.aplicar(self.sesion.activa)
            self.recalcular()

    def reclasificar(self, fila, tipo):
        t = self.sesion.activa
        t.base.eventos[fila].tipo = tipo
        self.registrar(f"{t.titulo} · Evento {fila+1} reclasificado como {tipo}")
        self.recalcular()

    def recalcular(self):
        if self.sesion.activa:
            try:
                self.sesion.recalcular()
                self.refrescar()
                self.registrar("Recálculo · " + self.sesion.activa.resultado.medicion.validacion_cierre.detalle)
            except Exception as exc:
                self.registrar(f"Error de evaluación · {exc}")
                for a in self.exportadores:
                    a.setEnabled(False)

    def umbrales(self):
        if not self.carga and editar_config(self):
            self.registrar("Umbrales guardados · Mediciones recalculadas")
            self.refrescar()
            if self.sesion.lote:
                self.cargar([], "actualizar")

    def exportar(self, tipo):
        res = self.sesion.activa.resultado
        extension = "xlsx" if tipo == "Excel" else tipo.lower()
        ruta, _ = QFileDialog.getSaveFileName(self, f"Exportar {tipo}",
                                               f"{res.nombre_reporte_sugerido}.{extension}",
                                               f"{tipo} (*.{extension})")
        if ruta:
            try:
                from imloptic import reporte
                funcion = getattr(reporte, "exportar_reporte_" + tipo.lower())
                if not ruta.lower().endswith("." + extension):
                    ruta += "." + extension
                funcion(res, ruta, res_ventanas=self.ventanas, res_bidir=self.bidir)
                self.registrar(f"Exportación {tipo} · {ruta}")
            except Exception as exc:
                self.registrar(f"Error al exportar · {exc}")
                QMessageBox.warning(self, "Exportación no disponible", str(exc))

    def closeEvent(self, evento):
        if self.carga:
            self.registrar("Finalizando la lectura antes de salir…")
            self.carga.finished.connect(self.close)
            evento.ignore()
        else:
            super().closeEvent(evento)


def iniciar():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    tema(True)
    ventana = Ventana()
    ventana.showMaximized()
    return app.exec()
