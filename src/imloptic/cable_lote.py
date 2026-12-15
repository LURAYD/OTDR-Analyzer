from __future__ import annotations

from imloptic.extraccion.api import cargar_archivo
from imloptic.modelo import FallaCorrelacionada, ResultadoEvaluacion, ResultadoLoteCable
from imloptic.normalizacion import delta_z_km
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion


def _tolerancia_adaptativa_km(resultados: list[ResultadoEvaluacion]) -> float:
    dzs = [
        delta_z_km(r.medicion.pulso_ns, r.medicion.ior)
        for r in resultados
        if r.medicion.pulso_ns > 0 and r.medicion.ior > 0
    ]
    if not dzs:
        return 0.25
    return max(0.05, min(0.35, 3.0 * max(dzs)))


def agrupar_fallas_1d(
    candidatos: list[tuple[float, str, float]],
    tolerancia_km: float,
) -> list[list[tuple[float, str, float]]]:
    """
    Clustering determinista 1D (single-linkage): ordena por posición óptica y
    encadena fallas consecutivas separadas por <= tolerancia_km.
    """
    if not candidatos:
        return []
    ordenados = sorted(candidatos, key=lambda t: t[0])
    grupos: list[list[tuple[float, str, float]]] = [[ordenados[0]]]
    for item in ordenados[1:]:
        if (item[0] - grupos[-1][-1][0]) <= tolerancia_km:
            grupos[-1].append(item)
        else:
            grupos.append([item])
    return grupos


def analizar_lote_cable(
    rutas: list[str],
    cfg: dict | None = None,
    catalogo: CatalogoObservaciones | None = None,
    tipo_conector: str = "SC/APC",
    tolerancia_mufa_km: float | None = None,
) -> ResultadoLoteCable:
    if cfg is None:
        cfg = cargar_configuracion()
    if catalogo is None:
        catalogo = CatalogoObservaciones()

    resultados: list[ResultadoEvaluacion] = []
    for ruta in rutas:
        meds, _fmt, _err = cargar_archivo(ruta, tol_cierre_dB=float(cfg.get("tolerancia_cierre_dB", 0.02)))
        for m in meds:
            resultados.append(evaluar_medicion(m, cfg=cfg, catalogo=catalogo, tipo_conector=tipo_conector))

    tol_km = (
        float(tolerancia_mufa_km)
        if tolerancia_mufa_km is not None
        else _tolerancia_adaptativa_km(resultados)
    )

    candidatos: list[tuple[float, str, float]] = []
    for res in resultados:
        etiqueta = res.medicion.archivo_origen
        for ev in res.medicion.eventos:
            if (
                ev.tipo not in ("inicio", "fin", "fin_alcance")
                and ev.estado == "NO CUMPLE"
                and ev.perdida_dB is not None
                and ev.perdida_dB >= 0.30
            ):
                candidatos.append((ev.pos_km, etiqueta, ev.perdida_dB))

    fallas_corr: list[FallaCorrelacionada] = []
    for grupo in agrupar_fallas_1d(candidatos, tol_km):
        fibras_unicas = sorted({g[1] for g in grupo})
        if len(fibras_unicas) >= 2:
            pos_media = sum(g[0] for g in grupo) / len(grupo)
            obs = catalogo.crear(
                "OBS-K01",
                pos_km=pos_media,
                n_fibras=len(fibras_unicas),
                fibras=", ".join(fibras_unicas[:4]),
            )
            fallas_corr.append(
                FallaCorrelacionada(
                    pos_media_km=round(pos_media, 3),
                    fibras_afectadas=fibras_unicas,
                    perdidas_dB=[g[2] for g in grupo],
                    observacion=obs,
                )
            )

    conformes = sum(1 for r in resultados if r.veredicto_base == "EN BUENAS CONDICIONES")
    return ResultadoLoteCable(
        resultados=resultados,
        fallas_correlacionadas=fallas_corr,
        total_mediciones=len(resultados),
        conformes=conformes,
        no_conformes=len(resultados) - conformes,
    )
