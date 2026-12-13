from __future__ import annotations

import json
import os
from typing import Optional

from imloptic.modelo import Observacion


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


class CatalogoObservaciones:
    """Carga plantillas de observaciones desde JSON externo (Regla R1 y 3.4)."""

    def __init__(self, ruta_json: str | None = None) -> None:
        if ruta_json is None:
            base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            ruta_json = os.path.join(base, "config", "observaciones.json")
        with open(ruta_json, "r", encoding="utf-8") as f:
            self._plantillas: dict[str, dict] = json.load(f)

    def crear(
        self,
        codigo: str,
        pos_km: Optional[float] = None,
        clausula_override: Optional[str] = None,
        **kwargs,
    ) -> Observacion:
        meta = self._plantillas.get(
            codigo,
            {
                "clausula": "—",
                "severidad": "INFORMATIVO",
                "plantilla": f"[{codigo}] Observación sin plantilla.",
            },
        )
        datos = _SafeDict(**kwargs)
        if pos_km is not None and "pos" not in datos:
            datos["pos"] = f"{pos_km:.3f}"
        texto = meta["plantilla"].format_map(datos)
        return Observacion(
            codigo=codigo,
            clausula=clausula_override or meta.get("clausula", "—"),
            texto=texto,
            severidad=meta.get("severidad", "INFORMATIVO"),
            pos_km=pos_km,
        )
