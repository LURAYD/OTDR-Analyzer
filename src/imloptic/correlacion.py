from __future__ import annotations

import math
from typing import Optional

from imloptic.modelo import (
    Evento,
    Medicion,
    ParBidireccional,
    ParVentanas,
    ResultadoBidireccional,
    ResultadoVentanas,
)
from imloptic.normalizacion import delta_z_km
from imloptic.observaciones import CatalogoObservaciones


def alinear_eventos_dp(
    evs_a: list[Evento],
    pos_a: list[float],
    evs_b: list[Evento],
    pos_b: list[float],
    tolerancia_km: float,
) -> list[tuple[Optional[Evento], Optional[Evento], Optional[float], Optional[float]]]:
    m, n = len(evs_a), len(evs_b)
    INF = 1e9
    COSTO_GAP = 1.05

    dp = [[INF] * (n + 1) for _ in range(m + 1)]
    back = [[0] * (n + 1) for _ in range(m + 1)]
    dp[0][0] = 0.0

    for i in range(1, m + 1):
        dp[i][0] = i * COSTO_GAP
        back[i][0] = 2
    for j in range(1, n + 1):
        dp[0][j] = j * COSTO_GAP
        back[0][j] = 3

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            dist = abs(pos_a[i - 1] - pos_b[j - 1])
            c_up = dp[i - 1][j] + COSTO_GAP
            c_left = dp[i][j - 1] + COSTO_GAP

            c_diag = INF
            if dist <= tolerancia_km:
                ea, eb = evs_a[i - 1], evs_b[j - 1]
                pen_tipo = 0.25 if (ea.tipo == "conector") != (eb.tipo == "conector") else 0.0
                c_diag = dp[i - 1][j - 1] + (dist / max(tolerancia_km, 1e-6)) + pen_tipo

            mejor = min(c_diag, c_up, c_left)
            dp[i][j] = mejor
            if mejor == c_diag:
                back[i][j] = 1
            elif mejor == c_up:
                back[i][j] = 2
            else:
                back[i][j] = 3

    pares: list[tuple[Optional[Evento], Optional[Evento], Optional[float], Optional[float]]] = []
    i, j = m, n
    while i > 0 or j > 0:
        b = back[i][j]
        if b == 1:
            pares.append((evs_a[i - 1], evs_b[j - 1], pos_a[i - 1], pos_b[j - 1]))
            i -= 1
            j -= 1
        elif b == 2:
            pares.append((evs_a[i - 1], None, pos_a[i - 1], None))
            i -= 1
        else:
            pares.append((None, evs_b[j - 1], None, pos_b[j - 1]))
            j -= 1

    pares.reverse()
    return pares


FACTOR_ELASTO_OPTICO_SILICE = 1.28


def coeficiente_curvatura_marcuse(
    lambda_nm: float,
    radio_mm: float,
    correccion_elasto_optica: bool = True,
) -> float:
    """
    Calcula el coeficiente de atenuación por macrocurvatura 2*alpha (dB/m)
    según Marcuse (1976) / Faustini & Martini (IEEE JLT, vol. 15, no. 4, 1997)
    con corrección de radio efectivo por efecto elasto-óptico en sílice
    (R_eff = 1.28 * R; Schermer & Cole, IEEE JQE, vol. 43, no. 10, 2007)
    para fibra monomodo estándar ITU-T G.652 (a=4.1 um, n1=1.4682, n2=1.4629).
    """
    from scipy.special import kv

    a = 4.1e-6
    n1 = 1.4682
    n2 = 1.4629
    lam = lambda_nm * 1e-9
    factor_r = FACTOR_ELASTO_OPTICO_SILICE if correccion_elasto_optica else 1.0
    R = max(radio_mm * 1e-3, 1e-4) * factor_r

    na = math.sqrt(n1 * n1 - n2 * n2)
    V = (2.0 * math.pi * a / lam) * na
    W = max(1.1428 * V - 0.9960, 0.05)
    U = math.sqrt(max(V * V - W * W, 1e-6))

    gamma = W / a
    kappa = U / a
    n_eff = math.sqrt(n2 * n2 + (n1 * n1 - n2 * n2) * (W / V) ** 2)
    beta = (2.0 * math.pi / lam) * n_eff

    k1 = float(kv(1, gamma * a))
    prefactor = (math.sqrt(math.pi) * (kappa ** 2)) / (
        2.0 * (gamma ** 1.5) * (V ** 2) * math.sqrt(R) * (k1 ** 2)
    )
    exponente = -(2.0 * (gamma ** 3) * R) / (3.0 * (beta ** 2))
    if exponente < -700.0:
        return 0.0
    alpha_np_m = prefactor * math.exp(exponente)
    return 4.342944819 * alpha_np_m


