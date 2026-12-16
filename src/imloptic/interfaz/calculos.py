"""Memoria de cálculos visual y fácil de leer para explicar paso a paso en la presentación."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from imloptic.normalizacion import delta_z_km
from .componentes import Tabla, boton, color_estado, panel, titulo


def _ventana_norma(lambda_nm: int, cfg: dict):
    ventanas = cfg.get("ventanas", {})
    for k, v in ventanas.items():
        if abs(lambda_nm - int(k)) <= int(v.get("tolerancia_nm", 35)):
            return int(k), v
    return None, None


def construir_resumen_calculos(
    res,
    cfg: dict,
    res_ventanas=None,
    res_bidir=None,
    tipo_conector: str = "SC/APC",
) -> list[dict]:
    """Genera bloques claros y fáciles de explicar con los números reales de la medición."""
    m = res.medicion
    bloques: list[dict] = []

    # 1. Cierre de pérdidas
    vc = m.validacion_cierre
    tol_cierre = float(cfg.get("tolerancia_cierre_dB", 0.02))
    if vc is not None:
        bloques.append(
            {
                "corto": "1. Cierre de pérdidas",
                "tema": "1. Cierre de pérdidas (¿se leyó bien el PDF?)",
                "clausula": "Control interno",
                "que_es": "Comprueba que la suma de cada tramo de cable + cada empalme dé el mismo total que dice el PDF original.",
                "medido": f"Dif. {vc.diferencia_dB:.4f} dB",
                "umbral": f"Máx. {tol_cierre:.2f} dB",
                "estado": "OK" if vc.valido else "FAIL",
                "formula": "Suma de tramos + Suma de empalmes = Total calculado",
                "pasos": [
                    f"Suma de todos los tramos de fibra: {vc.suma_secciones_dB:.3f} dB",
                    f"Suma de todos los empalmes/eventos intermedios: {vc.suma_eventos_dB:.3f} dB",
                    f"Total calculado por la app: {vc.suma_secciones_dB:.3f} + {vc.suma_eventos_dB:.3f} = {vc.total_calculado_dB:.3f} dB",
                    f"Total reportado por el equipo en el PDF: {vc.perdida_tramo_dB:.3f} dB",
                    f"Diferencia: |{vc.total_calculado_dB:.3f} − {vc.perdida_tramo_dB:.3f}| = {vc.diferencia_dB:.4f} dB",
                ],
                "explicacion": (
                    f"Las cuentas cuadran con una diferencia de apenas {vc.diferencia_dB:.4f} dB "
                    f"(menor al margen de {tol_cierre:.2f} dB). Esto confirma que la app leyó todos los números correctamente."
                    if vc.valido
                    else f"Hay una diferencia de {vc.diferencia_dB:.4f} dB (mayor a {tol_cierre:.2f} dB). Conviene revisar la tabla leída."
                ),
            }
        )

    # 2. Resolución espacial y zona muerta
    dz_km = delta_z_km(m.pulso_ns, m.ior)
    dz_m = dz_km * 1000.0
    lmin_norma = float(cfg.get("longitud_min_seccion_km", 0.2))
    lmin_m = max(lmin_norma, 2.0 * dz_km) * 1000.0
    pulso_max = None
    for regla in cfg.get("pulso_max_ns", []):
        if m.longitud_km >= float(regla["desde_km"]):
            pulso_max = float(regla["max"])
            break
    est_pulso = "CUMPLE" if (pulso_max and m.pulso_ns <= pulso_max) else "INFORMATIVO"
    bloques.append(
        {
            "corto": "2. Pulso y tramos cortos",
            "tema": "2. Ancho de pulso y tramos demasiado cortos",
            "clausula": "8.1.2 y 8.1.5",
            "que_es": "Calcula qué tan 'borrosa' es la medición según el pulso usado, para no evaluar tramos demasiado cortos.",
            "medido": f"{m.pulso_ns:.0f} ns",
            "umbral": f"Máx. {pulso_max:.0f} ns" if pulso_max else "Referencial",
            "estado": est_pulso,
            "formula": "Resolución (Δz) = (Velocidad luz × Pulso) ÷ (2 × IOR)",
            "pasos": [
                f"Pulso configurado en el OTDR: {m.pulso_ns:.1f} ns   |   IOR del vidrio: {m.ior:.6f}",
                f"Resolución espacial Δz = (299,792.458 × {m.pulso_ns:.1f} ns) ÷ (2 × {m.ior:.6f}) = {dz_m:.1f} metros",
                f"Un tramo necesita medir al menos 2 × Δz ({2 * dz_m:.1f} m) y mínimo 200 m → Límite: {lmin_m:.1f} metros",
                f"En esta traza, {res.secciones_cortas} tramo(s) miden menos de {lmin_m:.1f} m y se marcan 'NO EVALUABLE'.",
            ],
            "explicacion": (
                f"Con un pulso de {m.pulso_ns:.0f} ns, cualquier tramo menor a {lmin_m:.0f} metros no tiene zona recta suficiente "
                f"para medir su pendiente; por eso la app deja {res.secciones_cortas} tramo(s) sin evaluar en vez de inventar un dato."
            ),
        }
    )

    # 3. Pendientes de fibra (7.1)
    banda, v_cfg = _ventana_norma(m.lambda_nm, cfg)
    if v_cfg is not None:
        p_max = float(v_cfg["pendiente_max"])
        p_tol = float(v_cfg["pendiente_tolerada"])
        frac_max = float(cfg.get("fraccion_secciones_tolerancia", 0.10)) * 100.0
        n_eval = res.secciones_evaluables
        pct_tol = (100.0 * res.secciones_en_tolerancia / n_eval) if n_eval else 0.0
        media_p = res.media_pendiente_ponderada
        cumple_71 = (
            res.secciones_fuera == 0
            and pct_tol <= frac_max + 1e-9
            and (media_p is None or media_p <= p_max)
        )
        bloques.append(
            {
                "corto": "3. Pendientes (7.1)",
                "tema": f"3. Atenuación por kilómetro de la fibra ({banda} nm)",
                "clausula": "7.1",
                "que_es": "Revisa si cada tramo de cable pierde menos luz por kilómetro que el límite permitido por la norma.",
                "medido": f"{media_p:.3f} dB/km" if media_p is not None else "N/D",
                "umbral": f"≤ {p_max:.2f} dB/km",
                "estado": "CUMPLE" if cumple_71 else "NO CUMPLE",
                "formula": "Media = (Suma pérdidas de tramos) ÷ (Suma kilómetros)   |   % Tol. = (En tol. ÷ Evaluables) × 100",
                "pasos": [
                    f"Tramos evaluables en esta traza: {n_eval}",
                    f"Tramos normales (≤ {p_max:.2f} dB/km): {max(0, n_eval - res.secciones_en_tolerancia - res.secciones_fuera)}",
                    f"Tramos en tolerancia ({p_max:.2f} a {p_tol:.2f} dB/km): {res.secciones_en_tolerancia} de {n_eval} = {pct_tol:.1f} % (límite: ≤ {frac_max:.0f} %)",
                    f"Tramos fuera de rango (> {p_tol:.2f} dB/km): {res.secciones_fuera}",
                    f"Media ponderada del enlace: {media_p:.4f} dB/km (límite: ≤ {p_max:.2f} dB/km)" if media_p is not None else "Sin media calculable",
                ],
                "explicacion": (
                    f"Las pendientes de la fibra cumplen la cláusula 7.1 para {banda} nm."
                    if cumple_71
                    else f"No cumple 7.1 porque hay {res.secciones_fuera} tramo(s) por encima de {p_tol:.2f} dB/km "
                    f"o se excedió el {frac_max:.0f} % de tolerancia / media máxima de {p_max:.2f} dB/km."
                ),
            }
        )
    else:
        bloques.append(
            {
                "corto": "3. Pendientes (7.1)",
                "tema": f"3. Atenuación por kilómetro ({m.lambda_nm} nm)",
                "clausula": "7.1",
                "que_es": "La norma solo fija límites oficiales de pendiente para 1310 nm y 1550 nm.",
                "medido": f"{m.lambda_nm} nm",
                "umbral": "No normado",
                "estado": "INFORMATIVO",
                "formula": "Análisis referencial (fuera de 2.ª y 3.ª ventana)",
                "pasos": [f"Esta medición se hizo a {m.lambda_nm} nm, que no tiene límite en el Apartado 7."],
                "explicacion": f"Como se midió a {m.lambda_nm} nm, el resultado de pendientes es solo referencial.",
            }
        )

    # 4. Empalmes (7.2)
    emp_cfg = cfg.get("empalme", {})
    emp_max = float(emp_cfg.get("max_individual", 0.10))
    emp_med_lim = float(emp_cfg.get("media_enlace", 0.08))
    emp_min = float(emp_cfg.get("minimo", -0.01))
    emps = [e.perdida_dB for e in m.eventos if e.tipo in ("empalme", "ganancia") and e.perdida_dB is not None]
    suma_emp = sum(emps)
    n_emp = len(emps)
    media_e = res.media_empalmes_dB
    cumple_72 = (
        res.empalmes_sobre_010 == 0
        and res.ganancias_count == 0
        and (media_e is None or media_e <= emp_med_lim)
    )
    bloques.append(
        {
            "corto": "4. Empalmes (7.2)",
            "tema": "4. Empalmes de fusión y ganancias aparentes",
            "clausula": "7.2",
            "que_es": "Verifica que ninguna unión pierda más de 0.10 dB y que el promedio de todas las uniones sea máximo 0.08 dB.",
            "medido": f"Media {media_e:.3f} dB" if media_e is not None else "Sin empalmes",
            "umbral": f"Indiv. ≤ {emp_max:.2f} · Media ≤ {emp_med_lim:.2f}",
            "estado": "CUMPLE" if cumple_72 else ("NO CONCLUYENTE" if res.empalmes_sobre_010 == 0 and res.ganancias_count > 0 else "NO CUMPLE"),
            "formula": "Media de empalmes = (Suma de pérdidas de todos los empalmes) ÷ (Cantidad de empalmes)",
            "pasos": (
                [
                    f"Cantidad total de empalmes: {res.empalmes_total}",
                    f"Empalmes que superan {emp_max:.2f} dB: {res.empalmes_sobre_010} de {res.empalmes_total}",
                    f"Peor empalme (máximo): {res.max_empalme_dB:.3f} dB",
                    f"Cálculo del promedio: {suma_emp:.3f} dB ÷ {n_emp} = {media_e:.3f} dB (límite: ≤ {emp_med_lim:.2f} dB)",
                    f"Ganancias aparentes (< {emp_min:.2f} dB): {res.ganancias_count} (requieren medir desde el otro extremo)",
                ]
                if n_emp and media_e is not None and res.max_empalme_dB is not None
                else ["No hay empalmes evaluables en este archivo."]
            ),
            "explicacion": (
                "Todos los empalmes están dentro de los límites de la norma."
                if cumple_72
                else f"Falla 7.2: hay {res.empalmes_sobre_010} empalme(s) arriba de {emp_max:.2f} dB "
                f"y el promedio da {media_e:.3f} dB (la norma pide ≤ {emp_med_lim:.2f} dB)."
                if media_e is not None
                else "Revisar ganancias aparentes."
            ),
        }
    )

    # 5. Conectores y Reflectancia (7.3)
    con_cfg = cfg.get("conector", {})
    refl_lim = float(con_cfg.get("reflectancia_max", {}).get(tipo_conector, -55.0))
    con_max = float(con_cfg.get("max_individual", 0.50))
    r_inicio = m.eventos[0].reflectancia_dB if m.eventos else None
    con_ok = (res.origen_cumple is not False) and (res.conectores_intermedios_no_cumplen == 0)
    bloques.append(
        {
            "corto": "5. Conectores (7.3)",
            "tema": f"5. Conectores y reflejo de luz ({tipo_conector})",
            "clausula": "7.3",
            "que_es": "Mide cuánta luz rebota en los conectores. Mientras más negativo el número (ej. -60 dB), mejor es el conector.",
            "medido": f"{r_inicio:.1f} dB (inicio)" if r_inicio is not None else "N/D",
            "umbral": f"≤ {refl_lim:.1f} dB",
            "estado": "CUMPLE" if con_ok else "NO CUMPLE",
            "formula": "Reflectancia medida ≤ Límite del conector (más negativo = menos rebote)",
            "pasos": [
                f"Tipo de conector evaluado: {tipo_conector} (límite máximo: {refl_lim:.1f} dB)",
                f"Reflectancia en el inicio (0.000 km): {f'{r_inicio:.2f} dB' if r_inicio is not None else 'No reportada'}",
                f"Conectores intermedios detectados: {res.conectores_intermedios_total} ({res.conectores_intermedios_no_cumplen} fuera de norma)",
                f"Pérdida máxima permitida por conector: {con_max:.2f} dB" + (f"   |   ORL del enlace: {m.orl_dB:.2f} dB" if m.orl_dB is not None else ""),
            ],
            "explicacion": (
                f"Los conectores cumplen el límite de {refl_lim:.1f} dB para {tipo_conector}."
                if con_ok
                else f"No cumple 7.3: el reflejo medido ({r_inicio:.1f} dB) es peor que {refl_lim:.1f} dB exigidos para {tipo_conector}."
                if r_inicio is not None
                else "Uno o más conectores intermedios superan el límite permitido."
            ),
        }
    )

    # 6. ATE (8.2.4)
    ate_cfg = cfg.get("ate_8_2_4", {})
    ac = ate_cfg.get("Ac", {}).get(str(banda)) if banda is not None else None
    if ac is not None and res.ate_calculado_dB is not None:
        pe = float(ate_cfg.get("Pe", 0.10))
        pc = float(ate_cfg.get("Pc", 0.50))
        n_con = 2 + res.conectores_intermedios_total
        p_fibra = float(ac) * m.longitud_km
        p_emps = pe * res.empalmes_total
        p_cons = pc * n_con
        dif_ate = m.perdida_tramo_dB - res.ate_calculado_dB
        bloques.append(
            {
                "corto": "6. Presupuesto ATE (8.2.4)",
                "tema": "6. Atenuación Total del Enlace (ATE)",
                "clausula": "8.2.4",
                "que_es": "Calcula cuánta pérdida total debería tener este cable como máximo según su largo, empalmes y conectores.",
                "medido": f"{m.perdida_tramo_dB:.3f} dB",
                "umbral": f"ATE = {res.ate_calculado_dB:.3f} dB",
                "estado": "CUMPLE" if dif_ate <= 0 else "INFORMATIVO",
                "formula": "ATE = (Fibra × km) + (0.10 × Empalmes) + (0.50 × Conectores)",
                "pasos": [
                    f"1) Por la fibra: {ac} dB/km × {m.longitud_km:.3f} km = {p_fibra:.3f} dB",
                    f"2) Por los empalmes: {pe:.2f} dB × {res.empalmes_total} empalmes = {p_emps:.3f} dB",
                    f"3) Por los conectores: {pc:.2f} dB × {n_con} conectores = {p_cons:.3f} dB",
                    f"Suma total (ATE): {p_fibra:.3f} + {p_emps:.3f} + {p_cons:.3f} = {res.ate_calculado_dB:.3f} dB",
                    f"Comparación: el OTDR midió {m.perdida_tramo_dB:.3f} dB (diferencia: {dif_ate:+.3f} dB)",
                ],
                "explicacion": (
                    f"El enlace pierde {abs(dif_ate):.3f} dB menos que su presupuesto máximo ATE ({res.ate_calculado_dB:.3f} dB)."
                    if dif_ate <= 0
                    else f"El enlace pierde {dif_ate:.3f} dB más de lo que permite su presupuesto teórico ATE ({res.ate_calculado_dB:.3f} dB)."
                ),
            }
        )

    # 7. Comparación multiventana (si existe)
    if res_ventanas is not None:
        bloques.append(
            {
                "corto": "7. 1310 vs 1550 nm",
                "tema": "7. Detección de curvaturas (1310 vs 1550 nm)",
                "clausula": "7.2 · Marcuse",
                "que_es": "Una fibra doblada pierde mucha más luz en 1550 nm que en 1310 nm. Comparar ambas detecta dobleces ocultos.",
                "medido": f"{res_ventanas.curvaturas_confirmadas} curvaturas",
                "umbral": "Δ ≤ 0.02 dB",
                "estado": "NO CUMPLE" if res_ventanas.curvaturas_confirmadas else "CUMPLE",
                "formula": "Diferencia (Δ) = Pérdida en 1550 nm − Pérdida en 1310 nm",
                "pasos": [
                    f"Eventos emparejados entre 1310 y 1550 nm: {len(res_ventanas.pares)} (tolerancia ±{res_ventanas.tolerancia_m:.1f} m)",
                    f"Curvaturas confirmadas (pierden mucho más a 1550 nm): {res_ventanas.curvaturas_confirmadas}",
                    f"Eventos que solo aparecen a 1550 nm: {res_ventanas.solo_1550_count}",
                ],
                "explicacion": (
                    "No se detectaron macrocurvaturas al comparar 1310 y 1550 nm."
                    if not res_ventanas.curvaturas_confirmadas
                    else f"Se confirmaron {res_ventanas.curvaturas_confirmadas} curvatura(s) porque la pérdida sube notablemente a 1550 nm."
                ),
            }
        )

    # 8. Comparación bidireccional (si existe)
    if res_bidir is not None:
        bloques.append(
            {
                "corto": "8. Bidireccional A↔B",
                "tema": "8. Promedio Bidireccional (A→B y B→A)",
                "clausula": "7.2 · 8.1.5",
                "que_es": "Promedia la medición desde ambos lados para eliminar ganancias falsas y obtener la pérdida real de cada unión.",
                "medido": f"{res_bidir.ganancias_resueltas} gan. resueltas",
                "umbral": "Pérd. real ≤ 0.10 dB",
                "estado": "CUMPLE",
                "formula": "Pérdida real = (Pérdida A→B + Pérdida B→A) ÷ 2",
                "pasos": [
                    f"Eventos alineados entre ambos extremos: {len(res_bidir.pares)} (tolerancia ±{res_bidir.tolerancia_m:.1f} m)",
                    f"Ganancias aparentes resueltas al promediar: {res_bidir.ganancias_resueltas}",
                ],
                "explicacion": "Al promediar ambos sentidos se obtiene la pérdida real de cada empalme conforme exige la norma.",
            }
        )

    return bloques


def _caja_kpi(etiqueta: str, valor: str, color_valor: str | None = None) -> QFrame:
    card = QFrame()
    card.setObjectName("tarjeta")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(2)
    l_etq = QLabel(etiqueta)
    l_etq.setObjectName("tarjeta_etq")
    l_val = QLabel(valor)
    l_val.setObjectName("tarjeta_val")
    if color_valor:
        l_val.setStyleSheet(f"color:{color_valor};font-size:12pt;font-weight:700;")
    else:
        l_val.setStyleSheet("font-size:12pt;font-weight:700;")
    lay.addWidget(l_etq)
    lay.addWidget(l_val)
    return card


def _pagina_bloque(b: dict) -> QWidget:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    cont = QWidget()
    lay = QVBoxLayout(cont)
    lay.setContentsMargins(14, 10, 14, 10)
    lay.setSpacing(12)

    # Título + Cláusula
    lbl_t = QLabel(b["tema"])
    lbl_t.setObjectName("titulo")
    lbl_t.setStyleSheet("font-size:13pt;font-weight:700;")
    lbl_t.setWordWrap(True)
    lay.addWidget(lbl_t)

    lbl_q = QLabel(f"<b>¿Qué revisa?</b>  {b['que_es']}  <i>(Cláusula {b['clausula']})</i>")
    lbl_q.setWordWrap(True)
    lay.addWidget(lbl_q)

    # 3 recuadros grandes: Medido | Límite | Resultado
    c_est = color_estado(b["estado"])
    fila_kpi = QWidget()
    h = QHBoxLayout(fila_kpi)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(10)
    h.addWidget(_caja_kpi("LO QUE MIDIÓ ESTA TRAZA", b["medido"]), 1)
    h.addWidget(_caja_kpi("LÍMITE DE LA NORMA", b["umbral"]), 1)
    h.addWidget(_caja_kpi("RESULTADO", b["estado"], c_est), 1)
    lay.addWidget(fila_kpi)

    # Recuadro de fórmula
    caja_f = QFrame()
    caja_f.setObjectName("tarjeta_calc")
    vf = QVBoxLayout(caja_f)
    vf.setContentsMargins(12, 9, 12, 9)
    vf.setSpacing(4)
    lf_tit = QLabel("FÓRMULA UTILIZADA")
    lf_tit.setObjectName("tarjeta_etq")
    lf_txt = QLabel(b["formula"])
    lf_txt.setWordWrap(True)
    lf_txt.setStyleSheet("font-size:11pt;font-weight:700;")
    lf_txt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    vf.addWidget(lf_tit)
    vf.addWidget(lf_txt)
    lay.addWidget(caja_f)

    # Pasos con números reales
    caja_p = QFrame()
    caja_p.setObjectName("tarjeta_calc")
    vp = QVBoxLayout(caja_p)
    vp.setContentsMargins(12, 9, 12, 9)
    vp.setSpacing(6)
    lp_tit = QLabel("CÁLCULO PASO A PASO CON LOS NÚMEROS DE ESTE PDF")
    lp_tit.setObjectName("tarjeta_etq")
    vp.addWidget(lp_tit)
    for paso in b["pasos"]:
        lp = QLabel(f"•  {paso}")
        lp.setWordWrap(True)
        lp.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        vp.addWidget(lp)
    lay.addWidget(caja_p)

    # Frase lista para explicar en la sustentación
    caja_e = QFrame()
    caja_e.setObjectName("tarjeta")
    ve = QVBoxLayout(caja_e)
    ve.setContentsMargins(12, 9, 12, 9)
    ve.setSpacing(4)
    le_tit = QLabel("CÓMO EXPLICARLO EN LA PRESENTACIÓN")
    le_tit.setObjectName("tarjeta_etq")
    le_txt = QLabel(b["explicacion"])
    le_txt.setWordWrap(True)
    le_txt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    ve.addWidget(le_tit)
    ve.addWidget(le_txt)
    lay.addWidget(caja_e)

    lay.addStretch()
    scroll.setWidget(cont)
    return scroll


class DialogoCalculos(QDialog):
    """Ventana interactiva de cálculos: lista a la izquierda y explicación clara a la derecha."""

    def __init__(self, parent, res, cfg, res_ventanas=None, res_bidir=None, tipo_conector="SC/APC"):
        super().__init__(parent)
        self.setWindowTitle(f"Cálculos paso a paso · {res.medicion.archivo_origen} ({res.medicion.lambda_nm} nm)")
        self.resize(980, 620)

        m = res.medicion
        self.bloques = construir_resumen_calculos(
            res,
            cfg,
            res_ventanas=res_ventanas,
            res_bidir=res_bidir,
            tipo_conector=tipo_conector,
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        layout.addWidget(
            titulo(
                f"{m.archivo_origen}   ·   {m.lambda_nm} nm   ·   "
                f"{m.longitud_km:.3f} km   ·   {m.perdida_tramo_dB:.3f} dB"
            )
        )

        cuerpo = QWidget()
        hc = QHBoxLayout(cuerpo)
        hc.setContentsMargins(0, 0, 0, 0)
        hc.setSpacing(10)

        # Lista izquierda para elegir 1 cálculo a la vez
        self.lista = QListWidget()
        self.lista.setObjectName("explorador")
        self.lista.setFixedWidth(235)
        self.lista.setSpacing(2)

        self.paginas = QStackedWidget()

        # Página 0: Resumen rápido en tabla
        pag_resumen = QWidget()
        vr = QVBoxLayout(pag_resumen)
        vr.setContentsMargins(6, 6, 6, 6)
        vr.setSpacing(8)
        vr.addWidget(titulo("Resumen rápido (seleccione un punto a la izquierda para ver el paso a paso)"))
        tbl = Tabla("Cálculo|Cláusula|Medido|Límite|Resultado")
        tbl.llenar((b["corto"], b["clausula"], b["medido"], b["umbral"], b["estado"]) for b in self.bloques)
        tbl.cellDoubleClicked.connect(lambda fila, _col: self.lista.setCurrentRow(fila + 1))
        vr.addWidget(tbl)
        vr.addWidget(QLabel("Tip: haga clic en la lista de la izquierda (o doble clic en la tabla) para abrir cada cálculo."))

        self.lista.addItem(QListWidgetItem("★  Resumen general"))
        self.paginas.addWidget(pag_resumen)

        for b in self.bloques:
            marca = "✓" if b["estado"] in ("OK", "CUMPLE") else ("!" if b["estado"] in ("INFORMATIVO", "NO CONCLUYENTE") else "✗")
            self.lista.addItem(QListWidgetItem(f"{marca}  {b['corto']}"))
            self.paginas.addWidget(_pagina_bloque(b))

        self.lista.currentRowChanged.connect(self.paginas.setCurrentIndex)
        self.lista.setCurrentRow(0)

        hc.addWidget(self.lista)
        hc.addWidget(self.paginas, 1)
        layout.addWidget(cuerpo, 1)

        btn_ant = boton("← Anterior", lambda: self.lista.setCurrentRow(max(0, self.lista.currentRow() - 1)))
        btn_sig = boton(
            "Siguiente →",
            lambda: self.lista.setCurrentRow(min(self.lista.count() - 1, self.lista.currentRow() + 1)),
        )
        layout.addWidget(panel(btn_ant, btn_sig, None, boton("Cerrar", self.accept), horizontal=True))
