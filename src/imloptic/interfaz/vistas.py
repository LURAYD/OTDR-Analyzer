"""Presentación de los resultados y de la auditoría de la traza activa."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QPlainTextEdit, QSplitter, QTabWidget

from .componentes import Tabla, color_estado, panel, titulo
from .edicion import Manual
from .graficas import Mapa, Perfil


class Vistas(QTabWidget):
    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.veredicto = titulo("Abra un archivo OTDR o inicie una captura manual")
        self.datos = QLabel()
        self.datos.setObjectName("datos")
        self.datos.setWordWrap(True)
        self.sec = Tabla("Inicio km|Fin km|Long. km|Pérd. dB|dB/km|Estado|Cláusula")
        self.ev = Tabla("Nº|Tipo|Pos. km|Pérd. dB|Refl. dB|Estado|Cláusula|Observación")
        divisor = QSplitter(Qt.Vertical)
        divisor.addWidget(panel(titulo("SECCIONES"), self.sec))
        divisor.addWidget(panel(titulo("EVENTOS   /   Seleccione el tipo para reclasificar"), self.ev))
        divisor.setSizes([180, 260])
        self.addTab(panel(self.veredicto, self.datos, divisor), "Salto por Salto")
        self.mapa = Mapa()
        self.perfil = Perfil()
        self.addTab(self.mapa.pagina, "Mapa Unifilar")
        self.addTab(self.perfil, "Perfil Óptico")
        self.info_v = titulo("Abra un archivo con las dos ventanas.")
        self.ventanas = Tabla("1310 km|1310 dB|1550 km|1550 dB|Δ dB|γ|Radio mm|Diagnóstico|Cláusula")
        self.addTab(panel(self.info_v, self.ventanas), "1310 vs 1550 nm")
        self.info_b = titulo("Abra un par A→B y B→A de la misma longitud de onda.")
        self.bidir = Tabla("A→B km|B→A refl. km|Tipo|A→B dB|B→A dB|Real dB|ΔK dB|ΔMFD %|Estado|Diagnóstico")
        self.addTab(panel(self.info_b, self.bidir), "Bidireccional (A↔B)")
        self.info_lote = titulo("Sin mediciones")
        self.lote = Tabla("Archivo|Fibra|λ nm|km|dB|Cierre|Veredicto")
        self.lote.cellDoubleClicked.connect(lambda i, j: ventana.seleccionar(ventana.sesion.trazas[i]))
        self.mufas = Tabla("Pos. km|Fibras afectadas|Pérdidas dB|Observación")
        self.addTab(panel(self.info_lote, self.lote,
                          titulo("FALLAS EN MUFA   /   Archivos originales · SC/APC · Sin ediciones de sesión"),
                          self.mufas), "Lote de Cable")
        self.manual = Manual(ventana)
        self.addTab(self.manual, "Captura Manual / Respaldo (R8)")
        self.consola = QTabWidget()
        self.obs = Tabla("Nº|Código|Cláusula|Pos. km|Observación")
        self.integridad = Tabla("Código|Hallazgo|Cláusula|Detalle")
        for tabla in (self.obs, self.integridad):
            tabla.setWordWrap(True)
            tabla.verticalHeader().setSectionResizeMode(tabla.verticalHeader().ResizeMode.ResizeToContents)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.consola.addTab(self.obs, "Observaciones Normativas")
        self.consola.addTab(self.integridad, "Integridad / Anti-Maquillaje")
        self.consola.addTab(self.log, "Log de Ejecución")
        self.currentChanged.connect(self.graficar)

    def graficar(self):
        t = self.ventana.sesion.activa
        if t:
            if self.currentIndex() == 1:
                self.mapa.mostrar(t.resultado)
            elif self.currentIndex() == 2:
                self.perfil.mostrar(t.resultado.medicion, self.ventana.oscuro)

    def mostrar(self, t, ventanas, bidir):
        res = t.resultado
        m = res.medicion
        self.veredicto.setText(res.veredicto)
        color = color_estado(res.veredicto_base)
        self.veredicto.setStyleSheet(f"QLabel#titulo {{color:{color};border-left:4px solid {color};"
                                     "padding:5px 10px;font: bold 13pt 'Segoe UI';}")
        cierre = "OK" if m.validacion_cierre.valido else "FAIL"
        self.datos.setText(f"  {m.formato.upper()}   ·   {m.lambda_nm} nm   /   {m.longitud_km:.4f} km"
                           f"   /   {m.perdida_tramo_dB:.3f} dB   /   Cierre {cierre}   /   {res.empalmes_total} empalmes")
        self.datos.setToolTip(t.titulo)
        self.sec.llenar((s.inicio_km, s.fin_km, s.longitud_km, s.perdida_dB,
                         s.pendiente_dB_km, s.estado, s.clausula) for s in m.secciones)
        self.ev.llenar((e.n, e.tipo, e.pos_km, e.perdida_dB, e.reflectancia_dB, e.estado,
                        e.clausula, " · ".join(o.texto for o in e.observaciones)) for e in m.eventos)
        self.ev.setColumnWidth(1, 112)
        for i, ev in enumerate(m.eventos):
            if ev.tipo in ("empalme", "ganancia", "conector"):
                combo = QComboBox()
                combo.addItems(["empalme", "conector", "ganancia"])
                combo.setCurrentText(ev.tipo)
                combo.setToolTip(f"Original · {ev.tipo_original}")
                combo.textActivated.connect(lambda tipo, fila=i: self.ventana.reclasificar(fila, tipo))
                self.ev.setCellWidget(i, 1, combo)
        obs = list(res.observaciones)
        for comparacion in (ventanas, bidir):
            if comparacion:
                obs.extend(comparacion.observaciones)
        self.obs.llenar((i, o.codigo, o.clausula, o.pos_km, o.texto) for i, o in enumerate(obs, 1))
        self.integridad.llenar((h.codigo, h.titulo, h.clausula, h.detalle) for h in res.hallazgos_integridad)
        self.consola.setTabText(1, f"Integridad / Anti-Maquillaje ({len(res.hallazgos_integridad)})")
        self.info_v.setText(f"{ventanas.curvaturas_confirmadas} curvaturas confirmadas   ·   "
                            f"{ventanas.solo_1550_count} eventos solo a 1550 nm   ·   Radio estimado (Marcuse)"
                            if ventanas else "Se necesitan ambas ventanas en el mismo archivo.")
        pares = ventanas.pares if ventanas else []
        self.ventanas.llenar(((p.pos_1310_km, p.perdida_1310_dB, p.pos_1550_km, p.perdida_1550_dB,
                               p.diferencia_dB, p.gamma_espectral, p.radio_estimado_mm, p.diagnostico,
                               p.clausula) for p in pares),
                             {i for i, p in enumerate(pares) if p.es_no_conforme or p.radio_estimado_mm})
        self.info_b.setText(f"{bidir.ganancias_resueltas} ganancias resueltas   ·   Tolerancia {bidir.tolerancia_m} m"
                            if bidir else "Abra un par A→B y B→A con λ coincidente y única en cada sentido.")
        self.bidir.llenar((p.pos_ab_km, p.pos_ba_reflejada_km, p.tipo, p.perdida_ab_dB, p.perdida_ba_dB,
                           p.perdida_real_dB, p.delta_k_dB, p.delta_mfd_pct, p.estado, p.diagnostico)
                          for p in (bidir.pares if bidir else []))
        self.actualizar_lote()
        self.graficar()

    def actualizar_lote(self):
        sesion = self.ventana.sesion
        resultados = [t.resultado for t in sesion.trazas]
        ok = sum(r.veredicto_base == "EN BUENAS CONDICIONES" for r in resultados)
        self.info_lote.setText(f"{len(resultados)} mediciones   ·   {ok} conformes   ·   "
                               f"{len(resultados)-ok} no conformes   /   Doble clic para inspeccionar")
        self.lote.llenar((m.archivo_origen, m.fibra, m.lambda_nm, m.longitud_km, m.perdida_tramo_dB,
                          "OK" if m.validacion_cierre.valido else "FAIL", r.veredicto)
                         for r in resultados for m in [r.medicion])
        self.mufas.llenar((f.pos_media_km, ", ".join(f.fibras_afectadas),
                           ", ".join(map(str, f.perdidas_dB)), f.observacion.texto)
                          for f in (sesion.lote.fallas_correlacionadas if sesion.lote else []))
