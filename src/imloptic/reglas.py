from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Optional

from imloptic.modelo import (
    CriterioResumen,
    HallazgoIntegridad,
    Medicion,
    Observacion,
    ResultadoEvaluacion,
)
from imloptic.normalizacion import adz_estimada_km, delta_z_km, distancia_fisica_km
from imloptic.observaciones import CatalogoObservaciones


def cargar_configuracion(ruta_json: str | None = None) -> dict:
    if ruta_json is None:
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        ruta_json = os.path.join(base, "config", "umbrales_norma.json")
    with open(ruta_json, "r", encoding="utf-8") as f:
        return json.load(f)


def _resolver_ventana(lambda_nm: int, cfg: dict) -> tuple[Optional[str], Optional[float], Optional[float]]:
    for clave, params in cfg.get("ventanas", {}).items():
        nominal = int(clave)
        tol = params.get("tolerancia_nm", 35)
        if abs(lambda_nm - nominal) <= tol:
            return clave, params["pendiente_max"], params["pendiente_tolerada"]
    return None, None, None


def _pulso_max_permitido_ns(longitud_km: float, lambda_nm: int, cfg: dict) -> float:
    if longitud_km > 60.0 and abs(lambda_nm - 1310) <= 35:
        return 3000.0
    for regla in sorted(cfg.get("pulso_max_ns", []), key=lambda r: r["desde_km"], reverse=True):
        if longitud_km >= regla["desde_km"]:
            return float(regla["max"])
    return 100.0


def _parsear_fecha(fecha_str: str) -> Optional[datetime]:
    s = (fecha_str or "").strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.split("(")[0].strip(), fmt)
        except ValueError:
            continue
    return None


def _generar_nombre_reporte(med: Medicion) -> str:
    orig = re.sub(r"[^A-Za-z0-9]", "", med.origen or "ORIG")[:8] or "ORIG"
    ext = re.sub(r"[^A-Za-z0-9]", "", med.extremo or "EXT")[:8] or "EXT"
    fib = re.sub(r"[^A-Za-z0-9]", "", med.fibra or "F1")[:8] or "F1"
    if abs(med.lambda_nm - 1310) <= 35:
        vent = "3"
    elif abs(med.lambda_nm - 1550) <= 35:
        vent = "5"
    else:
        vent = str(med.lambda_nm)
    sent = med.sentido if med.sentido in ("OE", "EO") else "OE"
    return f"{orig}_{ext}_{fib}_{vent}_{sent}"


def _detectar_ghost_fresnel(
    ev: Evento,
    previos: list[Evento],
    dz_km: float,
    umbral_refl_origen_dB: float = -40.0,
    max_perdida_ghost_dB: float = 0.05,
) -> Optional[str]:
    """
    Detecta de forma determinista un posible evento fantasma (eco Fresnel)
    exigiendo tres firmas simultáneas:
      1) Evento candidato reflexivo con pérdida neta cercana a 0 dB (|L| <= 0,05 dB).
      2) Al menos un reflector previo fuerte (reflectancia > -40 dB).
      3) Posición coincidente con múltiplo entero (2*z_i, 3*z_i) o rebote cruzado
         z_j + (z_j - z_i) dentro de tolerancia espacial ligada a delta_z.
    """
    if ev.reflectancia_dB is None:
        return None
    if ev.perdida_dB is not None and abs(ev.perdida_dB) > max_perdida_ghost_dB:
        return None

    tol_km = max(0.030, 1.5 * dz_km)
    fuertes = [
        p
        for p in previos
        if p.pos_km > 0.05
        and p.reflectancia_dB is not None
        and p.reflectancia_dB > umbral_refl_origen_dB
    ]
    if not fuertes:
        return None

    for p in fuertes:
        for k in (2, 3):
            if abs(ev.pos_km - k * p.pos_km) <= tol_km:
                return f"{k} × {p.pos_km:.3f} km"

    for i in range(len(fuertes)):
        for j in range(i + 1, len(fuertes)):
            zi, zj = fuertes[i].pos_km, fuertes[j].pos_km
            if (zj - zi) <= 0.05:
                continue
            z_eco = zj + (zj - zi)
            if abs(ev.pos_km - z_eco) <= tol_km:
                return f"{zj:.3f} + ({zj:.3f} − {zi:.3f}) km"

    return None


