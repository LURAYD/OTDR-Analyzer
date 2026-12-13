from __future__ import annotations

import os
import struct
from imloptic.modelo import Evento, Medicion, Seccion
from imloptic.normalizacion import C_KM_POR_S, clasificar_evento_por_valores


def _leer_cstr(data: bytes, offset: int) -> tuple[str, int]:
    fin = data.find(b"\x00", offset)
    if fin == -1:
        return "", len(data)
    return data[offset:fin].decode("latin-1", errors="replace"), fin + 1


def cargar_sor(ruta: str) -> list[Medicion]:
    """
    Lector binario puro en Python para archivos Telcordia SR-4731 (.sor).
    Extrae cabecera Map, bloques GenParams, FxdParams, KeyEvents y DataPts.
    """
    with open(ruta, "rb") as f:
        data = f.read()

    if len(data) < 20:
        raise ValueError("Archivo .sor demasiado corto o vacío.")

    # Buscar bloques conocidos en el mapa Telcordia SR-4731
    idx_map = data.find(b"Map\x00")
    pos = 0
    if idx_map != -1 and idx_map < 16:
        pos = idx_map + 4
        # version (uint16), map_size (uint32), num_blocks (uint16)
        _ver, _map_size, num_blocks = struct.unpack_from("<HIH", data, pos)
        pos += 8
        bloques: list[tuple[str, int]] = []
        for _ in range(num_blocks):
            nombre, pos = _leer_cstr(data, pos)
            _bver, bsize = struct.unpack_from("<HI", data, pos)
            pos += 6
            bloques.append((nombre, bsize))
    else:
        raise ValueError("Encabezado Map Telcordia SR-4731 no encontrado.")

    # Ubicar offsets de cada bloque
    cur = _map_size
    offsets: dict[str, tuple[int, int]] = {}
    for nombre, bsize in bloques:
        offsets[nombre] = (cur, bsize)
        cur += bsize

    # Defaults
    lambda_nm = 1550
    ior = 1.467
    pulso_ns = 0.0
    alcance_km = 0.0
    fibra = ""
    cable = ""
    equipo = "OTDR (.sor)"
    serie = ""

    if "GenParams" in offsets:
        o, sz = offsets["GenParams"]
        p = o
        if data[p : p + 10] == b"GenParams\x00":
            p += 10
        # Saltar idioma (2 bytes)
        p += 2
        cable, p = _leer_cstr(data, p)
        fibra, p = _leer_cstr(data, p)
        if p + 2 <= o + sz:
            _ft, p = struct.unpack_from("<H", data, p)[0], p + 2
        if p + 2 <= o + sz:
            lambda_nm = struct.unpack_from("<H", data, p)[0]
            p += 2

    if "SupParams" in offsets:
        o, sz = offsets["SupParams"]
        p = o
        if data[p : p + 10] == b"SupParams\x00":
            p += 10
        _sup, p = _leer_cstr(data, p)
        equipo, p = _leer_cstr(data, p)
        serie, p = _leer_cstr(data, p)

    if "FxdParams" in offsets:
        o, sz = offsets["FxdParams"]
        p = o
        if data[p : p + 10] == b"FxdParams\x00":
            p += 10
        if p + 26 <= o + sz:
            _ts, _dist_unit = struct.unpack_from("<I2s", data, p)
            p += 6
            _wl, _aw, num_pulses = struct.unpack_from("<HiH", data, p)
            p += 8
            if num_pulses >= 1 and p + 2 <= o + sz:
                pulso_ns = float(struct.unpack_from("<H", data, p)[0])
                p += 2 * num_pulses
            # Saltar data spacing (4*n) y num data pts (4*n)
            p += 8 * num_pulses
            if p + 4 <= o + sz:
                ior = struct.unpack_from("<I", data, p)[0] / 100000.0
                p += 4

    eventos: list[Evento] = []
    secciones: list[Seccion] = []
    perdida_tramo = 0.0
    orl_dB = None

    if "KeyEvents" in offsets:
        o, sz = offsets["KeyEvents"]
        p = o
        if data[p : p + 10] == b"KeyEvents\x00":
            p += 10
        if p + 2 <= o + sz:
            n_ev = struct.unpack_from("<H", data, p)[0]
            p += 2
            factor_dist_km = (C_KM_POR_S / (2.0 * ior)) * 1e-10
            raw_ev = []
            for _ in range(n_ev):
                if p + 22 > o + sz:
                    break
                ev_num, dist_100ps, slope_001, splice_001, refl_001 = struct.unpack_from("<HIhhh", data, p)
                p += 14
                ev_code = data[p : p + 6].decode("latin-1", errors="replace")
                p += 6
                # Saltar loss_meas_tech, marker_locs (5*4 bytes en v2) o comment
                if data[o : o + 10] == b"KeyEvents\x00":
                    p += 20
                comment, p = _leer_cstr(data, p)
                pos_km = dist_100ps * factor_dist_km
                perd = splice_001 / 1000.0 if splice_001 != 0 else None
                refl = refl_001 / 1000.0 if refl_001 < 0 else None
                pend = slope_001 / 1000.0
                raw_ev.append((ev_num, pos_km, perd, refl, pend, ev_code, comment))

            for idx, (ev_num, pos_km, perd, refl, pend, ev_code, _c) in enumerate(raw_ev):
                tipo_norm = clasificar_evento_por_valores(
                    ev_code, ev_num, len(raw_ev), perd, refl, es_ultimo=(idx == len(raw_ev) - 1)
                )
                eventos.append(
                    Evento(
                        n=ev_num,
                        tipo=tipo_norm,
                        pos_km=pos_km,
                        perdida_dB=perd,
                        reflectancia_dB=refl,
                        tipo_original=ev_code.strip(),
                    )
                )
                if idx >= 1:
                    l_km = max(0.0, pos_km - eventos[idx - 1].pos_km)
                    secciones.append(
                        Seccion(
                            inicio_km=eventos[idx - 1].pos_km,
                            fin_km=pos_km,
                            longitud_km=l_km,
                            perdida_dB=pend * l_km,
                            pendiente_dB_km=pend,
                        )
                    )

    longitud_km = eventos[-1].pos_km if eventos else 0.0
    if perdida_tramo == 0.0:
        perdida_tramo = sum(s.perdida_dB for s in secciones) + sum(
            e.perdida_dB or 0.0 for e in eventos[1:-1]
        )

    return [
        Medicion(
            formato="sor",
            equipo=equipo.strip() or "OTDR (.sor)",
            serie=serie.strip(),
            fecha="",
            calibracion=None,
            lambda_nm=lambda_nm,
            pulso_ns=pulso_ns,
            alcance_km=alcance_km,
            ior=ior,
            longitud_km=longitud_km,
            perdida_tramo_dB=round(perdida_tramo, 3),
            orl_dB=orl_dB,
            fibra=fibra.strip(),
            cable=cable.strip(),
            archivo_origen=os.path.basename(ruta),
            eventos=eventos,
            secciones=secciones,
        )
    ]
