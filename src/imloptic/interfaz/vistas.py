"""Presentación de los resultados, recomendaciones y auditoría de la traza activa."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget,
    QTabWidget, QVBoxLayout, QWidget,
)

from imloptic.clausulas import explicar_clausula
from .componentes import Tabla, boton, color_estado, panel, titulo
from .edicion import Manual
from .graficas import Mapa, Perfil


class TarjetaRecomendacion(QFrame):
    """Tarjeta desplegable compacta para una recomendación técnica."""

    def __init__(self, rec):
        super().__init__()
        self.setObjectName("tarjeta")
        self.rec = rec
        self._abierta = False

        pos = f"{rec.pos_km:.3f} km" if rec.pos_km is not None else "Global"
        ahorro = f" · ~{rec.ahorro_estimado_dB:.2f} dB" if rec.ahorro_estimado_dB else ""
        self._titulo_base = f"[{rec.prioridad}]  {rec.elemento} ({pos}{ahorro})"

        self.btn_cab = QPushButton(f"▸  {self._titulo_base}")
        self.btn_cab.setCheckable(True)
        self.btn_cab.setStyleSheet("QPushButton {text-align:left;font-weight:700;border:0;padding:5px 6px;}")
        c_prio = color_estado(rec.prioridad)
        if c_prio:
            self.btn_cab.setStyleSheet(
                f"QPushButton {{text-align:left;font-weight:700;border:0;border-left:3px solid {c_prio};"
                "padding:5px 7px;}}"
            )
        self.btn_cab.toggled.connect(self.establecer_abierta)

        self.cuerpo = QWidget()
        vc = QVBoxLayout(self.cuerpo)
        vc.setContentsMargins(10, 2, 8, 7)
        vc.setSpacing(4)
        lbl_p = QLabel(f"<b>Problema:</b> {rec.problema}")
        lbl_p.setWordWrap(True)
        lbl_a = QLabel(f"<b>Acción:</b> {rec.accion}")
        lbl_a.setWordWrap(True)
        btn_cl = boton(f"Cláusula {rec.clausula} (ver norma)", self._ver_clausula)
        btn_cl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        vc.addWidget(lbl_p)
        vc.addWidget(lbl_a)
        vc.addWidget(btn_cl)
        self.cuerpo.setVisible(False)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        lay.addWidget(self.btn_cab)
        lay.addWidget(self.cuerpo)

    def _ver_clausula(self):
        tit, det = explicar_clausula(self.rec.clausula)
        QMessageBox.information(self, tit, det)

    def establecer_abierta(self, abierta):
        self._abierta = bool(abierta)
        bloqueado = self.btn_cab.blockSignals(True)
        self.btn_cab.setChecked(self._abierta)
        self.btn_cab.blockSignals(bloqueado)
        self.btn_cab.setText(f"{'▾' if self._abierta else '▸'}  {self._titulo_base}")
        self.cuerpo.setVisible(self._abierta)


class PanelRecomendaciones(QWidget):
    """Panel acoplable con tarjetas desplegables de recomendaciones y botón encendido/apagado."""

    def __init__(self, al_cambiar_estado):
        super().__init__()
        self._al_cambiar_estado = al_cambiar_estado
        self.tarjetas: list[TarjetaRecomendacion] = []
        self._todo_abierto = False

        self.chk_activo = QCheckBox("Recomendaciones activas")
        self.chk_activo.setChecked(False)
        self.chk_activo.toggled.connect(self._on_toggle)
        self.btn_expandir = boton("Expandir todo", self.alternar_todo)
        self.btn_expandir.setEnabled(False)
        self.resumen = titulo("Cargue una medición para analizar recomendaciones de mejora.")

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.cont = QWidget()
        self.cont_lay = QVBoxLayout(self.cont)
        self.cont_lay.setContentsMargins(4, 4, 4, 4)
        self.cont_lay.setSpacing(5)
        self.cont_lay.addStretch()
        self.scroll.setWidget(self.cont)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 3, 4, 3)
        layout.setSpacing(4)
        layout.addWidget(panel(self.chk_activo, None, self.btn_expandir, horizontal=True))
        layout.addWidget(self.resumen)
        layout.addWidget(self.scroll, 1)

    def _on_toggle(self, estado):
        if self._al_cambiar_estado:
            self._al_cambiar_estado(estado)

    def sincronizar_interruptor(self, activas):
        bloqueado = self.chk_activo.blockSignals(True)
        self.chk_activo.setChecked(activas)
        self.chk_activo.blockSignals(bloqueado)

    def _vaciar_tarjetas(self):
        self.tarjetas.clear()
        self._todo_abierto = False
        self.btn_expandir.setText("Expandir todo")
        self.btn_expandir.setEnabled(False)
        while self.cont_lay.count():
            item = self.cont_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.cont_lay.addStretch()

    def alternar_todo(self):
        self._todo_abierto = not self._todo_abierto
        for card in self.tarjetas:
            card.establecer_abierta(self._todo_abierto)
        self.btn_expandir.setText("Contraer todo" if self._todo_abierto else "Expandir todo")

    def limpiar(self, activas=True):
        self.sincronizar_interruptor(activas)
        self._vaciar_tarjetas()
        if activas:
            self.resumen.setText("Cargue una medición para analizar recomendaciones de mejora.")
        else:
            self.resumen.setText("Recomendaciones apagadas · Actívelas aquí o desde el menú Paneles.")

    def mostrar(self, resumen_rec, activas=True):
        self.sincronizar_interruptor(activas)
        self._vaciar_tarjetas()
        if not activas or resumen_rec is None:
            self.resumen.setText(
                "Recomendaciones apagadas · Actívelas aquí o desde el menú Paneles."
                if not activas
                else "Sin datos de recomendaciones."
            )
            return None
        self.resumen.setText(resumen_rec.resumen_ejecutivo)
        if self.cont_lay.count():
            self.cont_lay.takeAt(self.cont_lay.count() - 1)
        for r in resumen_rec.recomendaciones:
            card = TarjetaRecomendacion(r)
            self.tarjetas.append(card)
            self.cont_lay.addWidget(card)
        self.cont_lay.addStretch()
        self.btn_expandir.setEnabled(bool(self.tarjetas))
        return resumen_rec


class Vistas(QStackedWidget):
    """Contenedor central con pestañas cerrables y reabribles desde el menú Paneles."""

    pestana_cambiada = Signal(str, bool)

    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.currentChanged.connect(self.graficar)

        # Pantalla de respaldo si el usuario oculta todas las pestañas centrales
        self.vacio = panel(
            None,
            titulo("Todas las ventanas de trabajo están ocultas."),
            panel(
                None,
                boton("Mostrar todas las ventanas", self.mostrar_todas_pestanas),
                None,
                horizontal=True,
            ),
            None,
        )
        self.addWidget(self.tabs)
        self.addWidget(self.vacio)

        # 1. Salto por Salto
        self.veredicto = titulo("Abra un archivo OTDR o inicie una captura manual")
        self.datos = QLabel()
        self.datos.setObjectName("datos")
        self.datos.setVisible(False)
        self.tarjetas = {}
        barra_tarjetas = QWidget()
        lay_tarjetas = QHBoxLayout(barra_tarjetas)
        lay_tarjetas.setContentsMargins(0, 2, 0, 2)
        lay_tarjetas.setSpacing(6)
        for clave, etq, ayuda in (
            ("formato", "FORMATO", "Fabricante y formato de reporte detectado automáticamente."),
            ("lambda", "VENTANA (λ)", "Longitud de onda de prueba: 1310 nm (2.ª ventana) o 1550 nm (3.ª ventana)."),
            ("longitud", "LONGITUD", "Distancia óptica total medida del enlace en kilómetros."),
            ("perdida", "PÉRDIDA TOTAL", "Atenuación acumulada de extremo a extremo del tramo (dB)."),
            ("cierre", "CIERRE (≤ 0.02 dB)", "Validación matemática: suma de secciones + eventos frente al total del PDF."),
            ("empalmes", "EMPALMES (≤ 0.10 dB)", "Cantidad total de empalmes y cuántos superan el límite individual de 0.10 dB (Cláus. 7.2)."),
            ("media_emp", "MEDIA EMP. (≤ 0.08 dB)", "Promedio de pérdida de los empalmes de fusión frente al límite de 0.08 dB (Cláus. 7.2)."),
        ):
            card = QFrame()
            card.setObjectName("tarjeta")
            card.setToolTip(ayuda)
            vlay = QVBoxLayout(card)
            vlay.setContentsMargins(9, 5, 9, 5)
            vlay.setSpacing(1)
            l_etq = QLabel(etq)
            l_etq.setObjectName("tarjeta_etq")
            l_val = QLabel("—")
            l_val.setObjectName("tarjeta_val")
            vlay.addWidget(l_etq)
            vlay.addWidget(l_val)
            lay_tarjetas.addWidget(card, 1)
            self.tarjetas[clave] = l_val
        self.btn_calculos = boton("Ver cálculos…", ventana.mostrar_calculos)
        self.btn_calculos.setToolTip("Muestra fórmulas y cálculos paso a paso de esta traza (Ctrl+K)")
        self.btn_calculos.setEnabled(False)
        self.btn_calculos.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        lay_tarjetas.addWidget(self.btn_calculos)
        self.barra_tarjetas = barra_tarjetas
        self.banner_rec_lbl = QLabel()
        self.banner_rec_lbl.setWordWrap(True)
        self.banner_rec_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        btn_ver_rec = boton("Ver recomendaciones", ventana.enfocar_recomendaciones)
        btn_apagar_rec = boton("Apagar", lambda: ventana.establecer_recomendaciones(False))
        for b in (btn_ver_rec, btn_apagar_rec):
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.banner_rec = panel(
            self.banner_rec_lbl,
            btn_ver_rec,
            btn_apagar_rec,
            horizontal=True,
        )
        self.banner_rec.setVisible(False)
        self.sec = Tabla("Inicio km|Fin km|Long. km|Pérd. dB|dB/km|Estado|Cláusula")
        self.ev = Tabla("Nº|Tipo|Pos. km|Pérd. dB|Refl. dB|Estado|Cláusula|Observación")
        self.ev.setToolTip("Doble clic en cualquier fila para ver toda la información del evento")
        self.filtro_ev = QComboBox()
        self.filtro_ev.addItems([
            "Todos los eventos",
            "Solo fallas (NO CUMPLE)",
            "Empalmes",
            "Conectores",
            "Ganancias",
            "No concluyentes",
            "Conformes (CUMPLE)",
        ])
        self.filtro_ev.setToolTip("Filtra qué eventos ver en la tabla sin modificar la medición")
        self.filtro_ev.currentIndexChanged.connect(self.aplicar_filtro_eventos)
        self.lbl_filtro_ev = QLabel("")
        self.lbl_filtro_ev.setObjectName("submarca")
        self._eventos_actuales = []
        divisor = QSplitter(Qt.Vertical)
        divisor.addWidget(panel(titulo("SECCIONES"), self.sec))
        divisor.addWidget(
            panel(
                panel(
                    titulo("EVENTOS   /   Doble clic para ver detalle"),
                    None,
                    QLabel("Filtrar:"),
                    self.filtro_ev,
                    self.lbl_filtro_ev,
                    horizontal=True,
                ),
                self.ev,
            )
        )
        divisor.setSizes([180, 260])
        self.pag_salto = panel(self.veredicto, self.barra_tarjetas, self.banner_rec, divisor)

        # 2. Mapa Unifilar vectorial y 3. Perfil Óptico
        self.mapa = Mapa(al_registrar=ventana.registrar)
        self.perfil = Perfil()

        # 4. 1310 vs 1550 nm
        self.info_v = titulo("Abra un archivo con las dos ventanas.")
        self.ventanas = Tabla("1310 km|1310 dB|1550 km|1550 dB|Δ dB|γ|Radio mm|Diagnóstico|Cláusula")
        self.pag_ventanas = panel(self.info_v, self.ventanas)

        # 5. Bidireccional (A<->B)
        self.info_b = titulo("Abra un par A→B y B→A de la misma longitud de onda.")
        self.bidir = Tabla("A→B km|B→A refl. km|Tipo|A→B dB|B→A dB|Real dB|ΔK dB|ΔMFD %|Estado|Diagnóstico")
        self.pag_bidir = panel(self.info_b, self.bidir)

        # 6. Lote de Cable (con eliminación de una o varias trazas)
        self.info_lote = titulo("Sin mediciones")
        self.lote = Tabla("Archivo|Fibra|λ nm|km|dB|Cierre|Veredicto")
        self.lote.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.lote.cellDoubleClicked.connect(self._seleccionar_fila_lote)
        self.btn_lote_elim = boton("Eliminar seleccionada(s)", self._eliminar_desde_lote)
        self.btn_lote_elim.setEnabled(False)
        self.btn_lote_vaciar = boton("Vaciar sesión", ventana.vaciar_trazas)
        self.btn_lote_vaciar.setEnabled(False)
        self.mufas = Tabla("Pos. km|Fibras afectadas|Pérdidas dB|Observación")
        self.mufas.habilitar_ajuste_texto()
        self.pag_lote = panel(
            panel(self.info_lote, None, self.btn_lote_elim, self.btn_lote_vaciar, horizontal=True),
            self.lote,
            titulo("FALLAS EN MUFA   /   Archivos originales · SC/APC · Sin ediciones de sesión"),
            self.mufas,
        )

        # 7. Captura Manual / Respaldo (R8)
        self.manual = Manual(ventana)

        # Registro ordenado de todas las ventanas centrales (siempre vivas aunque se cierren)
        self._paginas = [
            ("salto", "Salto por Salto", self.pag_salto),
            ("mapa", "Mapa Unifilar", self.mapa.pagina),
            ("perfil", "Perfil Óptico", self.perfil),
            ("ventanas", "1310 vs 1550 nm", self.pag_ventanas),
            ("bidir", "Bidireccional (A↔B)", self.pag_bidir),
            ("lote", "Lote de Cable", self.pag_lote),
            ("manual", "Captura Manual / Respaldo (R8)", self.manual),
        ]
        self._por_clave = {clave: (nombre, widget) for clave, nombre, widget in self._paginas}
        self._por_widget = {widget: clave for clave, _, widget in self._paginas}

        # Pestañas opcionales ocultas por defecto (Bidireccional aparece solo cuando se activa o se abre un par A<->B)
        self._opcionales = {"bidir"}
        for clave, nombre, widget in self._paginas:
            if clave not in self._opcionales:
                self.tabs.addTab(widget, nombre)

        # Consola de auditoría (dock inferior)
        self.consola = QTabWidget()
        self.obs = Tabla("Nº|Código|Cláusula|Pos. km|Observación")
        self.integridad = Tabla("Código|Hallazgo|Cláusula|Detalle")
        for tabla in (self.obs, self.integridad):
            tabla.setToolTip("Doble clic en cualquier fila para ver el detalle completo")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.consola.addTab(self.obs, "Observaciones Normativas")
        self.consola.addTab(self.integridad, "Integridad / Anti-Maquillaje")
        self.consola.addTab(self.log, "Log de Ejecución")

        # Panel de recomendaciones (dock independiente encendible/apagable)
        self.panel_rec = PanelRecomendaciones(ventana.establecer_recomendaciones)

    @property
    def definicion_pestanas(self):
        return [(clave, nombre) for clave, nombre, _ in self._paginas]

    def pestana_visible(self, clave):
        _, widget = self._por_clave[clave]
        return self.tabs.indexOf(widget) != -1

    def establecer_pestana(self, clave, visible, enfocar=False):
        nombre, widget = self._por_clave[clave]
        idx = self.tabs.indexOf(widget)
        if visible:
            if idx == -1:
                orden_objetivo = [c for c, _, _ in self._paginas].index(clave)
                pos_insercion = self.tabs.count()
                for i in range(self.tabs.count()):
                    c_existente = self._por_widget.get(self.tabs.widget(i))
                    if c_existente is not None:
                        orden_ex = [c for c, _, _ in self._paginas].index(c_existente)
                        if orden_ex > orden_objetivo:
                            pos_insercion = i
                            break
                idx = self.tabs.insertTab(pos_insercion, widget, nombre)
                self.pestana_cambiada.emit(clave, True)
            self.setCurrentWidget(self.tabs)
            if enfocar:
                self.tabs.setCurrentIndex(idx)
                self.graficar()
        else:
            if idx != -1:
                self.tabs.removeTab(idx)
                self.pestana_cambiada.emit(clave, False)
            if self.tabs.count() == 0:
                self.setCurrentWidget(self.vacio)

    def enfocar_pestana(self, clave):
        self.establecer_pestana(clave, True, enfocar=True)

    def mostrar_todas_pestanas(self, incluir_opcionales=False):
        for clave, _, _ in self._paginas:
            if clave in self._opcionales and not incluir_opcionales:
                continue
            self.establecer_pestana(clave, True, enfocar=False)
        self.setCurrentWidget(self.tabs)
        if self.tabs.count():
            self.tabs.setCurrentIndex(0)

    def _al_cerrar_indice(self, idx):
        widget = self.tabs.widget(idx)
        clave = self._por_widget.get(widget)
        if clave:
            self.establecer_pestana(clave, False)

    def _seleccionar_fila_lote(self, fila, _col):
        if 0 <= fila < len(self.ventana.sesion.trazas):
            self.ventana.seleccionar(self.ventana.sesion.trazas[fila])

    def _eliminar_desde_lote(self):
        filas = sorted({idx.row() for idx in self.lote.selectionModel().selectedRows()})
        trazas = [
            self.ventana.sesion.trazas[i]
            for i in filas
            if 0 <= i < len(self.ventana.sesion.trazas)
        ]
        if trazas:
            self.ventana.eliminar_trazas(trazas)
        else:
            self.ventana.registrar("Seleccione una o más filas en Lote de Cable para eliminar.")

    def graficar(self):
        t = self.ventana.sesion.activa
        if not t:
            return
        actual = self.tabs.currentWidget()
        if actual is self.mapa.pagina:
            self.mapa.mostrar(
                t.resultado,
                oscuro=self.ventana.oscuro,
                mostrar_recomendaciones=self.ventana.recomendaciones_activas,
                fuente=self.ventana.fuente_familia,
            )
            self.mapa.setFocus(Qt.FocusReason.TabFocusReason)
        elif actual is self.perfil:
            self.perfil.mostrar(t.resultado.medicion, self.ventana.oscuro)

    def limpiar(self):
        self.veredicto.setText("Abra un archivo OTDR o inicie una captura manual")
        self.veredicto.setStyleSheet("")
        self.datos.clear()
        for l_val in self.tarjetas.values():
            l_val.setText("—")
            l_val.setStyleSheet("")
        self.btn_calculos.setEnabled(False)
        self.banner_rec.setVisible(False)
        self._eventos_actuales = []
        self.lbl_filtro_ev.clear()
        self.sec.llenar([])
        self.ev.llenar([])
        self.obs.llenar([])
        self.integridad.llenar([])
        self.consola.setTabText(1, "Integridad / Anti-Maquillaje")
        self.info_v.setText("Abra un archivo con las dos ventanas.")
        self.ventanas.llenar([])
        self.info_b.setText("Abra un par A→B y B→A de la misma longitud de onda.")
        self.bidir.llenar([])
        self.info_lote.setText("Sin mediciones")
        self.lote.llenar([])
        self.mufas.llenar([])
        self.btn_lote_elim.setEnabled(False)
        self.btn_lote_vaciar.setEnabled(False)
        self.mapa.limpiar()
        self.perfil.limpiar()
        self.panel_rec.limpiar(self.ventana.recomendaciones_activas)

    def mostrar(self, t, ventanas, bidir, resumen_rec=None):
        res = t.resultado
        m = res.medicion
        self.veredicto.setText(res.veredicto)
        color = color_estado(res.veredicto_base)
        fuente_esc = self.ventana.fuente_familia.replace("'", "\\'")
        sz_ver = max(self.ventana.fuente_tamano + 3, 12)
        self.veredicto.setStyleSheet(
            f"QLabel#titulo {{color:{color};border-left:4px solid {color};"
            f"padding:5px 10px;font-family:'{fuente_esc}';font-size:{sz_ver}pt;font-weight:700;}}"
        )
        cierre = "OK" if m.validacion_cierre.valido else "FAIL"
        self.datos.setText(
            f"  {m.formato.upper()}   ·   {m.lambda_nm} nm   /   {m.longitud_km:.4f} km"
            f"   /   {m.perdida_tramo_dB:.3f} dB   /   Cierre {cierre}   /   {res.empalmes_total} empalmes"
        )
        self.datos.setToolTip(t.titulo)
        media_txt = f"{res.media_empalmes_dB:.3f} dB" if res.media_empalmes_dB is not None else "—"
        valores_tarjetas = {
            "formato": m.formato.upper(),
            "lambda": f"{m.lambda_nm} nm",
            "longitud": f"{m.longitud_km:.3f} km",
            "perdida": f"{m.perdida_tramo_dB:.3f} dB",
            "cierre": cierre,
            "empalmes": f"{res.empalmes_total} ({res.empalmes_sobre_010} > 0.10)",
            "media_emp": media_txt,
        }
        for k, val in valores_tarjetas.items():
            lbl = self.tarjetas[k]
            lbl.setText(val)
            lbl.setStyleSheet("")
            lbl.setToolTip(m.validacion_cierre.detalle if k == "cierre" else t.titulo)
        c_cierre = color_estado(cierre)
        if c_cierre:
            self.tarjetas["cierre"].setStyleSheet(f"color:{c_cierre};")
        if res.media_empalmes_dB is not None:
            c_med = color_estado("NO CUMPLE" if res.media_empalmes_dB > 0.08 else "CUMPLE")
            if c_med:
                self.tarjetas["media_emp"].setStyleSheet(f"color:{c_med};")
        self.btn_calculos.setEnabled(True)

        # Banner resumido de recomendaciones (solo visible cuando está encendido)
        if self.ventana.recomendaciones_activas and resumen_rec is not None:
            self.banner_rec_lbl.setText(f"Asistente de mejora · {resumen_rec.resumen_ejecutivo}")
            self.banner_rec.setVisible(True)
        else:
            self.banner_rec.setVisible(False)
        self.panel_rec.mostrar(resumen_rec, activas=self.ventana.recomendaciones_activas)

        self.sec.llenar(
            (s.inicio_km, s.fin_km, s.longitud_km, s.perdida_dB, s.pendiente_dB_km, s.estado, s.clausula)
            for s in m.secciones
        )
        self._eventos_actuales = list(m.eventos)
        self.ev.llenar(
            (
                e.n,
                e.tipo,
                e.pos_km,
                e.perdida_dB,
                e.reflectancia_dB,
                e.estado,
                e.clausula,
                " · ".join(o.texto for o in e.observaciones),
            )
            for e in m.eventos
        )
        self.ev.setColumnWidth(1, 112)
        for i, ev in enumerate(m.eventos):
            if ev.tipo in ("empalme", "ganancia", "conector"):
                combo = QComboBox()
                combo.addItems(["empalme", "conector", "ganancia"])
                combo.setCurrentText(ev.tipo)
                combo.setToolTip(f"Original · {ev.tipo_original}")
                combo.textActivated.connect(lambda tipo, fila=i: self.ventana.reclasificar(fila, tipo))
                self.ev.setCellWidget(i, 1, combo)
        self.aplicar_filtro_eventos()

        obs = list(res.observaciones)
        for comparacion in (ventanas, bidir):
            if comparacion:
                obs.extend(comparacion.observaciones)
        self.obs.llenar((i, o.codigo, o.clausula, o.pos_km, o.texto) for i, o in enumerate(obs, 1))
        self.integridad.llenar((h.codigo, h.titulo, h.clausula, h.detalle) for h in res.hallazgos_integridad)
        self.consola.setTabText(1, f"Integridad / Anti-Maquillaje ({len(res.hallazgos_integridad)})")

        self.info_v.setText(
            f"{ventanas.curvaturas_confirmadas} curvaturas confirmadas   ·   "
            f"{ventanas.solo_1550_count} eventos solo a 1550 nm   ·   Radio estimado (Marcuse)"
            if ventanas
            else "Se necesitan ambas ventanas en el mismo archivo."
        )
        pares = ventanas.pares if ventanas else []
        self.ventanas.llenar(
            (
                (
                    p.pos_1310_km,
                    p.perdida_1310_dB,
                    p.pos_1550_km,
                    p.perdida_1550_dB,
                    p.diferencia_dB,
                    p.gamma_espectral,
                    p.radio_estimado_mm,
                    p.diagnostico,
                    p.clausula,
                )
                for p in pares
            ),
            {i for i, p in enumerate(pares) if p.es_no_conforme or p.radio_estimado_mm},
        )
        self.info_b.setText(
            f"{bidir.ganancias_resueltas} ganancias resueltas   ·   Tolerancia {bidir.tolerancia_m} m"
            if bidir
            else "Abra un par A→B y B→A con λ coincidente y única en cada sentido."
        )
        self.bidir.llenar(
            (
                p.pos_ab_km,
                p.pos_ba_reflejada_km,
                p.tipo,
                p.perdida_ab_dB,
                p.perdida_ba_dB,
                p.perdida_real_dB,
                p.delta_k_dB,
                p.delta_mfd_pct,
                p.estado,
                p.diagnostico,
            )
            for p in (bidir.pares if bidir else [])
        )
        self.actualizar_lote()
        self.graficar()

    def aplicar_filtro_eventos(self):
        filtro = self.filtro_ev.currentText()
        visibles = 0
        total = len(self._eventos_actuales)
        for i, ev in enumerate(self._eventos_actuales):
            if filtro == "Solo fallas (NO CUMPLE)":
                mostrar = ev.estado == "NO CUMPLE"
            elif filtro == "Empalmes":
                mostrar = ev.tipo == "empalme"
            elif filtro == "Conectores":
                mostrar = ev.tipo in ("conector", "inicio")
            elif filtro == "Ganancias":
                mostrar = ev.tipo == "ganancia"
            elif filtro == "No concluyentes":
                mostrar = ev.estado == "NO CONCLUYENTE"
            elif filtro == "Conformes (CUMPLE)":
                mostrar = ev.estado == "CUMPLE"
            else:
                mostrar = True
            self.ev.setRowHidden(i, not mostrar)
            if mostrar:
                visibles += 1
        self.lbl_filtro_ev.setText(f"{visibles}/{total}" if total else "")

    def actualizar_lote(self):
        sesion = self.ventana.sesion
        resultados = [t.resultado for t in sesion.trazas]
        ok = sum(r.veredicto_base == "EN BUENAS CONDICIONES" for r in resultados)
        tiene = bool(resultados)
        self.btn_lote_elim.setEnabled(tiene)
        self.btn_lote_vaciar.setEnabled(tiene)
        self.info_lote.setText(
            f"{len(resultados)} mediciones   ·   {ok} conformes   ·   "
            f"{len(resultados) - ok} no conformes   /   Doble clic para inspeccionar · Ctrl/Shift para eliminar varias"
            if tiene
            else "Sin mediciones"
        )
        self.lote.llenar(
            (
                m.archivo_origen,
                m.fibra,
                m.lambda_nm,
                m.longitud_km,
                m.perdida_tramo_dB,
                "OK" if m.validacion_cierre.valido else "FAIL",
                r.veredicto,
            )
            for r in resultados
            for m in [r.medicion]
        )
        self.mufas.llenar(
            (
                f.pos_media_km,
                ", ".join(f.fibras_afectadas),
                ", ".join(map(str, f.perdidas_dB)),
                f.observacion.texto,
            )
            for f in (sesion.lote.fallas_correlacionadas if sesion.lote else [])
        )
