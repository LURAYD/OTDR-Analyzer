from __future__ import annotations

import os
import re
from pypdf import PdfReader

from imloptic.extraccion.viavi import _agrupar_por_y, _extraer_tokens_xy, _fusionar_tildes
from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import (
    NUM_RE,
    clasificar_evento_por_valores,
    limpiar_texto,
    parsear_numero,
    parsear_numero_con_estimado,
    pulso_a_ns,
)

SINONIMOS_ENCABEZADO = {
    "n": ("no", "n.", "n.°", "n.º", "#", "event", "evento", "idx"),
    "pos": ("loc", "dist", "distancia", "position", "pos", "pos./l."),
    "perdida": ("loss", "pérdida", "perdida", "aten", "splice"),
    "refl": ("refl", "reflect", "reflectancia", "reflectance"),
    "pend": ("att.", "atenuación", "pend", "slope", "db/km"),
    "acum": ("cumul", "acum", "pérd. t", "total"),
}


def _identificar_col(texto: str) -> str | None:
    t = texto.strip().lower()
    for clave, sins in SINONIMOS_ENCABEZADO.items():
        if any(s in t for s in sins):
            return clave
    return None


def extraer_generico_xy(ruta: str, reader: PdfReader | None = None) -> list[Medicion]:
    """
    Extractor heurístico universal por coordenadas 2D para formatos PDF desconocidos.
    Si no logra reconstruir al menos 2 eventos válidos, retorna [].
    """
    try:
        if reader is None:
            reader = PdfReader(ruta)
    except Exception:
        return []

    texto_completo = "\n".join(limpiar_texto(p.extract_text() or "") for p in reader.pages)

    m_lam = re.search(r"\b(1310|1550|1625|1490)\s*nm", texto_completo)
    lambda_nm = int(m_lam.group(1)) if m_lam else 1550

    m_pulso = re.search(rf"(?:Pulse|Pulso|AP)\s*[:=]?\s*({NUM_RE})\s*(ns|\u00b5s|us)", texto_completo, re.I)
    pulso_ns = pulso_a_ns(parsear_numero(m_pulso.group(1)) or 0.0, m_pulso.group(2)) if m_pulso else 0.0

    m_alc = re.search(rf"(?:Range|Alcance|Dist)\s*[:=]?\s*({NUM_RE})\s*km", texto_completo, re.I)
    alcance_km = parsear_numero(m_alc.group(1)) or 0.0 if m_alc else 0.0

    m_ior = re.search(rf"(?:IOR|IR|Group\s*index)\s*[:=]?\s*({NUM_RE})", texto_completo, re.I)
    ior = parsear_numero(m_ior.group(1)) or 1.467 if m_ior else 1.467

    eventos_raw: list[dict] = []
    for pag in reader.pages:
        filas = _agrupar_por_y(_extraer_tokens_xy(pag), tol_y=4.0)
        mapa_cols: dict[str, float] = {}
        idx_enc = None
        for idx_f, f in enumerate(filas):
            hits: dict[str, float] = {}
            for t in f:
                c = _identificar_col(t["text"])
                if c and c not in hits:
                    hits[c] = t["xc"]
            if "pos" in hits and ("perdida" in hits or "refl" in hits):
                mapa_cols = hits
                idx_enc = idx_f
                break

        if idx_enc is None:
            continue

        for f in filas[idx_enc + 1 :]:
            f_limpia = _fusionar_tildes(f)
            vals_col: dict[str, tuple[float | None, bool]] = {}
            tipo_txt = ""
            for t in f_limpia:
                v, est = parsear_numero_con_estimado(t["text"])
                if v is None:
                    if not any(ch.isdigit() for ch in t["text"]):
                        tipo_txt += (" " + t["text"])
                    continue
                col = min(mapa_cols.keys(), key=lambda k: abs(mapa_cols[k] - t["xc"]))
                vals_col[col] = (v, est)
            if "pos" in vals_col:
                pos_v = vals_col["pos"][0]
                if pos_v is None:
                    continue
                n_v = int(round(vals_col["n"][0])) if "n" in vals_col and vals_col["n"][0] is not None else len(eventos_raw) + 1
                p_v, p_est = vals_col.get("perdida", (None, False))
                r_v, r_est = vals_col.get("refl", (None, False))
                eventos_raw.append({
                    "n": n_v,
                    "pos_km": float(pos_v),
                    "perdida_dB": p_v,
                    "perdida_estimada": p_est,
                    "reflectancia_dB": r_v,
                    "reflectancia_estimada": r_est,
                    "tipo_orig": tipo_txt.strip() or "Genérico",
                })

    if len(eventos_raw) < 2:
        return []

    total_ev = len(eventos_raw)
    eventos: list[Evento] = []
    for idx, ev in enumerate(eventos_raw):
        tipo_norm = clasificar_evento_por_valores(
            ev["tipo_orig"],
            ev["n"],
            total_ev,
            ev["perdida_dB"],
            ev["reflectancia_dB"],
            es_ultimo=(idx == total_ev - 1),
        )
        eventos.append(
            Evento(
                n=ev["n"],
                tipo=tipo_norm,
                pos_km=ev["pos_km"],
                perdida_dB=ev["perdida_dB"],
                reflectancia_dB=ev["reflectancia_dB"],
                tipo_original=ev["tipo_orig"],
                perdida_estimada=ev["perdida_estimada"],
                reflectancia_estimada=ev["reflectancia_estimada"],
            )
        )

    secciones: list[Seccion] = []
    for i in range(1, len(eventos)):
        l_km = max(0.0, eventos[i].pos_km - eventos[i - 1].pos_km)
        pend = 0.22
        secciones.append(
            Seccion(
                inicio_km=eventos[i - 1].pos_km,
                fin_km=eventos[i].pos_km,
                longitud_km=l_km,
                perdida_dB=pend * l_km,
                pendiente_dB_km=pend,
            )
        )

    longitud_km = eventos[-1].pos_km
    perd_total = sum(s.perdida_dB for s in secciones) + sum(e.perdida_dB or 0.0 for e in eventos[1:-1])

    return [
        Medicion(
            formato="generico_xy",
            equipo="Genérico (Extracción 2D)",
            serie="",
            fecha="",
            calibracion=None,
            lambda_nm=lambda_nm,
            pulso_ns=pulso_ns,
            alcance_km=alcance_km,
            ior=ior,
            longitud_km=longitud_km,
            perdida_tramo_dB=round(perd_total, 3),
            orl_dB=None,
            archivo_origen=os.path.basename(ruta),
            eventos=eventos,
            secciones=secciones,
        )
    ]