def estimar_radio_curvatura_marcuse_mm(p1310: float, p1550: float) -> Optional[float]:
    """
    Resuelve por bisección determinista el radio de curvatura equivalente R (mm)
    cuya razón espectral de Marcuse alpha(1550, R)/alpha(1310, R) iguala P1550/P1310.
    """
    if p1310 <= 0.005 or p1550 <= p1310:
        return None
    gamma_obj = p1550 / p1310

    def razon(r_mm: float) -> float:
        a13 = coeficiente_curvatura_marcuse(1310.0, r_mm)
        a15 = coeficiente_curvatura_marcuse(1550.0, r_mm)
        if a13 <= 1e-30:
            return 1e9
        return a15 / a13

    r_lo, r_hi = 4.0, 32.0
    if gamma_obj <= razon(r_lo):
        return r_lo
    if gamma_obj >= razon(r_hi):
        return r_hi

    for _ in range(40):
        r_mid = 0.5 * (r_lo + r_hi)
        if razon(r_mid) < gamma_obj:
            r_lo = r_mid
        else:
            r_hi = r_mid
    return round(0.5 * (r_lo + r_hi), 1)


def _estimar_curvatura_marcuse(p1310: Optional[float], p1550: Optional[float]) -> tuple[Optional[float], Optional[str], str]:
    if p1550 is None:
        return None, None, "Moderada"
    if p1310 is None or p1310 <= 0.01:
        if p1550 >= 0.50:
            return None, "< 10 mm", "Crítica (fibra muy pellizcada)"
        if p1550 >= 0.15:
            return None, "10–15 mm", "Alta (curvatura pronunciada)"
        return None, "15–22 mm", "Moderada"

    gamma = p1550 / p1310
    dif = p1550 - p1310
    r_est = estimar_radio_curvatura_marcuse_mm(p1310, p1550)
    radio_txt = f"~{r_est:.1f} mm (Marcuse / Schermer-Cole G.652)" if r_est is not None else "N/D"
    if gamma >= 4.0 or dif >= 0.50:
        return round(gamma, 2), radio_txt, "Crítica (radio cerrado en bandeja)"
    if gamma >= 2.0 or dif >= 0.15:
        return round(gamma, 2), radio_txt, "Alta"
    return round(gamma, 2), radio_txt, "Moderada"


