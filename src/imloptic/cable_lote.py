from __future__ import annotations

from imloptic.extraccion.api import cargar_archivo
from imloptic.modelo import FallaCorrelacionada, ResultadoEvaluacion, ResultadoLoteCable
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion


def analizar_lote_cable(
    rutas: list[str],
    cfg: dict | None = None,
    catalogo: CatalogoObservaciones | None = None,
    tipo_conector: str = "SC/APC",
    tolerancia_mufa_km: float = 0.25,
) -> ResultadoLoteCable:
    """
    Audita un lote completo de PDFs de un cable y detecta fallas correlacionadas
    en la misma distancia (posible daño en caja de empalme / cable completo).
    """
    if cfg is None:
        cfg = cargar_configuracion()
    if catalogo is None:
        catalogo = CatalogoObservaciones()

    resultados: list[ResultadoEvaluacion] = []
    for ruta in rutas:
        meds, _fmt, _err = cargar_archivo(ruta, tol_cierre_dB=float(cfg.get("tolerancia_cierre_dB", 0.02)))
        for m in meds:
            resultados.append(evaluar_medicion(m, cfg=cfg, catalogo=catalogo, tipo_conector=tipo_conector))

    # Correlación espacial entre archivos/fibras distintas (eventos intermedios NO CUMPLE >= 0.30 dB)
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

    candidatos.sort(key=lambda t: t[0])
    fallas_corr: list[FallaCorrelacionada] = []
    usados = [False] * len(candidatos)

    for i in range(len(candidatos)):
        if usados[i]:
            continue
        grupo = [candidatos[i]]
        usados[i] = True
        for j in range(i + 1, len(candidatos)):
            if usados[j]:
                continue
            if abs(candidatos[j][0] - candidatos[i][0]) <= tolerancia_mufa_km:
                grupo.append(candidatos[j])
                usados[j] = True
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
