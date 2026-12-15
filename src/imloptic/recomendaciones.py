"""Motor determinista de recomendaciones correctivas y preventivas (Norma Ed. 6)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from imloptic.modelo import (
    ResultadoBidireccional,
    ResultadoEvaluacion,
    ResultadoVentanas,
)
from imloptic.normalizacion import distancia_fisica_km

ORDEN_PRIORIDAD = {
    "CRÍTICA": 0,
    "ALTA": 1,
    "MEDIA": 2,
    "PREVENTIVA": 3,
}


@dataclass
class Recomendacion:
    prioridad: str  # CRÍTICA | ALTA | MEDIA | PREVENTIVA
    codigo: str
    clausula: str
    elemento: str
    pos_km: Optional[float]
    problema: str
    accion: str
    ahorro_estimado_dB: Optional[float] = None


@dataclass
class ResumenRecomendaciones:
    recomendaciones: list[Recomendacion] = field(default_factory=list)
    criticas: int = 0
    altas: int = 0
    medias: int = 0
    preventivas: int = 0
    ahorro_total_estimado_dB: float = 0.0
    resumen_ejecutivo: str = ""


def _fmt_pos(pos_km: Optional[float], factor_helicoidal_pct: float = 0.0) -> str:
    if pos_km is None:
        return "Enlace completo"
    if factor_helicoidal_pct > 0:
        fis = distancia_fisica_km(pos_km, factor_helicoidal_pct)
        return f"{pos_km:.3f} km ópt. ({fis:.3f} km fís.)"
    return f"{pos_km:.3f} km"


def generar_recomendaciones(
    resultado: ResultadoEvaluacion,
    cfg: dict | None = None,
    res_ventanas: Optional[ResultadoVentanas] = None,
    res_bidir: Optional[ResultadoBidireccional] = None,
    factor_helicoidal_pct: float = 0.0,
) -> ResumenRecomendaciones:
    """
    Genera recomendaciones técnicas priorizadas sobre cómo corregir cada criterio,
    evento o sección que no cumple la Norma Ed. 6 (o que requiere verificación).
    """
    med = resultado.medicion
    recs: list[Recomendacion] = []
    codigos_globales = {o.codigo for o in resultado.observaciones}

    emp_cfg = (cfg or {}).get("empalme", {})
    con_cfg = (cfg or {}).get("conector", {})
    max_emp = float(emp_cfg.get("max_individual", 0.10))
    media_emp_lim = float(emp_cfg.get("media_enlace", 0.08))
    exc_emp = float(emp_cfg.get("excepcional_8_1_3", 0.25))
    max_con = float(con_cfg.get("max_individual", 0.50))

    # 1. Integridad del cierre de pérdidas (prioridad crítica antes de intervenir)
    if med.validacion_cierre and not med.validacion_cierre.valido:
        recs.append(
            Recomendacion(
                prioridad="CRÍTICA",
                codigo="REC-CIERRE",
                clausula="Integridad",
                elemento="Tabla de eventos",
                pos_km=None,
                problema=(
                    f"Descuadre de cierre de {med.validacion_cierre.diferencia_dB:+.3f} dB "
                    f"(suma {med.validacion_cierre.total_calculado_dB:.3f} vs tramo {med.validacion_cierre.perdida_tramo_dB:.3f} dB)."
                ),
                accion=(
                    "Verificar la tabla extraída antes de abrir cajas en campo: revise el archivo .sor original "
                    "o corrija los valores mediante la pestaña Captura Manual (R8)."
                ),
            )
        )

    # 2. Eventos no conformes o no concluyentes
    ahorro_eventos = 0.0
    for ev in med.eventos:
        cods = {o.codigo for o in ev.observaciones}
        pos_txt = _fmt_pos(ev.pos_km, factor_helicoidal_pct)

        if "OBS-G01" in cods:
            recs.append(
                Recomendacion(
                    prioridad="MEDIA",
                    codigo="REC-GHOST",
                    clausula="8.1.2, IEC 61746-1",
                    elemento=f"Evento #{ev.n} ({ev.tipo})",
                    pos_km=ev.pos_km,
                    problema=f"Posible evento fantasma (eco Fresnel) en {pos_txt} con R={ev.reflectancia_dB:.1f} dB.",
                    accion=(
                        "No intervenir todavía en este punto: limpie el conector reflector previo de alta "
                        "reflectancia y repita la traza cambiando el alcance o el IOR para confirmar si desaparece."
                    ),
                )
            )

        if "OBS-D01" in cods:
            recs.append(
                Recomendacion(
                    prioridad="MEDIA",
                    codigo="REC-ADZ",
                    clausula="8.1.2, IEC 61746-1",
                    elemento=f"Evento #{ev.n} ({ev.tipo})",
                    pos_km=ev.pos_km,
                    problema=f"Evento en {pos_txt} dentro de la zona muerta de atenuación (ADZ) del reflector anterior.",
                    accion=(
                        "Reducir el ancho de pulso y limpiar el conector reflector previo para sacar este evento "
                        "de la saturación del detector y obtener una pérdida real confiable."
                    ),
                )
            )

        if ev.tipo == "fin_alcance":
            recs.append(
                Recomendacion(
                    prioridad="ALTA",
                    codigo="REC-ALCANCE",
                    clausula="8.1.5",
                    elemento=f"Fin de alcance #{ev.n}",
                    pos_km=ev.pos_km,
                    problema=f"Traza truncada en {ev.pos_km:.3f} km (alcance {med.alcance_km:.1f} km): falta el extremo.",
                    accion=(
                        f"Repetir la medición configurando un alcance mínimo de {max(med.alcance_km * 2, med.longitud_km * 2):.0f} km "
                        "(al menos 2× la longitud total del enlace) conforme al apartado 8.1.5."
                    ),
                )
            )
            continue

        if ev.estado not in ("NO CUMPLE", "NO CONCLUYENTE"):
            continue

        # Empalmes
        if ev.tipo in ("empalme", "ganancia"):
            p = ev.perdida_dB
            if "OBS-E07" in cods:
                recs.append(
                    Recomendacion(
                        prioridad="ALTA",
                        codigo="REC-EMP-REFL",
                        clausula="7.2",
                        elemento=f"Empalme #{ev.n}",
                        pos_km=ev.pos_km,
                        problema=f"Empalme con reflexión ({ev.reflectancia_dB:.2f} dB) en {pos_txt}; prohibido en fusión.",
                        accion=(
                            "Confirmar en planta si existe un empalme mecánico, conector oculto o microfractura. "
                            "Si es conector real, reclasificarlo en la tabla; si es empalme, sustituirlo por fusión limpia."
                        ),
                        ahorro_estimado_dB=max(0.0, (p - 0.05)) if (p is not None and p > 0.05) else None,
                    )
                )
            elif "OBS-E05" in cods:
                recs.append(
                    Recomendacion(
                        prioridad="MEDIA",
                        codigo="REC-GANANCIA",
                        clausula="7.2, 8.1.5",
                        elemento=f"Evento #{ev.n} (ganancia)",
                        pos_km=ev.pos_km,
                        problema=f"Ganancia aparente ({p:.3f} dB) en {pos_txt} por diferencia de retrodispersión (MFD).",
                        accion=(
                            "Ejecutar medición en sentido inverso (B→A) a la misma longitud de onda y cargar ambos archivos "
                            "con «Par A↔B» para calcular la pérdida real promedio (A→B + B→A)/2."
                        ),
                    )
                )
            elif "OBS-E06" in cods:
                recs.append(
                    Recomendacion(
                        prioridad="ALTA",
                        codigo="REC-BIDIR-NEG",
                        clausula="7.2",
                        elemento=f"Empalme #{ev.n}",
                        pos_km=ev.pos_km,
                        problema=f"Media bidireccional negativa ({p:.3f} dB < −0,01 dB) en {pos_txt}.",
                        accion=(
                            "Verificar limpieza de conectores de prueba, coincidencia de IOR y longitud de onda entre ambos "
                            "sentidos y reubicar marcadores LSA antes de repetir el par bidireccional."
                        ),
                    )
                )
            elif p is not None and p > max_emp:
                ahorro = round(max(0.0, p - 0.05), 3)
                ahorro_eventos += ahorro
                if p > 2.0:
                    prio = "CRÍTICA"
                    accion = (
                        f"Intervención obligatoria en campo en {pos_txt}: inspeccionar cierre/ducto por fibra pellizcada, "
                        "macrocurvatura cerrada o daño mecánico; liberar tensión, restaurar radio ≥ 30 mm y rehacer fusión."
                    )
                elif p > 0.50:
                    prio = "ALTA"
                    accion = (
                        f"Abrir caja en {pos_txt}: verificar radio de curvatura en bandeja (≥ 30 mm) y comparar 1310 vs 1550 nm "
                        "para descartar doblez. Si no es curvatura, cortar (< 0,5°), limpiar con IPA y reempalmar."
                    )
                elif p > exc_emp:
                    prio = "ALTA"
                    accion = (
                        f"Rehacer fusión en {pos_txt}: supera el límite excepcional (0,25 dB). Limpiar fibra y ranuras en V, "
                        "comprobar ángulo de corte, calibrar arco/electrodos de la fusionadora y verificar pérdida ≤ 0,05 dB."
                    )
                else:
                    prio = "MEDIA"
                    accion = (
                        f"Primero validar en sentido inverso (A↔B) para descartar desajuste MFD. Si la pérdida real en {pos_txt} "
                        "sigue > 0,10 dB, reempalmar (o documentar justificación excepcional 8.1.3 al ser ≤ 0,25 dB)."
                    )
                recs.append(
                    Recomendacion(
                        prioridad=prio,
                        codigo="REC-EMP",
                        clausula=ev.clausula or "7.2",
                        elemento=f"Empalme #{ev.n}",
                        pos_km=ev.pos_km,
                        problema=f"Pérdida de {p:.3f} dB en {pos_txt} (excede {max_emp:.2f} dB en +{p - max_emp:.3f} dB).",
                        accion=accion,
                        ahorro_estimado_dB=ahorro,
                    )
                )

        # Conectores (incluye inicio si refleja fuera de norma)
        elif ev.tipo in ("conector", "inicio"):
            p = ev.perdida_dB
            r = ev.reflectancia_dB
            ahorro = round(max(0.0, p - 0.25), 3) if (p is not None and p > max_con) else None
            if ahorro:
                ahorro_eventos += ahorro
            if "OBS-C03" in cods:
                recs.append(
                    Recomendacion(
                        prioridad="CRÍTICA",
                        codigo="REC-CON-REFL-CRIT",
                        clausula="7.3",
                        elemento=f"Conector #{ev.n}",
                        pos_km=ev.pos_km,
                        problema=f"Reflectancia crítica ({r:.2f} dB > −35 dB) en {pos_txt}; riesgo para transmisores.",
                        accion=(
                            "Desconectar de inmediato e inspeccionar férula con microscopio (IEC 61300-3-35). "
                            "Verificar que no exista cruce APC (verde) con UPC (azul), limpiar férula/adaptador o reemplazar pigtail."
                        ),
                        ahorro_estimado_dB=ahorro,
                    )
                )
            else:
                detalles = []
                if p is not None and p > max_con:
                    detalles.append(f"pérdida {p:.3f} dB (> {max_con:.2f} dB)")
                if r is not None and "OBS-C02" in cods:
                    detalles.append(f"reflectancia {r:.2f} dB fuera de umbral")
                recs.append(
                    Recomendacion(
                        prioridad="ALTA",
                        codigo="REC-CON",
                        clausula="7.3",
                        elemento=f"Conector #{ev.n}" if ev.tipo == "conector" else "Conector de origen (#1)",
                        pos_km=ev.pos_km,
                        problema=f"Conector en {pos_txt} con " + " y ".join(detalles or ["parámetro fuera de norma"]) + ".",
                        accion=(
                            "Inspeccionar cara óptica con microscopio, aplicar limpieza en seco (one-click/casete) y húmeda "
                            "con alcohol isopropílico, limpiar manguito del adaptador y reacoplar. Si persiste, cambiar pigtail."
                        ),
                        ahorro_estimado_dB=ahorro,
                    )
                )

    # 3. Media de empalmes fuera de norma (simulación cuantitativa de mejora)
    if "OBS-L01" in codigos_globales and resultado.media_empalmes_dB is not None:
        emp_eval = sorted(
            [e for e in med.eventos if e.tipo in ("empalme", "ganancia") and e.perdida_dB is not None],
            key=lambda e: e.perdida_dB,
            reverse=True,
        )
        n_emp = len(emp_eval)
        if n_emp > 0:
            suma = sum(e.perdida_dB for e in emp_eval)
            objetivos = []
            suma_sim = suma
            for e in emp_eval:
                if suma_sim / n_emp <= media_emp_lim:
                    break
                if e.perdida_dB > 0.05:
                    suma_sim -= (e.perdida_dB - 0.05)
                    objetivos.append(f"#{e.n} ({e.pos_km:.3f} km: {e.perdida_dB:.3f} dB)")
            nueva_media = suma_sim / n_emp
            lista_txt = ", ".join(objetivos[:4]) + ("…" if len(objetivos) > 4 else "")
            recs.append(
                Recomendacion(
                    prioridad="ALTA",
                    codigo="REC-MEDIA-EMP",
                    clausula="7.2",
                    elemento=f"Media de empalmes ({n_emp})",
                    pos_km=None,
                    problema=f"Media de empalmes {resultado.media_empalmes_dB:.3f} dB supera el límite de {media_emp_lim:.2f} dB.",
                    accion=(
                        f"Priorizar el reempalme de los {len(objetivos)} peores puntos ({lista_txt}) "
                        f"a ≤ 0,05 dB: la media estimada bajaría a {nueva_media:.3f} dB."
                        if objetivos
                        else "Reempalmar los eventos de mayor atenuación hasta llevar el promedio del enlace por debajo de 0,08 dB."
                    ),
                )
            )

    # 4. Secciones con pendiente no conforme o contaminación LSA
    secciones_malas = []
    for sec in med.secciones:
        cods_s = {o.codigo for o in sec.observaciones}
        tramo = f"{sec.inicio_km:.3f}–{sec.fin_km:.3f} km"
        if "OBS-S05" in cods_s:
            recs.append(
                Recomendacion(
                    prioridad="MEDIA",
                    codigo="REC-LSA",
                    clausula="7.1, 8.1.2",
                    elemento=f"Sección {tramo}",
                    pos_km=sec.inicio_km,
                    problema=(
                        f"Contaminación LSA: equipo reporta {sec.pendiente_dB_km:.3f} dB/km vs "
                        f"{sec.pendiente_por_niveles_dB_km:.3f} dB/km por niveles."
                    ),
                    accion=(
                        "Reubicar manualmente los cursores LSA en el OTDR dentro de la zona lineal libre de eventos "
                        "vecinos y volver a guardar la traza."
                    ),
                )
            )
        if sec.estado == "NO CUMPLE":
            secciones_malas.append(sec)
            if "OBS-S02" in cods_s:
                recs.append(
                    Recomendacion(
                        prioridad="CRÍTICA" if sec.pendiente_dB_km > 0.60 else "ALTA",
                        codigo="REC-SEC",
                        clausula="7.1",
                        elemento=f"Sección {tramo}",
                        pos_km=sec.inicio_km,
                        problema=f"Pendiente excesiva de {sec.pendiente_dB_km:.3f} dB/km en tramo de {sec.longitud_km:.2f} km.",
                        accion=(
                            "Primero remedir con pulso más corto (≤ 100 ns) para descartar un empalme/curvatura oculto "
                            "dentro del tramo. Si la pendiente sigue elevada, inspeccionar tensión mecánica, microcurvaturas "
                            "en canalización/mufas o degradación de la fibra."
                        ),
                    )
                )

    if "OBS-S03" in codigos_globales:
        peores_sec = sorted(
            [s for s in med.secciones if s.estado in ("NO CUMPLE", "CUMPLE (tolerancia)")],
            key=lambda s: s.pendiente_dB_km,
            reverse=True,
        )[:3]
        tramos_txt = ", ".join(f"{s.inicio_km:.2f}–{s.fin_km:.2f} km ({s.pendiente_dB_km:.3f} dB/km)" for s in peores_sec)
        recs.append(
            Recomendacion(
                prioridad="ALTA",
                codigo="REC-SEC-TOL",
                clausula="7.1",
                elemento="Pendiente global de fibra",
                pos_km=peores_sec[0].inicio_km if peores_sec else None,
                problema="Se excede el 10 % de secciones en tolerancia o la media ponderada iguala/supera el límite.",
                accion=(
                    f"Revisar con pulso reducido las secciones de mayor pendiente ({tramos_txt}) para detectar "
                    "eventos no resueltos o tensiones localizadas y reducir la atenuación media ponderada."
                    if tramos_txt
                    else "Auditar las secciones en tolerancia con pulso más corto para aislar pérdidas localizadas."
                ),
            )
        )

    # 5. Diagnóstico multiventana (curvaturas confirmadas 1310 vs 1550 nm)
    if res_ventanas:
        for par in res_ventanas.pares:
            if par.es_no_conforme or par.radio_estimado_mm:
                pos = par.pos_1550_km if par.pos_1550_km is not None else par.pos_1310_km
                radio_txt = f" (radio Marcuse ≈ {par.radio_estimado_mm})" if par.radio_estimado_mm else ""
                delta_txt = f"Δ={par.diferencia_dB:+.3f} dB" if par.diferencia_dB is not None else "solo visible en 1550 nm"
                recs.append(
                    Recomendacion(
                        prioridad="ALTA",
                        codigo="REC-CURV-MV",
                        clausula="7.2",
                        elemento="Curvatura 1310/1550",
                        pos_km=pos,
                        problema=f"Macrocurvatura confirmada en {_fmt_pos(pos, factor_helicoidal_pct)}: {delta_txt}{radio_txt}.",
                        accion=(
                            "Abrir la bandeja o caja de empalme en esa abscisa, liberar bridas apretadas y reacomodar la "
                            "reserva respetando radio mínimo ≥ 30 mm (G.652). Re-medir 1310 y 1550 nm hasta lograr Δ ≤ 0,02 dB."
                        ),
                    )
                )

    # 6. Diagnóstico bidireccional A<->B
    if res_bidir:
        for par in res_bidir.pares:
            if par.estado == "NO CUMPLE":
                pos = par.pos_ab_km if par.pos_ab_km is not None else par.pos_ba_reflejada_km
                mfd_txt = f" (ΔMFD ≈ {par.delta_mfd_pct:.1f} %)" if par.delta_mfd_pct is not None else ""
                recs.append(
                    Recomendacion(
                        prioridad="ALTA",
                        codigo="REC-BIDIR",
                        clausula="7.2",
                        elemento=f"Bidireccional ({par.tipo})",
                        pos_km=pos,
                        problema=(
                            f"Pérdida real bidireccional {par.perdida_real_dB:.3f} dB fuera de norma en "
                            f"{_fmt_pos(pos, factor_helicoidal_pct)}{mfd_txt}."
                            if par.perdida_real_dB is not None
                            else f"No conformidad bidireccional en {_fmt_pos(pos, factor_helicoidal_pct)}."
                        ),
                        accion=(
                            "Rehacer el empalme verificando compatibilidad de tipos de fibra (G.652D vs G.655/G.657) "
                            "y programa de fusión adecuado para compensar desajuste de diámetro de campo modal (MFD)."
                            if (par.delta_mfd_pct or 0) >= 5.0
                            else "Rehacer el empalme en campo: la media bidireccional confirma pérdida real alta (no artefacto de retrodispersión)."
                        ),
                    )
                )

    # 7. Presupuesto óptico ATE, PMD, pulso, bobinas, calibración, sentido único
    if "OBS-L07" in codigos_globales and resultado.ate_calculado_dB is not None:
        dif_ate = med.perdida_tramo_dB - resultado.ate_calculado_dB
        nota_ahorro = (
            f" Corrigiendo los eventos críticos listados se estima recuperar ≈ {ahorro_eventos:.2f} dB."
            if ahorro_eventos > 0
            else ""
        )
        recs.append(
            Recomendacion(
                prioridad="ALTA",
                codigo="REC-ATE",
                clausula="8.2.4",
                elemento="Presupuesto ATE",
                pos_km=None,
                problema=f"Pérdida medida ({med.perdida_tramo_dB:.3f} dB) supera ATE ({resultado.ate_calculado_dB:.3f} dB) en +{dif_ate:.3f} dB.",
                accion=(
                    "Atacar primero los empalmes/conectores no conformes y secciones con mayor pendiente para regresar "
                    f"el enlace dentro del margen de presupuesto óptico.{nota_ahorro}"
                ),
            )
        )

    if "OBS-L13" in codigos_globales:
        recs.append(
            Recomendacion(
                prioridad="ALTA",
                codigo="REC-PMD",
                clausula="7.4",
                elemento="Dispersión PMD",
                pos_km=None,
                problema="PMD excede el límite máximo de 0,5 ps/√km para fibra instalada.",
                accion=(
                    "Inspeccionar esfuerzos mecánicos/aplastamientos en el tendido o migrar el circuito de alta "
                    "velocidad a un hilo de reserva con PMD conforme."
                ),
            )
        )

    if "OBS-L05" in codigos_globales:
        recs.append(
            Recomendacion(
                prioridad="MEDIA",
                codigo="REC-PULSO",
                clausula="8.1.5",
                elemento="Configuración OTDR",
                pos_km=None,
                problema=f"Ancho de pulso ({med.pulso_ns:.0f} ns) excede el máximo normativo para {med.longitud_km:.2f} km.",
                accion=(
                    "Repetir la medición usando un pulso dentro de la tabla 8.1.5 (≤ 100 ns hasta 10 km, ≤ 300 ns hasta 40 km, "
                    "≤ 1000 ns sobre 40 km) para mejorar la resolución y evitar eventos ocultos."
                ),
            )
        )

    if "OBS-L09" in codigos_globales or "OBS-L10" in codigos_globales:
        recs.append(
            Recomendacion(
                prioridad="MEDIA",
                codigo="REC-CALIB",
                clausula="10, 12.1",
                elemento="Trazabilidad OTDR",
                pos_km=None,
                problema="Calibración vencida (> 1 año) o fecha del equipo inválida/ambigua.",
                accion=(
                    "Sincronizar el reloj interno del OTDR y asegurar certificado de calibración vigente (< 12 meses) "
                    "antes de emitir actas definitivas de aceptación."
                ),
            )
        )

    if "OBS-L04" in codigos_globales or "OBS-L03" in codigos_globales:
        faltan = []
        if "OBS-L04" in codigos_globales:
            faltan.append("bobina de lanzamiento (≥ 1000 m)")
        if "OBS-L03" in codigos_globales:
            faltan.append("bobina de recepción (≥ 1000 m)")
        recs.append(
            Recomendacion(
                prioridad="PREVENTIVA",
                codigo="REC-BOBINAS",
                clausula="8.1.2, 8.1.4",
                elemento="Montaje de medida",
                pos_km=0.0 if "OBS-L04" in codigos_globales else med.longitud_km,
                problema=f"Falta {' y '.join(faltan)} para evaluar conectores de extremo.",
                accion=(
                    f"Intercalar {' y '.join(faltan)} en la próxima campaña de medidas y declararla en el Inspector "
                    "de propiedades para auditar completamente los conectores extremos."
                ),
            )
        )

    if "OBS-L11" in codigos_globales and res_bidir is None:
        recs.append(
            Recomendacion(
                prioridad="PREVENTIVA",
                codigo="REC-UNIDIR",
                clausula="7.2, 7.3",
                elemento="Veredicto preliminar",
                pos_km=None,
                problema="Evaluación realizada en un solo sentido; el veredicto es preliminar.",
                accion=(
                    "Cargar también la medición en sentido opuesto mediante «Archivo → Par A↔B» para eliminar "
                    "errores de retrodispersión y emitir el dictamen definitivo."
                ),
            )
        )

    # Ordenar por severidad y posición
    recs.sort(key=lambda r: (ORDEN_PRIORIDAD.get(r.prioridad, 9), r.pos_km if r.pos_km is not None else 999999.0))

    criticas = sum(1 for r in recs if r.prioridad == "CRÍTICA")
    altas = sum(1 for r in recs if r.prioridad == "ALTA")
    medias = sum(1 for r in recs if r.prioridad == "MEDIA")
    preventivas = sum(1 for r in recs if r.prioridad == "PREVENTIVA")
    correctivas = criticas + altas + medias

    if correctivas == 0:
        if preventivas:
            resumen = (
                f"Enlace conforme · Sin fallas obligatorias "
                f"({preventivas} mejora{'s' if preventivas != 1 else ''} metodológica{'s' if preventivas != 1 else ''} sugerida{'s' if preventivas != 1 else ''})."
            )
        else:
            resumen = "Enlace conforme · No se requieren acciones correctivas."
    else:
        partes = []
        if criticas:
            partes.append(f"{criticas} crítica{'s' if criticas != 1 else ''}")
        if altas:
            partes.append(f"{altas} alta{'s' if altas != 1 else ''}")
        if medias:
            partes.append(f"{medias} media{'s' if medias != 1 else ''}")
        if preventivas:
            partes.append(f"{preventivas} preventiva{'s' if preventivas != 1 else ''}")
        ahorro_txt = f" · Recuperación estimada ≈ {ahorro_eventos:.2f} dB" if ahorro_eventos > 0.01 else ""
        resumen = f"{len(recs)} recomendaciones ({', '.join(partes)}){ahorro_txt}"

    return ResumenRecomendaciones(
        recomendaciones=recs,
        criticas=criticas,
        altas=altas,
        medias=medias,
        preventivas=preventivas,
        ahorro_total_estimado_dB=round(ahorro_eventos, 3),
        resumen_ejecutivo=resumen,
    )