def comparar_ventanas(
    med_1310: Medicion,
    med_1550: Medicion,
    cfg: dict,
    catalogo: CatalogoObservaciones | None = None,
) -> ResultadoVentanas:
    if catalogo is None:
        catalogo = CatalogoObservaciones()

    dz_1310 = delta_z_km(med_1310.pulso_ns, med_1310.ior)
    dz_1550 = delta_z_km(med_1550.pulso_ns, med_1550.ior)
    tol_min_km = cfg.get("tolerancia_emparejamiento_m", 50) / 1000.0
    tol_km = max(tol_min_km, 2.0 * max(dz_1310, dz_1550))

    evs_1310 = [e for e in med_1310.eventos if e.tipo not in ("inicio", "fin", "fin_alcance")]
    evs_1550 = [e for e in med_1550.eventos if e.tipo not in ("inicio", "fin", "fin_alcance")]

    alineados = alinear_eventos_dp(
        evs_1310,
        [e.pos_km for e in evs_1310],
        evs_1550,
        [e.pos_km for e in evs_1550],
        tol_km,
    )

    lim_dif = cfg.get("empalme", {}).get("dif_1550_menos_1310", 0.02)
    pares: list[ParVentanas] = []
    observaciones = []
    curvaturas = 0
    solo_1550 = 0

    for e13, e15, _, _ in alineados:
        if e13 is not None and e15 is not None:
            p13 = e13.perdida_dB
            p15 = e15.perdida_dB
            dif = (p15 - p13) if (p13 is not None and p15 is not None) else None

            if e13.tipo == "conector" or e15.tipo == "conector":
                pares.append(
                    ParVentanas(
                        pos_1310_km=e13.pos_km,
                        perdida_1310_dB=p13,
                        pos_1550_km=e15.pos_km,
                        perdida_1550_dB=p15,
                        diferencia_dB=dif,
                        gamma_espectral=None,
                        radio_estimado_mm=None,
                        diagnostico="Reflexivo: se evalúa como conector (7.3)",
                        clausula="7.3",
                        es_no_conforme=False,
                    )
                )
                continue

            if e13.tipo == "ganancia" or e15.tipo == "ganancia":
                pares.append(
                    ParVentanas(
                        pos_1310_km=e13.pos_km,
                        perdida_1310_dB=p13,
                        pos_1550_km=e15.pos_km,
                        perdida_1550_dB=p15,
                        diferencia_dB=dif,
                        gamma_espectral=None,
                        radio_estimado_mm=None,
                        diagnostico="Ganancia: no concluyente sin media bidireccional",
                        clausula="7.2",
                        es_no_conforme=False,
                    )
                )
                continue

            if dif is not None and dif > lim_dif:
                curvaturas += 1
                gamma, radio, sev = _estimar_curvatura_marcuse(p13, p15)
                observaciones.append(
                    catalogo.crear("OBS-E08", pos_km=e15.pos_km, dif=f"+{dif:.3f}")
                )
                observaciones.append(
                    catalogo.crear(
                        "OBS-M01",
                        pos_km=e15.pos_km,
                        gamma=str(gamma) if gamma is not None else "N/A",
                        delta=f"+{dif:.3f}",
                        severidad_curv=sev,
                        radio_mm=radio or "N/D",
                    )
                )
                pares.append(
                    ParVentanas(
                        pos_1310_km=e13.pos_km,
                        perdida_1310_dB=p13,
                        pos_1550_km=e15.pos_km,
                        perdida_1550_dB=p15,
                        diferencia_dB=dif,
                        gamma_espectral=gamma,
                        radio_estimado_mm=radio,
                        diagnostico=f"Curvatura confirmada (7.2, OBS-E08) · {sev}",
                        clausula="7.2",
                        es_no_conforme=True,
                    )
                )
            else:
                pares.append(
                    ParVentanas(
                        pos_1310_km=e13.pos_km,
                        perdida_1310_dB=p13,
                        pos_1550_km=e15.pos_km,
                        perdida_1550_dB=p15,
                        diferencia_dB=dif,
                        gamma_espectral=None,
                        radio_estimado_mm=None,
                        diagnostico="Cumple 1550 <= 1310 + 0,02 dB",
                        clausula="7.2",
                        es_no_conforme=False,
                    )
                )

        elif e15 is not None:
            p15 = e15.perdida_dB
            if e15.tipo == "conector":
                diag = "Conector reflexivo solo a 1550 nm (7.3)"
                no_conf = False
            elif e15.tipo == "ganancia":
                diag = "Ganancia solo a 1550 nm"
                no_conf = False
            elif p15 is not None and p15 > lim_dif:
                solo_1550 += 1
                no_conf = True
                diag = "Solo a 1550 nm: probable curvatura (OBS-E09)"
                observaciones.append(
                    catalogo.crear("OBS-E09", pos_km=e15.pos_km, val=f"{p15:.3f}")
                )
            else:
                diag = "Solo a 1550 nm (pérdida <= 0,02 dB)"
                no_conf = False

            pares.append(
                ParVentanas(
                    pos_1310_km=None,
                    perdida_1310_dB=None,
                    pos_1550_km=e15.pos_km,
                    perdida_1550_dB=p15,
                    diferencia_dB=None,
                    gamma_espectral=None,
                    radio_estimado_mm=None,
                    diagnostico=diag,
                    clausula="7.2" if no_conf else "",
                    es_no_conforme=no_conf,
                )
            )
        elif e13 is not None:
            pares.append(
                ParVentanas(
                    pos_1310_km=e13.pos_km,
                    perdida_1310_dB=e13.perdida_dB,
                    pos_1550_km=None,
                    perdida_1550_dB=None,
                    diferencia_dB=None,
                    gamma_espectral=None,
                    radio_estimado_mm=None,
                    diagnostico="Solo a 1310 nm: bajo el umbral de detección a 1550 nm",
                    clausula="",
                    es_no_conforme=False,
                )
            )

    return ResultadoVentanas(
        pares=pares,
        curvaturas_confirmadas=curvaturas,
        solo_1550_count=solo_1550,
        tolerancia_m=round(tol_km * 1000.0, 1),
        observaciones=observaciones,
    )


