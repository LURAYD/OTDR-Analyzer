from __future__ import annotations

import csv
import os
from typing import Iterable

from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import clasificar_evento_por_valores, parsear_numero


def cargar_csv_manual(
    ruta_csv: str,
    lambda_nm: int = 1550,
    pulso_ns: float = 300.0,
    alcance_km: float = 80.0,
    ior: float = 1.467,
    perdida_tramo_dB: float | None = None,
    equipo: str = "Captura Manual / CSV",
) -> Medicion:
    """
    Lee el formato CSV de respaldo (Anexo A.9.4):
    n,tipo,pos_km,perdida_dB,reflectancia_dB,seccion_long_km,seccion_perdida_dB
    """
    filas: list[dict] = []
    with open(ruta_csv, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            filas.append(row)

    return construir_desde_filas_manuales(
        filas=filas,
        lambda_nm=lambda_nm,
        pulso_ns=pulso_ns,
        alcance_km=alcance_km,
        ior=ior,
        perdida_tramo_dB=perdida_tramo_dB,
        equipo=equipo,
        archivo_origen=os.path.basename(ruta_csv),
    )


def construir_desde_filas_manuales(
    filas: Iterable[dict],
    lambda_nm: int = 1550,
    pulso_ns: float = 300.0,
    alcance_km: float = 80.0,
    ior: float = 1.467,
    perdida_tramo_dB: float | None = None,
    equipo: str = "Captura Manual",
    archivo_origen: str = "manual.csv",
) -> Medicion:
    lista = list(filas)
    total = len(lista)
    eventos: list[Evento] = []
    secciones: list[Seccion] = []

    for idx, r in enumerate(lista):
        n_ev = int(parsear_numero(str(r.get("n", idx + 1))) or (idx + 1))
        tipo_orig = str(r.get("tipo", "")).strip()
        pos_km = float(parsear_numero(str(r.get("pos_km", 0.0))) or 0.0)
        perd = parsear_numero(str(r.get("perdida_dB", "")))
        refl = parsear_numero(str(r.get("reflectancia_dB", "")))
        sec_long = parsear_numero(str(r.get("seccion_long_km", "")))
        sec_perd = parsear_numero(str(r.get("seccion_perdida_dB", "")))

        tipo_norm = clasificar_evento_por_valores(
            tipo_orig, n_ev, total, perd, refl, es_ultimo=(idx == total - 1)
        )
        eventos.append(
            Evento(
                n=n_ev,
                tipo=tipo_norm,
                pos_km=pos_km,
                perdida_dB=perd,
                reflectancia_dB=refl,
                tipo_original=tipo_orig or tipo_norm,
            )
        )

        if idx >= 1 and sec_long is not None and sec_perd is not None:
            pend = (sec_perd / sec_long) if sec_long > 0 else 0.0
            secciones.append(
                Seccion(
                    inicio_km=eventos[idx - 1].pos_km,
                    fin_km=pos_km,
                    longitud_km=sec_long,
                    perdida_dB=sec_perd,
                    pendiente_dB_km=pend,
                )
            )

    longitud_km = eventos[-1].pos_km if eventos else 0.0
    if perdida_tramo_dB is None:
        perdida_tramo_dB = sum(s.perdida_dB for s in secciones) + sum(
            e.perdida_dB or 0.0 for e in eventos[1:-1]
        )

    return Medicion(
        formato="manual",
        equipo=equipo,
        serie="",
        fecha="",
        calibracion=None,
        lambda_nm=lambda_nm,
        pulso_ns=pulso_ns,
        alcance_km=alcance_km,
        ior=ior,
        longitud_km=longitud_km,
        perdida_tramo_dB=round(perdida_tramo_dB, 3),
        orl_dB=None,
        archivo_origen=archivo_origen,
        eventos=eventos,
        secciones=secciones,
    )


def exportar_csv_manual(medicion: Medicion, ruta_csv: str) -> None:
    """Exporta una Medicion al formato CSV A.9.4 para edición o respaldo."""
    with open(ruta_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["n", "tipo", "pos_km", "perdida_dB", "reflectancia_dB", "seccion_long_km", "seccion_perdida_dB"]
        )
        for idx, ev in enumerate(medicion.eventos):
            sec_l = ""
            sec_p = ""
            if idx >= 1 and idx - 1 < len(medicion.secciones):
                sec = medicion.secciones[idx - 1]
                sec_l = f"{sec.longitud_km:.4f}"
                sec_p = f"{sec.perdida_dB:.3f}"
            writer.writerow([
                ev.n,
                ev.tipo,
                f"{ev.pos_km:.4f}",
                "" if ev.perdida_dB is None else f"{ev.perdida_dB:.3f}",
                "" if ev.reflectancia_dB is None else f"{ev.reflectancia_dB:.2f}",
                sec_l,
                sec_p,
            ])
