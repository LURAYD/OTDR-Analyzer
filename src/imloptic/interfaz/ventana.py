"""Ventana principal y coordinación de la sesión de escritorio."""
from datetime import datetime
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDockWidget, QFileDialog, QFontDialog,
    QHeaderView, QLabel, QMainWindow, QMenu, QMessageBox, QToolBar,
    QTreeWidget, QTreeWidgetItem,
)

from imloptic.recomendaciones import generar_recomendaciones

from .calculos import DialogoCalculos
from .componentes import (
    FUENTES_DISPONIBLES, FUENTE_ACTUAL, TAMANO_ACTUAL,
    boton, color_estado, panel, tema, titulo,
)
from .edicion import Inspector, editar_config
from .sesion import Carga, EXTENSIONES, Sesion, Traza
from .vistas import Vistas

FILTRO = "Mediciones OTDR (*.pdf *.csv *.sor)"


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IMLOptic · OTDR Compliance Workbench")
        opciones = QMainWindow.DockOption
        self.setDockOptions(
            opciones.AllowNestedDocks | opciones.AllowTabbedDocks | opciones.AnimatedDocks
        )
        self.sesion = Sesion()
        self.carga = None
        self.actualizando = False
        self.oscuro = True
        self.fuente_familia = FUENTE_ACTUAL
        self.fuente_tamano = TAMANO_ACTUAL
        self.recomendaciones_activas = False
        self._inspector_auto = False
        self.ventanas = self.bidir = None
        self.resumen_rec = None

        self.vistas = Vistas(self)
        self.setCentralWidget(self.vistas)

        # Explorador de trazas con selección múltiple, elipsis a la derecha (inicio siempre a la izquierda) y eliminación directa
        self.arbol = QTreeWidget()
        self.arbol.setObjectName("explorador")
        self.arbol.setAlternatingRowColors(True)
        self.arbol.setHeaderLabels(["Archivo / λ", "Cierre", "Dictamen"])
        self.arbol.setIndentation(13)
        self.arbol.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.arbol.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cab = self.arbol.header()
        cab.setStretchLastSection(False)
        cab.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cab.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        cab.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.arbol.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.arbol.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arbol.customContextMenuRequested.connect(self._menu_contextual_arbol)
        self.arbol.currentItemChanged.connect(self.elegir)
        self.arbol.itemSelectionChanged.connect(self._actualizar_botones_eliminacion)

        atajo_supr = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.arbol)
        atajo_supr.setContext(Qt.ShortcutContext.WidgetShortcut)
        atajo_supr.activated.connect(self.eliminar_seleccionadas)

        self.info_arbol = titulo("0 archivos · 0 trazas")
        self.btn_elim_arbol = boton("Eliminar selec.", self.eliminar_seleccionadas)
        self.btn_elim_arbol.setToolTip("Elimina las trazas o archivos seleccionados (Supr)")
        self.btn_elim_arbol.setEnabled(False)
        self.btn_vaciar_arbol = boton("Vaciar", self.vaciar_trazas)
        self.btn_vaciar_arbol.setToolTip("Elimina todas las trazas cargadas")
        self.btn_vaciar_arbol.setEnabled(False)
        explorador_widget = panel(
            self.info_arbol,
            self.arbol,
            panel(self.btn_elim_arbol, self.btn_vaciar_arbol, horizontal=True),
        )
        explorador_widget.setObjectName("panel_explorador")

        self.inspector = Inspector(self.cambio, self.umbrales)

        # Paneles acoplables (docks): ambos paneles derechos ocultos por defecto hasta elegirlos en Paneles
        self.paneles = []
        self.dock_explorador = self.acoplar("Explorador de trazas", explorador_widget, Qt.LeftDockWidgetArea)
        self.dock_recomendaciones = self.acoplar(
            "Recomendaciones de mejora", self.vistas.panel_rec, Qt.RightDockWidgetArea
        )
        self.dock_inspector = self.acoplar("Inspector de propiedades", self.inspector, Qt.RightDockWidgetArea)
        self.tabifyDockWidget(self.dock_recomendaciones, self.dock_inspector)
        self.dock_recomendaciones.hide()
        self.dock_inspector.hide()
        self.vistas.panel_rec.sincronizar_interruptor(False)
        self.dock_recomendaciones.toggleViewAction().triggered.connect(self.establecer_recomendaciones)
        self.dock_inspector.toggleViewAction().triggered.connect(
            lambda _checked=False: setattr(self, "_inspector_auto", False)
        )
        self.dock_consola = self.acoplar("Consola de auditoría", self.vistas.consola, Qt.BottomDockWidgetArea)

        # Encabezado de marca (todas las opciones de archivo y herramientas viven dentro de sus menús)
        self.barra = QToolBar("Encabezado")
        self.barra.setObjectName("herramientas")
        self.barra.setMovable(False)
        self.addToolBar(self.barra)
        self.lbl_marca = QLabel("IMLOptic")
        self.lbl_marca.setObjectName("marca")
        self.barra.addWidget(self.lbl_marca)
        lbl_sub = QLabel("/  OTDR")
        lbl_sub.setObjectName("submarca")
        self.barra.addWidget(lbl_sub)

        self.acciones_carga = []
        self.exportadores = []
        self.acciones_eliminacion = []
        self.acciones_pestanas = {}

        # Barra de menú superior
        self.menu_archivo = self.menuBar().addMenu("&Archivo")
        self.menu_herramientas = self.menuBar().addMenu("&Herramientas")
        self.menu_reportes = self.menuBar().addMenu("&Reportes")
        self.menu_paneles = self.menuBar().addMenu("&Paneles")
        self.menu_ver = self.menuBar().addMenu("&Ver")

        # --- Menú Archivo (todas las opciones de elegir/eliminar archivos viven únicamente aquí) ---
        self.accion(self.menu_archivo, "Abrir archivo…", self.abrir, "Ctrl+O", en_barra=False)
        self.accion(self.menu_archivo, "Par bidireccional A↔B…", self.par, "Ctrl+B", en_barra=False)
        self.accion(self.menu_archivo, "Abrir carpeta / lote…", self.carpeta, "Ctrl+Shift+O", en_barra=False)
        self.menu_archivo.addSeparator()
        self.act_elim_sel = self.accion(
            self.menu_archivo,
            "Eliminar traza(s) seleccionada(s)",
            self.eliminar_seleccionadas,
            en_barra=False,
        )
        self.act_vaciar = self.accion(
            self.menu_archivo,
            "Vaciar todas las trazas",
            self.vaciar_trazas,
            en_barra=False,
        )
        self.acciones_eliminacion.extend([self.act_elim_sel, self.act_vaciar])
        self.act_elim_sel.setEnabled(False)
        self.act_vaciar.setEnabled(False)

        # --- Menú Herramientas (Tools) ---
        self.accion(self.menu_herramientas, "Recalcular evaluación", self.recalcular, "F5", en_barra=False)
        self.act_calculos = self.accion(
            self.menu_herramientas,
            "Ver cálculos y fórmulas…",
            self.mostrar_calculos,
            "Ctrl+K",
            en_barra=False,
        )
        self.exportadores.append(self.act_calculos)
        self.act_calculos.setEnabled(False)
        self.accion(self.menu_herramientas, "Umbrales normativos (JSON)…", self.umbrales, en_barra=False)
        self.menu_herramientas.addSeparator()

        self.act_recomendaciones = QAction("Recomendaciones de mejora", self)
        self.act_recomendaciones.setCheckable(True)
        self.act_recomendaciones.setChecked(False)
        self.act_recomendaciones.setShortcut("Ctrl+Shift+R")
        self.act_recomendaciones.toggled.connect(self.establecer_recomendaciones)
        self.menu_herramientas.addAction(self.act_recomendaciones)

        self.act_bidireccional = QAction("Análisis bidireccional (A↔B)", self)
        self.act_bidireccional.setCheckable(True)
        self.act_bidireccional.setChecked(False)
        self.act_bidireccional.toggled.connect(self.establecer_bidireccional)
        self.menu_herramientas.addAction(self.act_bidireccional)

        self.accion(
            self.menu_herramientas,
            "Inspector de propiedades",
            self.enfocar_inspector,
            en_barra=False,
        )
        self.accion(
            self.menu_herramientas,
            "Captura Manual / Respaldo (R8)",
            lambda: self.vistas.enfocar_pestana("manual"),
            en_barra=False,
        )
        self.menu_herramientas.addSeparator()
        self.act_herr_svg = self.accion(
            self.menu_herramientas,
            "Exportar Mapa Unifilar (SVG vectorial)…",
            self.exportar_mapa_svg,
            en_barra=False,
        )
        self.exportadores.append(self.act_herr_svg)
        self.act_herr_svg.setEnabled(False)
        self.menu_herramientas.addAction(self.act_elim_sel)
        self.menu_herramientas.addAction(self.act_vaciar)

        # --- Menú Reportes (exclusivo de la barra superior) ---
        for tipo in ("PDF", "Excel", "HTML"):
            a = self.accion(
                self.menu_reportes,
                "Exportar " + tipo + "…",
                lambda k=tipo: self.exportar(k),
                en_barra=False,
            )
            self.exportadores.append(a)
            a.setEnabled(False)
        self.menu_reportes.addSeparator()
        for etiqueta, fn in (
            ("Exportar Mapa Unifilar (SVG vectorial)…", self.exportar_mapa_svg),
            ("Exportar Mapa Unifilar (PNG alta resolución)…", self.exportar_mapa_png),
        ):
            a = self.accion(self.menu_reportes, etiqueta, fn, en_barra=False)
            self.exportadores.append(a)
            a.setEnabled(False)

        # --- Menú Paneles (ocultar y reabrir paneles/ventanas acoplables; pestañas centrales siempre fijas) ---
        for dock in self.paneles:
            self.menu_paneles.addAction(dock.toggleViewAction())
        self.menu_paneles.addSeparator()
        self.accion(
            self.menu_paneles,
            "Mostrar todos los paneles",
            self.mostrar_todos_paneles,
            en_barra=False,
        )
        self.accion(
            self.menu_paneles,
            "Restaurar diseño inicial",
            self.restaurar,
            en_barra=False,
        )

        # --- Menú Ver (Tema oscuro y selector de fuente exclusivamente en barra superior) ---
        self.tema_accion = QAction("Tema oscuro", self)
        self.tema_accion.setCheckable(True)
        self.tema_accion.setChecked(self.oscuro)
        self.tema_accion.toggled.connect(self.establecer_tema_oscuro)
        self.menu_ver.addAction(self.tema_accion)

        self.menu_fuente = self.menu_ver.addMenu("Tipo de letra")
        self._grupo_fuentes = QActionGroup(self)
        self._grupo_fuentes.setExclusive(True)
        self.acciones_fuente = {}
        for fam in FUENTES_DISPONIBLES:
            af = QAction(fam, self)
            af.setCheckable(True)
            af.setChecked(fam == self.fuente_familia)
            af.triggered.connect(lambda _checked=False, f=fam: self.establecer_fuente(f))
            self._grupo_fuentes.addAction(af)
            self.menu_fuente.addAction(af)
            self.acciones_fuente[fam] = af
        self.menu_fuente.addSeparator()
        self._menu_tamano = self.menu_fuente.addMenu("Tamaño de letra")
        self._grupo_tamanos = QActionGroup(self)
        self._grupo_tamanos.setExclusive(True)
        self.acciones_tamano = {}
        for pt in (8, 9, 10, 11, 12):
            at = QAction(f"{pt} pt", self)
            at.setCheckable(True)
            at.setChecked(pt == self.fuente_tamano)
            at.triggered.connect(lambda _checked=False, t=pt: self.establecer_fuente(tamano=t))
            self._grupo_tamanos.addAction(at)
            self._menu_tamano.addAction(at)
            self.acciones_tamano[pt] = at
        self.menu_fuente.addSeparator()
        self.accion(
            self.menu_fuente,
            "Elegir fuente personalizada…",
            self.elegir_fuente_dialogo,
            en_barra=False,
        )

        self.menu_ver.addAction(self.barra.toggleViewAction())
        self.menu_ver.addSeparator()
        self.accion(self.menu_ver, "Restaurar layout", self.restaurar, en_barra=False)

        estado_lbl = QLabel("  <b>IMLOptic</b>   /   Norma Ed. 6   /   Offline  ")
        self.statusBar().addPermanentWidget(estado_lbl)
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
        return dock

    def distribuir(self):
        self.resizeDocks([self.dock_explorador, self.dock_recomendaciones], [272, 370], Qt.Horizontal)
        self.resizeDocks([self.dock_consola], [190], Qt.Vertical)

    def mostrar_todos_paneles(self):
        self._inspector_auto = False
        self.establecer_recomendaciones(True)
        for dock in self.paneles:
            dock.show()
        self.vistas.mostrar_todas_pestanas()
        self.registrar("Todos los paneles están visibles.")

    def restaurar(self):
        self.restoreState(self.inicial)
        self.vistas.mostrar_todas_pestanas()
        self.establecer_bidireccional(False)
        self._inspector_auto = False
        self.dock_inspector.hide()
        self.dock_explorador.show()
        self.dock_consola.show()
        if self.recomendaciones_activas:
            self.dock_recomendaciones.show()
            self.dock_recomendaciones.raise_()
        else:
            self.dock_recomendaciones.hide()
        self.distribuir()
        self.registrar("Diseño inicial restaurado.")

    def accion(self, menu, texto, funcion, atajo=None, en_barra=False):
        a = QAction(texto, self)
        a.triggered.connect(lambda _checked=False: funcion())
        if atajo:
            a.setShortcut(atajo)
        menu.addAction(a)
        if en_barra:
            self.barra.addAction(a)
        self.acciones_carga.append(a)
        return a

    def _alternar_pestana(self, clave, visible):
        self.vistas.establecer_pestana(clave, visible, enfocar=visible)

    def _sincronizar_accion_pestana(self, clave, visible):
        act = self.acciones_pestanas.get(clave)
        if act is not None and act.isChecked() != visible:
            bloqueado = act.blockSignals(True)
            act.setChecked(visible)
            act.blockSignals(bloqueado)

    def registrar(self, texto):
        self.vistas.log.appendPlainText(f"{datetime.now():%H:%M:%S}  {texto}")
        self.statusBar().showMessage(texto[:120], 9000)

    def establecer_tema_oscuro(self, oscuro):
        if self.oscuro == oscuro:
            return
        self.oscuro = oscuro
        bloqueado = self.tema_accion.blockSignals(True)
        self.tema_accion.setChecked(oscuro)
        self.tema_accion.blockSignals(bloqueado)
        tema(self.oscuro, fuente=self.fuente_familia, tamano=self.fuente_tamano)
        self.refrescar()

    def establecer_fuente(self, familia=None, tamano=None):
        if familia:
            self.fuente_familia = familia
        if tamano:
            self.fuente_tamano = max(7, min(20, int(tamano)))
        for fam, act in self.acciones_fuente.items():
            act.setChecked(fam == self.fuente_familia)
        for pt, act in self.acciones_tamano.items():
            act.setChecked(pt == self.fuente_tamano)
        tema(self.oscuro, fuente=self.fuente_familia, tamano=self.fuente_tamano)
        self.refrescar()
        self.registrar(f"Tipografía actualizada · {self.fuente_familia} ({self.fuente_tamano} pt)")

    def elegir_fuente_dialogo(self):
        actual = QFont(self.fuente_familia, self.fuente_tamano)
        ok, elegida = QFontDialog.getFont(actual, self, "Seleccionar tipo de letra")
        if ok:
            self.establecer_fuente(elegida.family(), elegida.pointSize() or self.fuente_tamano)

    def alternar(self):
        self.establecer_tema_oscuro(not self.oscuro)

    def establecer_recomendaciones(self, activas):
        activas = bool(activas)
        cambio = self.recomendaciones_activas != activas
        self.recomendaciones_activas = activas
        bloqueado = self.act_recomendaciones.blockSignals(True)
        self.act_recomendaciones.setChecked(activas)
        self.act_recomendaciones.blockSignals(bloqueado)
        self.vistas.panel_rec.sincronizar_interruptor(activas)

        if activas:
            self.dock_recomendaciones.show()
            if cambio:
                self.dock_recomendaciones.raise_()
                self.registrar("Asistente de recomendaciones encendido.")
        else:
            self.dock_recomendaciones.hide()
            if cambio:
                self.registrar("Asistente de recomendaciones apagado.")
        self.refrescar()

    def enfocar_recomendaciones(self):
        if not self.recomendaciones_activas:
            self.establecer_recomendaciones(True)
        else:
            self.dock_recomendaciones.show()
            self.dock_recomendaciones.raise_()

    def enfocar_inspector(self):
        self._inspector_auto = False
        self.dock_inspector.show()
        self.dock_inspector.raise_()

    def establecer_bidireccional(self, visible):
        visible = bool(visible)
        bloqueado = self.act_bidireccional.blockSignals(True)
        self.act_bidireccional.setChecked(visible)
        self.act_bidireccional.blockSignals(bloqueado)
        self.vistas.establecer_pestana("bidir", visible, enfocar=visible)

    def mostrar_calculos(self):
        t = self.sesion.activa
        if not t or not t.resultado:
            self.registrar("Abra una medición para ver los cálculos.")
            return None
        dlg = DialogoCalculos(
            self,
            t.resultado,
            self.sesion.cfg,
            res_ventanas=self.ventanas,
            res_bidir=self.bidir,
            tipo_conector=t.opciones.get("tipo_conector", "SC/APC"),
        )
        return dlg.exec()

    def _filtrar_duplicados(self, rutas):
        """Evita cargar dos veces un archivo con el mismo nombre."""
        existentes = {Path(t.archivo).name.lower() for t in self.sesion.trazas}
        nuevas = []
        duplicados = []
        vistos = set()
        for r in rutas:
            clave = Path(r).name.lower()
            if clave in existentes or clave in vistos:
                duplicados.append(Path(r).name)
            else:
                vistos.add(clave)
                nuevas.append(r)
        return nuevas, duplicados

    def abrir(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Abrir mediciones", "", FILTRO)
        if rutas:
            nuevas, duplicados = self._filtrar_duplicados(rutas)
            if duplicados:
                self.registrar(f"Omitido(s) por nombre duplicado: {', '.join(duplicados)}")
                if not nuevas:
                    QMessageBox.information(
                        self,
                        "Archivo ya cargado",
                        "No se volvió a subir porque ya existe en el explorador:\n• "
                        + "\n• ".join(duplicados),
                    )
                    return
            self.cargar(nuevas)

    def par(self):
        rutas = []
        for sentido in ("A → B", "B → A"):
            ruta, _ = QFileDialog.getOpenFileName(self, f"Seleccionar traza {sentido}", "", FILTRO)
            if not ruta:
                return
            if Path(ruta).name.lower() in {Path(r).name.lower() for r in rutas}:
                QMessageBox.warning(self, "Par inválido", "Seleccione dos archivos con distinto nombre.")
                return
            nuevas, dup = self._filtrar_duplicados([ruta])
            if dup:
                QMessageBox.information(
                    self,
                    "Archivo ya cargado",
                    f"«{dup[0]}» ya está cargado en la sesión. Elimínelo primero si desea reabrirlo como par A↔B.",
                )
                return
            rutas.append(nuevas[0])
        self.cargar(rutas, "par")

    def carpeta(self):
        ruta = QFileDialog.getExistingDirectory(self, "Abrir lote de cable")
        if ruta:
            rutas = sorted(
                str(p) for p in Path(ruta).iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES
            )
            if rutas:
                nuevas, duplicados = self._filtrar_duplicados(rutas)
                if duplicados:
                    self.registrar(
                        f"{len(duplicados)} archivo(s) omitido(s) por nombre duplicado."
                    )
                if not nuevas:
                    QMessageBox.information(
                        self,
                        "Sin archivos nuevos",
                        "Todos los archivos de esa carpeta ya están cargados en la sesión.",
                    )
                    return
                self.cargar(nuevas, "lote")
            else:
                self.registrar("La carpeta no contiene archivos PDF, CSV o SOR.")

    def cargar(self, rutas, modo="archivo"):
        if self.carga:
            return
        self.carga = Carga([str(Path(r).resolve()) for r in rutas], modo, self.sesion)
        self.carga.progreso.connect(self.registrar)
        self.carga.finished.connect(self.incorporar)
        for a in self.acciones_carga:
            a.setEnabled(False)
        self.vistas.manual.setEnabled(False)
        self.inspector.setDisabled(True)
        self.carga.start()

    def incorporar(self):
        carga = self.carga
        self.carga = None
        for a in self.acciones_carga:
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
                self.registrar(
                    f"{t.titulo} · {t.base.formato} · {t.resultado.medicion.validacion_cierre.detalle}"
                )
            except Exception as exc:
                s.trazas.remove(t)
                carga.errores.append(f"{t.titulo} · {exc}")
        if validas:
            s.activa = validas[0]
            if carga.modo == "par":
                self.establecer_bidireccional(True)
            else:
                destino = {"lote": "lote"}.get(carga.modo, "salto")
                self.vistas.enfocar_pestana(destino)
            self.registrar(f"{len(validas)} mediciones cargadas · {len(s.trazas)} en el proyecto")
        self.refrescar()
        if carga.errores:
            for error in carga.errores:
                self.registrar(error)
            self.vistas.manual.aviso.setText(f"Respaldo R8 · {carga.errores[0]} · Consulte el log.")
            self.vistas.enfocar_pestana("manual")
            self.dock_consola.show()
            self.dock_consola.raise_()
            self.vistas.consola.setCurrentWidget(self.vistas.log)
        carga.deleteLater()

    def agregar_manual(self, m):
        s = self.sesion
        t = Traza(m, m.archivo_origen, s.reservar_grupos(1))
        t.resultado = s.evaluar(t, s.cfg)
        s.trazas.append(t)
        s.activa = t
        self.vistas.enfocar_pestana("salto")
        self.refrescar()
        self.registrar(
            f"Captura R8 · {m.archivo_origen} · {t.resultado.medicion.validacion_cierre.detalle}"
        )

    def trazas_seleccionadas_arbol(self):
        seleccionadas = []
        vistos = set()
        for item in self.arbol.selectedItems():
            if item.childCount():
                for i in range(item.childCount()):
                    t = item.child(i).data(0, Qt.UserRole)
                    if t is not None and t not in vistos:
                        vistos.add(t)
                        seleccionadas.append(t)
            else:
                t = item.data(0, Qt.UserRole)
                if t is not None and t not in vistos:
                    vistos.add(t)
                    seleccionadas.append(t)
        return seleccionadas

    def _actualizar_botones_eliminacion(self):
        hay_trazas = bool(self.sesion.trazas) and not self.carga
        hay_sel = bool(self.trazas_seleccionadas_arbol()) and not self.carga
        self.btn_elim_arbol.setEnabled(hay_sel)
        self.btn_vaciar_arbol.setEnabled(hay_trazas)
        self.act_elim_sel.setEnabled(hay_sel or (self.sesion.activa is not None and not self.carga))
        self.act_vaciar.setEnabled(hay_trazas)

    def _menu_contextual_arbol(self, pos):
        if not self.sesion.trazas or self.carga:
            return
        item = self.arbol.itemAt(pos)
        menu = QMenu(self)
        sel = self.trazas_seleccionadas_arbol()
        if item and not sel:
            self.arbol.setCurrentItem(item)
            sel = self.trazas_seleccionadas_arbol()

        if sel:
            txt = (
                f"Eliminar traza ({sel[0].titulo})"
                if len(sel) == 1
                else f"Eliminar {len(sel)} trazas seleccionadas"
            )
            act_sel = menu.addAction(txt)
            act_sel.triggered.connect(lambda: self.eliminar_trazas(sel))

        if item:
            padre = item if item.childCount() else item.parent()
            if padre and padre.childCount() > 1:
                trazas_grupo = [
                    padre.child(i).data(0, Qt.UserRole)
                    for i in range(padre.childCount())
                    if padre.child(i).data(0, Qt.UserRole) is not None
                ]
                act_grp = menu.addAction(f"Eliminar archivo completo ({len(trazas_grupo)} trazas)")
                act_grp.triggered.connect(lambda: self.eliminar_trazas(trazas_grupo))

        menu.addSeparator()
        act_todo = menu.addAction(f"Vaciar todas las trazas ({len(self.sesion.trazas)})")
        act_todo.triggered.connect(self.vaciar_trazas)
        menu.exec(self.arbol.viewport().mapToGlobal(pos))

    def eliminar_seleccionadas(self):
        if self.carga:
            return
        sel = self.trazas_seleccionadas_arbol()
        if not sel and self.sesion.activa is not None:
            sel = [self.sesion.activa]
        if sel:
            self.eliminar_trazas(sel)
        else:
            self.registrar("No hay trazas seleccionadas para eliminar.")

    def vaciar_trazas(self, confirmar=True):
        if self.carga or not self.sesion.trazas:
            return
        if confirmar and len(self.sesion.trazas) > 1:
            resp = QMessageBox.question(
                self,
                "Vaciar sesión",
                f"¿Eliminar todas las {len(self.sesion.trazas)} trazas cargadas?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if resp != QMessageBox.StandardButton.Yes:
                return
        self.eliminar_trazas(list(self.sesion.trazas))

    def eliminar_trazas(self, trazas):
        if self.carga or not trazas:
            return
        eliminadas, requiere_lote = self.sesion.eliminar_trazas(trazas)
        if not eliminadas:
            return
        self.registrar(
            f"Eliminada{'s' if eliminadas != 1 else ''} {eliminadas} traza{'s' if eliminadas != 1 else ''} · "
            f"{len(self.sesion.trazas)} restante{'s' if len(self.sesion.trazas) != 1 else ''}"
        )
        self.refrescar()
        if requiere_lote:
            self.cargar([], "actualizar")

    def elegir(self, item, _anterior):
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
            item = QTreeWidgetItem(
                grupos[t.grupo],
                [f"{etiqueta}{m.lambda_nm} nm", cierre, "Conforme" if bueno else "No conforme"],
            )
            item.setData(0, Qt.UserRole, t)
            item.setToolTip(1, m.validacion_cierre.detalle)
            item.setToolTip(2, t.resultado.veredicto)
            item.setForeground(1, QColor(color_estado(cierre)))
            item.setForeground(2, QColor(color_estado(t.resultado.veredicto_base)))
            item.setTextAlignment(1, Qt.AlignCenter)
            if t is self.sesion.activa:
                self.arbol.setCurrentItem(item)
        n_arch = len(grupos)
        n_trz = len(self.sesion.trazas)
        self.info_arbol.setText(
            f"{n_arch} archivo{'s' if n_arch != 1 else ''} · {n_trz} traza{'s' if n_trz != 1 else ''}"
        )

    def refrescar(self):
        t = self.sesion.activa
        for a in self.exportadores:
            a.setEnabled(t is not None and not self.carga)
        self.actualizando = True
        try:
            self.armar_arbol()
            if not t:
                self.ventanas = self.bidir = None
                self.resumen_rec = None
                if self._inspector_auto:
                    self._inspector_auto = False
                    self.dock_inspector.hide()
                self.inspector.limpiar()
                self.vistas.limpiar()
                return
            self.inspector.mostrar(t, self.sesion.cfg)
            self.inspector.setEnabled(not self.carga)
            es_especial = bool(t.resultado.es_referencial or t.resultado.medicion.formato == "veex")
            if es_especial:
                if self.dock_inspector.isHidden():
                    self._inspector_auto = True
                    self.dock_inspector.show()
                    self.dock_inspector.raise_()
                    self.registrar(
                        f"Medición referencial ({t.resultado.medicion.lambda_nm} nm · "
                        f"{t.resultado.medicion.formato.upper()}): Inspector de propiedades abierto automáticamente."
                    )
            elif self._inspector_auto:
                self._inspector_auto = False
                self.dock_inspector.hide()
            self.ventanas = self.bidir = None
            try:
                self.ventanas, self.bidir = self.sesion.comparar()
            except Exception as exc:
                self.registrar(f"Comparación no disponible · {exc}")

            if self.recomendaciones_activas:
                factor_h = float(
                    t.opciones.get(
                        "factor_helicoidal_pct",
                        self.sesion.cfg.get("factor_helicoidal_por_defecto", 0.0),
                    )
                    or 0.0
                )
                self.resumen_rec = generar_recomendaciones(
                    t.resultado,
                    cfg=self.sesion.cfg,
                    res_ventanas=self.ventanas,
                    res_bidir=self.bidir,
                    factor_helicoidal_pct=factor_h,
                )
            else:
                self.resumen_rec = None

            self.vistas.mostrar(t, self.ventanas, self.bidir, resumen_rec=self.resumen_rec)
        finally:
            self.actualizando = False
            self._actualizar_botones_eliminacion()

    def cambio(self, *_):
        if not self.actualizando and self.sesion.activa and not self.carga:
            self.inspector.aplicar(self.sesion.activa)
            self.recalcular()

    def reclasificar(self, fila, tipo):
        t = self.sesion.activa
        t.base.eventos[fila].tipo = tipo
        self.registrar(f"{t.titulo} · Evento {fila + 1} reclasificado como {tipo}")
        self.recalcular()

    def recalcular(self):
        if self.sesion.activa:
            try:
                self.sesion.recalcular()
                self.refrescar()
                self.registrar(
                    "Recálculo · " + self.sesion.activa.resultado.medicion.validacion_cierre.detalle
                )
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

    def exportar_mapa_svg(self):
        if self.sesion.activa:
            self.vistas.mapa.mostrar(
                self.sesion.activa.resultado,
                oscuro=self.oscuro,
                mostrar_recomendaciones=self.recomendaciones_activas,
                fuente=self.fuente_familia,
            )
            self.vistas.mapa.exportar_svg()

    def exportar_mapa_png(self):
        if self.sesion.activa:
            self.vistas.mapa.mostrar(
                self.sesion.activa.resultado,
                oscuro=self.oscuro,
                mostrar_recomendaciones=self.recomendaciones_activas,
                fuente=self.fuente_familia,
            )
            self.vistas.mapa.exportar_png()

    def exportar(self, tipo):
        if not self.sesion.activa:
            return
        res = self.sesion.activa.resultado
        extension = "xlsx" if tipo == "Excel" else tipo.lower()
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            f"Exportar {tipo}",
            f"{res.nombre_reporte_sugerido}.{extension}",
            f"{tipo} (*.{extension})",
        )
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