def analizar_bidireccional(
    med_ab: Medicion,
    med_ba: Medicion,
    cfg: dict,
    catalogo: CatalogoObservaciones | None = None,
) -> ResultadoBidireccional:
    if catalogo is None:
        catalogo = CatalogoObservaciones()

    dz_ab = delta_z_km(med_ab.pulso_ns, med_ab.ior)
    dz_ba = delta_z_km(med_ba.pulso_ns, med_ba.ior)
    tol_min_km = cfg.get("tolerancia_emparejamiento_m", 50) / 1000.0
    tol_km = max(tol_min_km, 2.0 * max(dz_ab, dz_ba))

    evs_ab = [e for e in med_ab.eventos if e.tipo not in ("inicio", "fin", "fin_alcance")]
    evs_ba_raw = [e for e in med_ba.eventos if e.tipo not in ("inicio", "fin", "fin_alcance")]
    pares_ba = sorted(
        [(max(0.0, med_ba.longitud_km - e.pos_km), e) for e in evs_ba_raw],
        key=lambda t: t[0],
    )
    pos_ba_ref = [t[0] for t in pares_ba]
    evs_ba = [t[1] for t in pares_ba]

    alineados = alinear_eventos_dp(
        evs_ab, [e.pos_km for e in evs_ab], evs_ba, pos_ba_ref, tol_km
    )

    max_emp = cfg.get("empalme", {}).get("max_individual", 0.10)
    min_emp = cfg.get("empalme", {}).get("minimo", -0.01)
    max_con = cfg.get("conector", {}).get("max_individual", 0.50)

    pares: list[ParBidireccional] = []
    empalmes_reales: list[float] = []
    ganancias_resueltas = 0
    observaciones = []

    for e_ab, e_ba, p_ab_pos, p_ba_pos in alineados:
        if e_ab is not None and e_ba is not None:
            p1, p2 = e_ab.perdida_dB, e_ba.perdida_dB
            es_con = e_ab.tipo == "conector" or e_ba.tipo == "conector"
            tipo = "conector" if es_con else "empalme"

            if p1 is not None and p2 is not None:
                real = (p1 + p2) / 2.0
                delta_k = (p1 - p2) / 2.0
                dmfd_pct = (math.pow(10.0, abs(delta_k) / 20.0) - 1.0) * 100.0
                if (p1 < 0 or p2 < 0) and not es_con:
                    ganancias_resueltas += 1
                    observaciones.append(
                        catalogo.crear(
                            "OBS-B01",
                            pos_km=e_ab.pos_km,
                            real=f"{real:.3f}",
                            p_ab=f"{p1:.3f}",
                            p_ba=f"{p2:.3f}",
                            delta_k=f"{delta_k:+.3f}",
                            dmfd_pct=f"{dmfd_pct:.1f}",
                        )
                    )

                if es_con:
                    estado = "CUMPLE" if real <= max_con else "NO CUMPLE"
                else:
                    empalmes_reales.append(real)
                    if real < min_emp:
                        estado = "NO CUMPLE"
                        observaciones.append(
                            catalogo.crear("OBS-E06", pos_km=e_ab.pos_km, val=f"{real:.3f}")
                        )
                    elif real > max_emp:
                        estado = "NO CUMPLE"
                    else:
                        estado = "CUMPLE"
                diag = f"Media real {real:.3f} dB (ΔK={delta_k:+.3f} dB, ΔMFD≈{dmfd_pct:.1f}%)"
            else:
                real, delta_k, dmfd_pct = None, None, None
                estado = "INFORMATIVO"
                diag = "Sin valor numérico de pérdida en ambos sentidos"

            pares.append(
                ParBidireccional(
                    pos_ab_km=p_ab_pos,
                    pos_ba_reflejada_km=p_ba_pos,
                    tipo=tipo,
                    perdida_ab_dB=p1,
                    perdida_ba_dB=p2,
                    perdida_real_dB=round(real, 4) if real is not None else None,
                    delta_k_dB=round(delta_k, 4) if delta_k is not None else None,
                    delta_mfd_pct=round(dmfd_pct, 2) if dmfd_pct is not None else None,
                    estado=estado,
                    diagnostico=diag,
                )
            )
        elif e_ab is not None:
            pares.append(
                ParBidireccional(
                    pos_ab_km=p_ab_pos,
                    pos_ba_reflejada_km=None,
                    tipo=e_ab.tipo,
                    perdida_ab_dB=e_ab.perdida_dB,
                    perdida_ba_dB=None,
                    perdida_real_dB=None,
                    delta_k_dB=None,
                    delta_mfd_pct=None,
                    estado="NO CONCLUYENTE" if (e_ab.perdida_dB is not None and e_ab.perdida_dB < -0.01) else "INFORMATIVO",
                    diagnostico="Evento presente solo en sentido A→B (sin pareja en B→A)",
                )
            )
        elif e_ba is not None:
            pares.append(
                ParBidireccional(
                    pos_ab_km=None,
                    pos_ba_reflejada_km=p_ba_pos,
                    tipo=e_ba.tipo,
                    perdida_ab_dB=None,
                    perdida_ba_dB=e_ba.perdida_dB,
                    perdida_real_dB=None,
                    delta_k_dB=None,
                    delta_mfd_pct=None,
                    estado="NO CONCLUYENTE" if (e_ba.perdida_dB is not None and e_ba.perdida_dB < -0.01) else "INFORMATIVO",
                    diagnostico="Evento presente solo en sentido B→A (sin pareja en A→B)",
                )
            )

    media_real = (sum(empalmes_reales) / len(empalmes_reales)) if empalmes_reales else None
    return ResultadoBidireccional(
        pares=pares,
        media_empalmes_real_dB=round(media_real, 4) if media_real is not None else None,
        ganancias_resueltas=ganancias_resueltas,
        tolerancia_m=round(tol_km * 1000.0, 1),
        observaciones=observaciones,
    )