def evaluar_medicion(
    med: Medicion,
    cfg: dict | None = None,
    catalogo: CatalogoObservaciones | None = None,
    tipo_conector: str = "SC/APC",
    pendiente_usuario_dB_km: Optional[float] = None,
    pendiente_tolerada_usuario_dB_km: Optional[float] = None,
    bobina_lanzamiento_m: float = 0.0,
    bobina_recepcion_m: float = 0.0,
    num_repartidores: int = 1,
    pmd_ps_raiz_km: Optional[float] = None,
    es_bidireccional: bool = False,
    unidir_autorizada: Optional[bool] = None,
    factor_helicoidal_pct: Optional[float] = None,
) -> ResultadoEvaluacion:
    if cfg is None:
        cfg = cargar_configuracion()
    if catalogo is None:
        catalogo = CatalogoObservaciones()
    if unidir_autorizada is None:
        unidir_autorizada = bool(cfg.get("medicion_unidireccional_autorizada", False))
    if factor_helicoidal_pct is None:
        factor_helicoidal_pct = float(cfg.get("factor_helicoidal_por_defecto", 0.0))

    obs_globales: list[Observacion] = []
    hallazgos: list[HallazgoIntegridad] = []
    criterios: list[CriterioResumen] = []

    dz_km = delta_z_km(med.pulso_ns, med.ior)
    l_min_sec = max(float(cfg.get("longitud_min_seccion_km", 0.2)), 2.0 * dz_km)

    clave_vent, lim_pend, tol_pend = _resolver_ventana(med.lambda_nm, cfg)
    es_referencial = clave_vent is None
    if es_referencial:
        lim_pend = pendiente_usuario_dB_km
        tol_pend = pendiente_tolerada_usuario_dB_km or (
            round(pendiente_usuario_dB_km * 1.35, 3) if pendiente_usuario_dB_km is not None else None
        )
        obs_globales.append(
            catalogo.crear(
                "OBS-L06",
                lambda_=med.lambda_nm,
                val=f"{lim_pend:.3f}" if lim_pend is not None else "N/D",
                **{"lambda": med.lambda_nm},
            )
        )

    secciones_eval = []
    secciones_cortas = 0
    for sec in med.secciones:
        sec.observaciones = []
        if sec.pendiente_por_niveles_dB_km is not None:
            if abs(sec.pendiente_dB_km - sec.pendiente_por_niveles_dB_km) > 0.05:
                o_s05 = catalogo.crear(
                    "OBS-S05",
                    pos_km=sec.inicio_km,
                    ini=f"{sec.inicio_km:.3f}",
                    fin=f"{sec.fin_km:.3f}",
                    val=f"{sec.pendiente_dB_km:.3f}",
                    val2=f"{sec.pendiente_por_niveles_dB_km:.3f}",
                )
                sec.observaciones.append(o_s05)
                obs_globales.append(o_s05)
                hallazgos.append(
                    HallazgoIntegridad(
                        "LSA-CONTAM",
                        "Contaminación LSA en sección",
                        o_s05.texto,
                        "7.1, 8.1.2",
                    )
                )

        if sec.longitud_km < l_min_sec:
            secciones_cortas += 1
            sec.estado = "NO EVALUABLE"
            sec.clausula = "8.1.2"
            o_s04 = catalogo.crear(
                "OBS-S04",
                pos_km=sec.inicio_km,
                ini=f"{sec.inicio_km:.3f}",
                fin=f"{sec.fin_km:.3f}",
                long=f"{sec.longitud_km * 1000:.0f}",
                val=f"{sec.pendiente_dB_km:.3f}",
            )
            sec.observaciones.append(o_s04)
            obs_globales.append(o_s04)
        else:
            secciones_eval.append(sec)

    en_tol = []
    fuera_pend = []
    media_pend_pond: Optional[float] = None
    frac_tol = float(cfg.get("fraccion_secciones_tolerancia", 0.10))

    if secciones_eval and lim_pend is not None:
        long_tot = sum(s.longitud_km for s in secciones_eval)
        perd_tot = sum(s.perdida_dB for s in secciones_eval)
        media_pend_pond = (perd_tot / long_tot) if long_tot > 0 else 0.0

        for sec in secciones_eval:
            if tol_pend is not None and sec.pendiente_dB_km > tol_pend:
                fuera_pend.append(sec)
            elif sec.pendiente_dB_km > lim_pend:
                en_tol.append(sec)

        tol_valida = (len(en_tol) <= frac_tol * len(secciones_eval)) and (media_pend_pond < lim_pend)

        for sec in secciones_eval:
            if sec in fuera_pend:
                sec.estado = "NO CUMPLE"
                sec.clausula = "7.1"
                o_s02 = catalogo.crear(
                    "OBS-S02",
                    pos_km=sec.inicio_km,
                    ini=f"{sec.inicio_km:.3f}",
                    fin=f"{sec.fin_km:.3f}",
                    val=f"{sec.pendiente_dB_km:.3f}",
                    tol=f"{tol_pend:.2f}" if tol_pend is not None else f"{lim_pend:.2f}",
                )
                sec.observaciones.append(o_s02)
                obs_globales.append(o_s02)
            elif sec in en_tol:
                sec.clausula = "7.1"
                if tol_valida:
                    sec.estado = "CUMPLE (tolerancia)"
                    o_s01 = catalogo.crear(
                        "OBS-S01",
                        pos_km=sec.inicio_km,
                        ini=f"{sec.inicio_km:.3f}",
                        fin=f"{sec.fin_km:.3f}",
                        val=f"{sec.pendiente_dB_km:.3f}",
                        lim=f"{lim_pend:.2f}",
                        tol=f"{tol_pend:.2f}" if tol_pend is not None else f"{lim_pend:.2f}",
                    )
                    sec.observaciones.append(o_s01)
                    obs_globales.append(o_s01)
                else:
                    sec.estado = "NO CUMPLE"
            else:
                sec.estado = "CUMPLE"
                sec.clausula = "7.1"

        if en_tol and not tol_valida:
            pct = (len(en_tol) / len(secciones_eval)) * 100.0
            obs_globales.append(
                catalogo.crear(
                    "OBS-S03",
                    n=len(en_tol),
                    N=len(secciones_eval),
                    pct=f"{pct:.1f}",
                )
            )
        pend_cumple = (len(fuera_pend) == 0) and (tol_valida or len(en_tol) == 0 and media_pend_pond < lim_pend)
        criterios.append(
            CriterioResumen(
                criterio="7.1 Pendientes",
                clausula="7.1",
                valor=(
                    f"{len(en_tol)} de {len(secciones_eval)} en tolerancia "
                    f"({len(en_tol)/len(secciones_eval)*100:.1f} %), {len(fuera_pend)} fuera, "
                    f"media {media_pend_pond:.4f} dB/km"
                ),
                umbral=f"<= 10 % en tol. y media < {lim_pend:.2f}",
                resultado="CUMPLE" if pend_cumple else "NO CUMPLE",
            )
        )
    else:
        for sec in secciones_eval:
            sec.estado = "INFORMATIVO"
            sec.clausula = "8.1.2"
        if secciones_eval:
            long_tot = sum(s.longitud_km for s in secciones_eval)
            media_pend_pond = sum(s.perdida_dB for s in secciones_eval) / long_tot if long_tot > 0 else None
        criterios.append(
            CriterioResumen(
                criterio="7.1 Pendientes",
                clausula="8.1.2",
                valor=f"No normado ({med.lambda_nm} nm)" + (f", media {media_pend_pond:.3f} dB/km" if media_pend_pond else ""),
                umbral="Declarado por usuario",
                resultado="INFORMATIVO",
            )
        )

    emp_cfg = cfg["empalme"]
    con_cfg = cfg["conector"]
    umbral_refl = float(con_cfg["reflectancia_max"].get(tipo_conector, -55.0))
    bobina_min_km = float(cfg.get("bobina_min_m", 1000)) / 1000.0
    tiene_bobina_lanz = bobina_lanzamiento_m >= cfg.get("bobina_min_m", 1000)
    tiene_bobina_rec = bobina_recepcion_m >= cfg.get("bobina_min_m", 1000)

    empalmes_vals: list[float] = []
    empalmes_sobre_010 = 0
    ganancias_count = 0
    con_interm_perdidas: list[float] = []
    con_interm_no_cumplen = 0
    origen_cumple: Optional[bool] = None
    extremo_cumple: Optional[bool] = None
    medicion_incompleta = False
    hay_no_concluyente = False
    hay_no_cumple_eventos = False

    for idx, ev in enumerate(med.eventos):
        ev.observaciones = []
        pos_fis = distancia_fisica_km(ev.pos_km, factor_helicoidal_pct)

        if ev.perdida_estimada and ev.perdida_dB is not None:
            o_est = catalogo.crear("OBS-L15", pos_km=ev.pos_km, val=f"{ev.perdida_dB:.3f} dB", n=ev.n)
            ev.observaciones.append(o_est)
            obs_globales.append(o_est)
        if ev.reflectancia_estimada and ev.reflectancia_dB is not None:
            o_est_r = catalogo.crear("OBS-L15", pos_km=ev.pos_km, val=f"{ev.reflectancia_dB:.2f} dB", n=ev.n)
            ev.observaciones.append(o_est_r)
            obs_globales.append(o_est_r)

        if ev.tipo == "inicio":
            ev.clausula = "7.3, 8.1.2"
            if not tiene_bobina_lanz:
                o_l04 = catalogo.crear("OBS-L04", pos_km=ev.pos_km)
                ev.observaciones.append(o_l04)
                obs_globales.append(o_l04)
                if ev.reflectancia_dB is not None and not ev.reflectancia_estimada:
                    if ev.reflectancia_dB > umbral_refl:
                        origen_cumple = False
                        hay_no_cumple_eventos = True
                        ev.estado = "NO CUMPLE"
                        o_c02 = catalogo.crear(
                            "OBS-C02",
                            pos_km=ev.pos_km,
                            refl=f"{ev.reflectancia_dB:.2f}",
                            umbral=f"{umbral_refl:.1f}",
                            tipo=tipo_conector,
                        )
                        ev.observaciones.append(o_c02)
                        obs_globales.append(o_c02)
                    else:
                        origen_cumple = True
                        ev.estado = "CUMPLE"
                else:
                    ev.estado = "INFORMATIVO"
            else:
                ev.estado = "CUMPLE"
                origen_cumple = True
            continue

        if ev.tipo == "fin_alcance":
            medicion_incompleta = True
            ev.estado = "INFORMATIVO"
            ev.clausula = "8.1.5"
            o_l02 = catalogo.crear(
                "OBS-L02", pos_km=ev.pos_km, alc=f"{med.alcance_km:.1f}"
            )
            ev.observaciones.append(o_l02)
            obs_globales.append(o_l02)
            hallazgos.append(
                HallazgoIntegridad("TRAZA-INCOMPLETA", "Medición truncada por alcance", o_l02.texto, "8.1.5")
            )
            continue

        if ev.tipo == "fin":
            ev.clausula = "8.1.4"
            if not tiene_bobina_rec:
                ev.estado = "INFORMATIVO"
                o_l03 = catalogo.crear(
                    "OBS-L03",
                    pos_km=ev.pos_km,
                    refl=f"{ev.reflectancia_dB:.2f}" if ev.reflectancia_dB is not None else "N/D",
                )
                ev.observaciones.append(o_l03)
                obs_globales.append(o_l03)
            else:
                ev.estado = "CUMPLE"
                extremo_cumple = True
            continue

        if idx > 0 and dz_km > 0:
            ev_prev = med.eventos[idx - 1]
            sep_km = ev.pos_km - ev_prev.pos_km
            if ev_prev.tipo not in ("inicio", "fin", "fin_alcance") and sep_km < dz_km:
                o_l12 = catalogo.crear(
                    "OBS-L12", pos_km=ev.pos_km, pos1=f"{ev_prev.pos_km:.3f}", pos2=f"{ev.pos_km:.3f}"
                )
                ev.observaciones.append(o_l12)
                obs_globales.append(o_l12)
            elif (
                ev_prev.tipo not in ("inicio", "fin", "fin_alcance")
                and ev_prev.reflectancia_dB is not None
            ):
                adz_km = adz_estimada_km(med.pulso_ns, med.ior, ev_prev.reflectancia_dB)
                if dz_km <= sep_km < adz_km:
                    o_d01 = catalogo.crear(
                        "OBS-D01",
                        pos_km=ev.pos_km,
                        adz_m=f"{adz_km * 1000.0:.0f}",
                        pos_prev=f"{ev_prev.pos_km:.3f}",
                        refl_prev=f"{ev_prev.reflectancia_dB:.2f}",
                        sep_m=f"{sep_km * 1000.0:.0f}",
                    )
                    ev.observaciones.append(o_d01)
                    obs_globales.append(o_d01)

        regla_ghost = _detectar_ghost_fresnel(ev, med.eventos[:idx], dz_km)
        if regla_ghost is not None:
            o_g01 = catalogo.crear(
                "OBS-G01",
                pos_km=ev.pos_km,
                val=f"{ev.perdida_dB:.3f}" if ev.perdida_dB is not None else "0,000",
                refl=f"{ev.reflectancia_dB:.2f}",
                regla=regla_ghost,
            )
            ev.observaciones.append(o_g01)
            obs_globales.append(o_g01)
            hallazgos.append(
                HallazgoIntegridad("POSIBLE-GHOST", "Posible evento fantasma (eco Fresnel)", o_g01.texto, "8.1.2, IEC 61746-1")
            )

        if ev.tipo == "conector":
            ev.clausula = "7.3"
            falla_con = False
            if ev.perdida_dB is not None:
                con_interm_perdidas.append(ev.perdida_dB)
                if ev.perdida_dB > con_cfg["max_individual"]:
                    falla_con = True
                    o_c01 = catalogo.crear("OBS-C01", pos_km=ev.pos_km, val=f"{ev.perdida_dB:.3f}")
                    ev.observaciones.append(o_c01)
                    obs_globales.append(o_c01)
            if ev.reflectancia_dB is not None:
                if ev.reflectancia_dB > -35.0:
                    falla_con = True
                    o_c03 = catalogo.crear("OBS-C03", pos_km=ev.pos_km, refl=f"{ev.reflectancia_dB:.2f}")
                    ev.observaciones.append(o_c03)
                    obs_globales.append(o_c03)
                elif ev.reflectancia_dB > umbral_refl:
                    falla_con = True
                    o_c02 = catalogo.crear(
                        "OBS-C02",
                        pos_km=ev.pos_km,
                        refl=f"{ev.reflectancia_dB:.2f}",
                        umbral=f"{umbral_refl:.1f}",
                        tipo=tipo_conector,
                    )
                    ev.observaciones.append(o_c02)
                    obs_globales.append(o_c02)
            if falla_con:
                con_interm_no_cumplen += 1
                hay_no_cumple_eventos = True
                ev.estado = "NO CUMPLE"
            else:
                ev.estado = "CUMPLE"
            continue

        ev.clausula = "7.2"
        p = ev.perdida_dB
        if p is not None:
            empalmes_vals.append(p)
        if ev.reflectancia_dB is not None and not emp_cfg.get("admite_reflexion", False):
            hay_no_cumple_eventos = True
            ev.estado = "NO CUMPLE"
            o_e07 = catalogo.crear("OBS-E07", pos_km=ev.pos_km, refl=f"{ev.reflectancia_dB:.2f}")
            ev.observaciones.append(o_e07)
            obs_globales.append(o_e07)
            continue

        if p is not None and p < emp_cfg["minimo"]:
            ganancias_count += 1
            if es_bidireccional:
                hay_no_cumple_eventos = True
                ev.estado = "NO CUMPLE"
                o_e06 = catalogo.crear("OBS-E06", pos_km=ev.pos_km, val=f"{p:.3f}")
                ev.observaciones.append(o_e06)
                obs_globales.append(o_e06)
            else:
                hay_no_concluyente = True
                ev.estado = "NO CONCLUYENTE"
                o_e05 = catalogo.crear("OBS-E05", pos_km=ev.pos_km, val=f"{p:.3f}")
                ev.observaciones.append(o_e05)
                obs_globales.append(o_e05)
            continue

        if p is not None and p > emp_cfg["max_individual"]:
            empalmes_sobre_010 += 1
            hay_no_cumple_eventos = True
            ev.estado = "NO CUMPLE"
            if p <= emp_cfg["excepcional_8_1_3"]:
                cod = "OBS-E01"
                ev.clausula = "7.1, 7.2"
            elif p <= 0.50:
                cod = "OBS-E02"
            elif p <= 2.00:
                cod = "OBS-E03"
            else:
                cod = "OBS-E04"
                ev.clausula = "7.1, 7.2"
            o_emp = catalogo.crear(
                cod, pos_km=ev.pos_km, val=f"{p:.3f}", pos_fisica=f"{pos_fis:.3f}"
            )
            ev.observaciones.append(o_emp)
            obs_globales.append(o_emp)
        else:
            ev.estado = "CUMPLE"

    media_empalmes = (sum(empalmes_vals) / len(empalmes_vals)) if empalmes_vals else None
    max_empalme = max(empalmes_vals) if empalmes_vals else None

    criterios.append(
        CriterioResumen(
            criterio="7.1 / 7.2 Empalmes > 0,10 dB",
            clausula="7.1, 7.2",
            valor=f"{empalmes_sobre_010} de {len(empalmes_vals)} > 0,10 dB",
            umbral="<= 0,10 dB",
            resultado="CUMPLE" if empalmes_sobre_010 == 0 else "NO CUMPLE",
        )
    )

    media_emp_cumple = True
    if media_empalmes is not None and media_empalmes > emp_cfg["media_enlace"]:
        media_emp_cumple = False
        obs_globales.append(
            catalogo.crear(
                "OBS-L01", N=len(empalmes_vals), val=f"{media_empalmes:.3f}"
            )
        )
    criterios.append(
        CriterioResumen(
            criterio="7.2 Media de empalmes",
            clausula="7.2",
            valor=f"{media_empalmes:.3f} dB" if media_empalmes is not None else "N/D",
            umbral=f"<= {emp_cfg['media_enlace']:.2f} dB",
            resultado="CUMPLE" if media_emp_cumple else "NO CUMPLE",
        )
    )

    criterios.append(
        CriterioResumen(
            criterio="7.2 Ganancias (< -0,01 dB)",
            clausula="7.2",
            valor=f"{ganancias_count}" if ganancias_count else "ninguna",
            umbral=">= -0,01 dB",
            resultado="CUMPLE" if ganancias_count == 0 else ("NO CUMPLE" if es_bidireccional else "NO CONCLUYENTE"),
        )
    )

    media_con_cumple = True
    if con_interm_perdidas:
        media_con = sum(con_interm_perdidas) / len(con_interm_perdidas)
        if media_con > con_cfg["media_repartidor"]:
            media_con_cumple = False
            obs_globales.append(
                catalogo.crear("OBS-C04", id=f"1..{num_repartidores}", val=f"{media_con:.3f}")
            )

    refl_lim_resumen = float(con_cfg["reflectancia_max"].get(tipo_conector, -55.0))
    partes_con = []
    r_orig = med.eventos[0].reflectancia_dB if med.eventos else None
    if origen_cumple is False:
        partes_con.append(f"Origen {r_orig:.1f} dB (NO CUMPLE)" if r_orig is not None else "Origen (NO CUMPLE)")
    elif origen_cumple is True:
        partes_con.append(f"Origen {r_orig:.1f} dB (CUMPLE)" if r_orig is not None else "Origen (CUMPLE)")
    else:
        partes_con.append("Origen (no evaluable)")

    r_ext = med.eventos[-1].reflectancia_dB if len(med.eventos) >= 2 else None
    if extremo_cumple is False:
        partes_con.append(f"Extremo {r_ext:.1f} dB (NO CUMPLE)" if r_ext is not None else "Extremo (NO CUMPLE)")
    elif extremo_cumple is True:
        partes_con.append(f"Extremo {r_ext:.1f} dB (CUMPLE)" if r_ext is not None else "Extremo (CUMPLE)")
    else:
        partes_con.append("Extremo (no evaluable)")

    if con_interm_perdidas:
        partes_con.append(f"{len(con_interm_perdidas)} intermedios ({con_interm_no_cumplen} no cumplen)")

    if (
        origen_cumple is False
        or extremo_cumple is False
        or con_interm_no_cumplen > 0
        or not media_con_cumple
    ):
        res_con_73 = "NO CUMPLE"
    elif origen_cumple is True or extremo_cumple is True or con_interm_perdidas:
        res_con_73 = "CUMPLE"
    else:
        res_con_73 = "NO EVALUABLE"

    criterios.append(
        CriterioResumen(
            criterio="7.3 Conectores (origen / extremo)",
            clausula="7.3",
            valor=" · ".join(partes_con),
            umbral=f"Refl. <= {refl_lim_resumen:.1f} dB ({tipo_conector}) · Pérd. <= {con_cfg['max_individual']:.2f} dB",
            resultado=res_con_73,
        )
    )

    pmd_cumple = True
    if pmd_ps_raiz_km is not None and pmd_ps_raiz_km > cfg["pmd_max_ps_raiz_km"]:
        pmd_cumple = False
        obs_globales.append(catalogo.crear("OBS-L13", val=f"{pmd_ps_raiz_km:.3f}"))

    pulso_max = _pulso_max_permitido_ns(med.longitud_km, med.lambda_nm, cfg)
    if med.pulso_ns > pulso_max:
        o_l05 = catalogo.crear(
            "OBS-L05",
            pulso=f"{med.pulso_ns:.0f} ns",
            L=f"{med.longitud_km:.1f}",
            max=f"{pulso_max:.0f} ns",
        )
        obs_globales.append(o_l05)
        hallazgos.append(HallazgoIntegridad("PULSO-EXCESIVO", "Pulso excede tabla 8.1.5", o_l05.texto, "8.1.5"))
        criterios.append(
            CriterioResumen(
                criterio="8.1.5 Pulso (complementario)",
                clausula="8.1.5",
                valor=f"{med.pulso_ns:.0f} ns para {med.longitud_km:.1f} km",
                umbral=f"<= {pulso_max:.0f} ns",
                resultado="INFORMATIVO",
            )
        )

    if (
        not medicion_incompleta
        and med.alcance_km > 0
        and med.longitud_km > 0
        and med.alcance_km < 2.0 * med.longitud_km - 1e-6
    ):
        doble_l = 2.0 * med.longitud_km
        txt_alc = (
            f"Alcance configurado de {med.alcance_km:.1f} km para un enlace de {med.longitud_km:.1f} km: "
            f"inferior al doble del trayecto ({doble_l:.1f} km) recomendado en 8.1.5 para observar el ruido tras el extremo."
        )
        obs_globales.append(Observacion(codigo="OBS-L02B", clausula="8.1.5", texto=txt_alc, severidad="INFORMATIVO"))
        hallazgos.append(HallazgoIntegridad("ALCANCE-CORTO", "Alcance inferior a 2·L (8.1.5)", txt_alc, "8.1.5"))
        criterios.append(
            CriterioResumen(
                criterio="8.1.5 Alcance ≥ 2·L (complementario)",
                clausula="8.1.5",
                valor=f"{med.alcance_km:.1f} km para {med.longitud_km:.1f} km",
                umbral=f">= {doble_l:.1f} km (2·L)",
                resultado="INFORMATIVO",
            )
        )

    ate_calc = None
    ac_map = cfg.get("ate_8_2_4", {}).get("Ac", {})
    ac = ac_map.get(clave_vent) if clave_vent else None
    if ac is not None:
        pe = float(cfg["ate_8_2_4"]["Pe"])
        pc = float(cfg["ate_8_2_4"]["Pc"])
        nc = max(2, len(con_interm_perdidas) + 2)
        ne = len(empalmes_vals)
        ate_calc = round(ac * med.longitud_km + nc * pc + ne * pe, 3)
        if med.perdida_tramo_dB > ate_calc:
            dif_ate = med.perdida_tramo_dB - ate_calc
            obs_globales.append(
                catalogo.crear(
                    "OBS-L07",
                    med=f"{med.perdida_tramo_dB:.3f}",
                    ate=f"{ate_calc:.3f}",
                    dif=f"{dif_ate:.3f}",
                )
            )
        criterios.append(
            CriterioResumen(
                criterio="8.2.4 ATE (complementario)",
                clausula="8.2.4",
                valor=f"medido {med.perdida_tramo_dB:.3f} dB",
                umbral=f"ATE = {ate_calc:.3f} dB",
                resultado="INFORMATIVO",
            )
        )

    if med.validacion_cierre and not med.validacion_cierre.valido:
        obs_globales.append(
            catalogo.crear(
                "OBS-L08",
                suma=f"{med.validacion_cierre.total_calculado_dB:.3f}",
                tramo=f"{med.validacion_cierre.perdida_tramo_dB:.3f}",
            )
        )

    dt_med = _parsear_fecha(med.fecha)
    dt_cal = _parsear_fecha(med.calibracion or "")
    if dt_med and dt_cal:
        dias = (dt_med - dt_cal).days
        if dias > int(cfg.get("calibracion_max_dias", 365)):
            o_l09 = catalogo.crear("OBS-L09", cal=med.calibracion, fecha=med.fecha)
            obs_globales.append(o_l09)
            hallazgos.append(HallazgoIntegridad("CAL-VENCIDA", "Calibración > 1 año", o_l09.texto, "10"))

    if (dt_med and dt_med.year < 2010) or med.fecha_ambigua:
        o_l10 = catalogo.crear("OBS-L10", fecha=med.fecha)
        obs_globales.append(o_l10)
        hallazgos.append(HallazgoIntegridad("RELOJ-INVALIDO", "Fecha inválida o ambigua", o_l10.texto, "12.1"))

    if med.semaforo_equipo:
        o_l14 = catalogo.crear("OBS-L14", estado=med.semaforo_equipo)
        obs_globales.append(o_l14)
        if med.semaforo_equipo.lower() in ("none", "user", "pasa", "pass", "correcto"):
            hallazgos.append(
                HallazgoIntegridad("UMBRAL-EQUIPO", "Umbrales del equipo apagados o no normados", o_l14.texto, "—")
            )

    es_preliminar = (not es_bidireccional) and (not unidir_autorizada)
    if not es_bidireccional:
        obs_globales.append(catalogo.crear("OBS-L11", sentido=med.sentido))

    estados_sec = [s.estado for s in med.secciones if s.estado in ("CUMPLE", "NO CUMPLE", "CUMPLE (tolerancia)")]
    pend_falla = "NO CUMPLE" in estados_sec

    hay_no_cumple = (
        hay_no_cumple_eventos
        or pend_falla
        or (not media_emp_cumple)
        or (not media_con_cumple)
        or (not pmd_cumple)
    )

    if hay_no_cumple:
        veredicto_base = "NO CONFORME"
        veredicto = "NO CONFORME"
    elif hay_no_concluyente:
        veredicto_base = "NO CONFORME"
        veredicto = "NO CONFORME (pendiente de medida inversa)"
    else:
        veredicto_base = "EN BUENAS CONDICIONES"
        veredicto = "EN BUENAS CONDICIONES"

    if es_referencial:
        veredicto += " (referencial)"
    if es_preliminar:
        veredicto += " - preliminar: medición en un solo sentido"

    return ResultadoEvaluacion(
        medicion=med,
        veredicto=veredicto,
        veredicto_base=veredicto_base,
        es_preliminar=es_preliminar,
        es_referencial=es_referencial,
        medicion_incompleta=medicion_incompleta,
        empalmes_total=len(empalmes_vals),
        empalmes_sobre_010=empalmes_sobre_010,
        media_empalmes_dB=round(media_empalmes, 4) if media_empalmes is not None else None,
        max_empalme_dB=round(max_empalme, 4) if max_empalme is not None else None,
        ganancias_count=ganancias_count,
        secciones_evaluables=len(secciones_eval),
        secciones_en_tolerancia=len(en_tol),
        secciones_fuera=len(fuera_pend),
        secciones_cortas=secciones_cortas,
        media_pendiente_ponderada=round(media_pend_pond, 4) if media_pend_pond is not None else None,
        conectores_intermedios_total=len(con_interm_perdidas),
        conectores_intermedios_no_cumplen=con_interm_no_cumplen,
        origen_cumple=origen_cumple,
        extremo_cumple=extremo_cumple,
        ate_calculado_dB=ate_calc,
        criterios=criterios,
        observaciones=obs_globales,
        hallazgos_integridad=hallazgos,
        nombre_reporte_sugerido=_generar_nombre_reporte(med),
    )
