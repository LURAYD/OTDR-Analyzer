from __future__ import annotations

import html
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

from imloptic.modelo import ResultadoEvaluacion

COLOR_ESTADO = {
    "CUMPLE": "#2ea043",
    "CUMPLE (tolerancia)": "#d29922",
    "TOLERANCIA": "#d29922",
    "NO CUMPLE": "#f85149",
    "NO CONCLUYENTE": "#db6d28",
    "NO EVALUABLE": "#7b8494",
    "INFORMATIVO": "#9aa4b2",
}

MARCADOR_TIPO = {
    "inicio": "s",
    "empalme": "o",
    "ganancia": "^",
    "conector": "D",
    "fin": "s",
    "fin_alcance": "X",
}

ETIQUETA_TIPO = {
    "inicio": "INICIO",
    "empalme": "EMPALME",
    "ganancia": "GANANCIA",
    "conector": "CONECTOR",
    "fin": "FIN",
    "fin_alcance": "FIN ALC.",
}


def _sugerencia_corta_evento(ev) -> str:
    if ev.estado not in ("NO CUMPLE", "NO CONCLUYENTE"):
        return ""
    cods = {o.codigo for o in ev.observaciones}
    if "OBS-C03" in cods:
        return "Rev. pulido / limpiar"
    if "OBS-C01" in cods or "OBS-C02" in cods:
        return "Limpiar / cambiar pigtail"
    if "OBS-E07" in cods:
        return "Sin fusión · revisar"
    if "OBS-E05" in cods:
        return "Medir B→A (8.1.5)"
    if "OBS-E06" in cods:
        return "Revisar par A↔B"
    if "OBS-E04" in cods:
        return "Intervenir daño/curva"
    if "OBS-E03" in cods:
        return "Rev. bandeja / fusionar"
    if "OBS-E02" in cods:
        return "Rehacer fusión"
    if "OBS-E01" in cods:
        return "Validar A↔B / reempalmar"
    if ev.tipo == "fin_alcance":
        return "Aumentar alcance ≥2×L"
    return "Revisar no conformidad"


def _icono_evento_svg(tipo: str, x: float, y: float, color: str, bg: str, fg: str, alerta: bool) -> str:
    partes: list[str] = []
    if alerta:
        partes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="16" fill="{color}" fill-opacity="0.16" '
            f'stroke="{color}" stroke-width="1.2" stroke-dasharray="3 2"/>'
        )

    if tipo == "inicio":
        partes.append(
            f'<rect x="{x - 16:.1f}" y="{y - 11:.1f}" width="24" height="22" rx="4" '
            f'fill="{color}" stroke="{fg}" stroke-width="1.4"/>'
        )
        partes.append(
            f'<text x="{x - 4:.1f}" y="{y + 3:.1f}" text-anchor="middle" font-size="7.5" '
            f'font-weight="700" fill="#ffffff">TX</text>'
        )
        partes.append(
            f'<polygon points="{x + 8:.1f},{y - 5:.1f} {x + 15:.1f},{y:.1f} {x + 8:.1f},{y + 5:.1f}" '
            f'fill="{fg}"/>'
        )
    elif tipo == "conector":
        partes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11.5" fill="{bg}" stroke="{color}" stroke-width="2.0"/>'
        )
        # Símbolo óptico de conector acoplado >|<
        partes.append(
            f'<polygon points="{x - 8:.1f},{y - 5.5:.1f} {x - 1.5:.1f},{y:.1f} {x - 8:.1f},{y + 5.5:.1f}" fill="{color}"/>'
        )
        partes.append(
            f'<polygon points="{x + 8:.1f},{y - 5.5:.1f} {x + 1.5:.1f},{y:.1f} {x + 8:.1f},{y + 5.5:.1f}" fill="{color}"/>'
        )
        partes.append(
            f'<line x1="{x:.1f}" y1="{y - 7:.1f}" x2="{x:.1f}" y2="{y + 7:.1f}" stroke="{fg}" stroke-width="1.6"/>'
        )
    elif tipo == "ganancia":
        partes.append(
            f'<polygon points="{x:.1f},{y - 12:.1f} {x + 11.5:.1f},{y + 9:.1f} {x - 11.5:.1f},{y + 9:.1f}" '
            f'fill="{color}" stroke="{fg}" stroke-width="1.3"/>'
        )
        partes.append(
            f'<line x1="{x:.1f}" y1="{y - 3:.1f}" x2="{x:.1f}" y2="{y + 5:.1f}" stroke="#ffffff" stroke-width="1.8"/>'
        )
        partes.append(
            f'<line x1="{x - 4:.1f}" y1="{y + 1:.1f}" x2="{x + 4:.1f}" y2="{y + 1:.1f}" stroke="#ffffff" stroke-width="1.8"/>'
        )
    elif tipo == "fin":
        partes.append(
            f'<rect x="{x - 9:.1f}" y="{y - 11:.1f}" width="18" height="22" rx="4" '
            f'fill="{bg}" stroke="{color}" stroke-width="2.0"/>'
        )
        partes.append(
            f'<line x1="{x + 2:.1f}" y1="{y - 7:.1f}" x2="{x + 2:.1f}" y2="{y + 7:.1f}" stroke="{color}" stroke-width="2.6"/>'
        )
        partes.append(
            f'<circle cx="{x - 3:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>'
        )
    elif tipo == "fin_alcance":
        partes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11.5" fill="{color}" stroke="{fg}" stroke-width="1.4"/>'
        )
        partes.append(
            f'<line x1="{x - 5:.1f}" y1="{y - 5:.1f}" x2="{x + 5:.1f}" y2="{y + 5:.1f}" stroke="#ffffff" stroke-width="2.2"/>'
        )
        partes.append(
            f'<line x1="{x + 5:.1f}" y1="{y - 5:.1f}" x2="{x - 5:.1f}" y2="{y + 5:.1f}" stroke="#ffffff" stroke-width="2.2"/>'
        )
    else:
        # Empalme por fusión: círculo con cruz de soldadura óptica
        partes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9.5" fill="{bg}" stroke="{color}" stroke-width="2.4"/>'
        )
        partes.append(
            f'<line x1="{x - 5:.1f}" y1="{y - 5:.1f}" x2="{x + 5:.1f}" y2="{y + 5:.1f}" stroke="{color}" stroke-width="1.8"/>'
        )
        partes.append(
            f'<line x1="{x + 5:.1f}" y1="{y - 5:.1f}" x2="{x - 5:.1f}" y2="{y + 5:.1f}" stroke="{color}" stroke-width="1.8"/>'
        )
        partes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="{fg}"/>'
        )

    return "\n  ".join(partes)


def _calcular_posiciones_x(
    eventos,
    escala_proporcional: bool,
    margen_x: float,
    paso_uniforme: float,
) -> tuple[list[float], float]:
    n = len(eventos)
    if n == 0:
        return [], 1080.0
    if n == 1:
        return [540.0], 1080.0

    if not escala_proporcional:
        xs = [margen_x + i * paso_uniforme for i in range(n)]
        ancho = max(1080.0, xs[-1] + margen_x)
        if ancho > xs[-1] + margen_x:
            span = ancho - 2 * margen_x
            xs = [margen_x + span * (i / (n - 1)) for i in range(n)]
        return xs, ancho

    p_min = min(e.pos_km for e in eventos)
    p_max = max(e.pos_km for e in eventos)
    rango = max(p_max - p_min, 1e-6)
    span_base = max(920.0, (n - 1) * paso_uniforme)
    xs = [margen_x + ((e.pos_km - p_min) / rango) * span_base for e in eventos]

    # Relajación suave para garantizar separación visual mínima entre iconos muy cercanos
    min_gap = 64.0
    for i in range(1, n):
        if xs[i] - xs[i - 1] < min_gap:
            xs[i] = xs[i - 1] + min_gap

    ancho = max(1080.0, xs[-1] + margen_x)
    return xs, ancho


def _asignar_niveles(centros: list[float], anchos: list[float], holgura: float = 12.0) -> list[int]:
    """Asigna niveles verticales (0, 1, 2, ...) sin solapamiento horizontal."""
    borde_derecho: list[float] = []
    niveles: list[int] = []
    for cx, w in zip(centros, anchos):
        izq = cx - w / 2.0
        der = cx + w / 2.0
        elegido = None
        for idx, fin_prev in enumerate(borde_derecho):
            if izq >= fin_prev + holgura:
                elegido = idx
                borde_derecho[idx] = der
                break
        if elegido is None:
            elegido = len(borde_derecho)
            borde_derecho.append(der)
        niveles.append(elegido)
    return niveles


def generar_unifilar_svg_texto(
    resultado: ResultadoEvaluacion,
    tema_oscuro: bool = False,
    escala_proporcional: bool = False,
    mostrar_detalle: bool = True,
    mostrar_recomendaciones: bool = False,
    fuente: str = "Calibri",
) -> str:
    """
    Genera el código SVG vectorial puro del Mapa Unifilar Óptico (esquema del enlace)
    a partir de un ResultadoEvaluacion. Totalmente escalable sin pixelación.
    """
    med = resultado.medicion
    eventos = med.eventos
    secciones = med.secciones

    if tema_oscuro:
        bg = "#1b1d21"
        panel_bg = "#24272d"
        card_bg = "#252930"
        border = "#3a3f4b"
        fg = "#e6edf3"
        sub_fg = "#9aa4b2"
        ruler_fg = "#6e7887"
        core_glow = "#ffffff"
    else:
        bg = "#ffffff"
        panel_bg = "#f4f7fb"
        card_bg = "#ffffff"
        border = "#d0d7de"
        fg = "#182536"
        sub_fg = "#526071"
        ruler_fg = "#7b8794"
        core_glow = "#ffffff"

    margen_x = 114.0
    paso_x = 176.0 if (mostrar_detalle or mostrar_recomendaciones) else 144.0
    xs, ancho = _calcular_posiciones_x(eventos, escala_proporcional, margen_x, paso_x)

    # Preparar tarjetas de eventos arriba de la fibra
    card_w = 160.0 if (mostrar_detalle or mostrar_recomendaciones) else 130.0
    cards_info = []
    for i, ev in enumerate(eventos):
        alerta = ev.estado in ("NO CUMPLE", "NO CONCLUYENTE")
        sug = _sugerencia_corta_evento(ev) if (mostrar_recomendaciones and alerta) else ""
        tiene_refl = mostrar_detalle and (ev.reflectancia_dB is not None)
        h = 56.0
        if mostrar_detalle:
            h += 15.0
        if tiene_refl:
            h += 14.0
        if sug:
            h += 18.0
        cards_info.append((ev, xs[i], card_w, h, sug, alerta))

    niveles_ev = _asignar_niveles([c[1] for c in cards_info], [c[2] for c in cards_info], holgura=14.0)
    max_nivel_ev = max(niveles_ev, default=0)
    altura_nivel_ev = 104.0 if (mostrar_detalle or mostrar_recomendaciones) else 74.0

    y_header_h = 76.0
    y_cards_top = y_header_h + 18.0
    zona_cards_h = (max_nivel_ev + 1) * altura_nivel_ev
    y_linea = y_cards_top + zona_cards_h + 40.0

    # Preparar tarjetas de secciones debajo de la fibra
    sec_centros: list[float] = []
    sec_anchos: list[float] = []
    sec_datos = []
    for i, sec in enumerate(secciones):
        if i + 1 >= len(xs):
            break
        xm = 0.5 * (xs[i] + xs[i + 1])
        sec_centros.append(xm)
        sec_anchos.append(144.0)
        sec_datos.append((i, sec, xs[i], xs[i + 1], xm))

    niveles_sec = _asignar_niveles(sec_centros, sec_anchos, holgura=12.0)
    max_nivel_sec = max(niveles_sec, default=0)
    altura_nivel_sec = 46.0
    y_sec_base = y_linea + 28.0
    y_ruler = y_sec_base + (max_nivel_sec + 1) * altura_nivel_sec + 18.0
    y_leyenda = y_ruler + 34.0
    alto = y_leyenda + 44.0

    color_ver = "#2ea043" if resultado.veredicto_base == "EN BUENAS CONDICIONES" else "#f85149"
    modo_txt = "Escala proporcional (km)" if escala_proporcional else "Vista LinkMap uniforme"
    orl_txt = f" · ORL {med.orl_dB:.1f} dB" if med.orl_dB is not None else ""
    veredicto_txt = html.escape(resultado.veredicto)
    badge_w = max(210.0, len(resultado.veredicto) * 8.2 + 34.0)
    # Garantizar ancho mínimo y zona de exclusión para que título y subtítulo nunca choquen con el badge
    ancho = max(ancho, badge_w + 560.0)
    disp_izq = max(260.0, ancho - badge_w - 64.0)
    max_ch_tit = max(18, int((disp_izq - 220.0) / 8.2))
    nombre_raw = med.archivo_origen or med.equipo or "Enlace OTDR"
    if len(nombre_raw) > max_ch_tit:
        nombre_raw = nombre_raw[: max_ch_tit - 1].rstrip() + "…"
    titulo_izq = html.escape(nombre_raw)
    sub_raw = (
        f"{med.lambda_nm} nm  ·  Pulso {med.pulso_ns:.0f} ns  ·  L = {med.longitud_km:.4f} km  ·  "
        f"Pérdida = {med.perdida_tramo_dB:.3f} dB  ·  {resultado.empalmes_total} empalmes{orl_txt}  ·  {modo_txt}"
    )
    max_ch_sub = max(24, int(disp_izq / 6.0))
    if len(sub_raw) > max_ch_sub:
        sub_raw = sub_raw[: max_ch_sub - 1].rstrip() + "…"
    subtitulo = html.escape(sub_raw)

    fuente_svg = html.escape(f"{fuente}, Arial, sans-serif")
    partes: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.1f} {alto:.1f}" '
        f'width="{ancho:.0f}" height="{alto:.0f}" font-family="{fuente_svg}">',
        f'  <defs><clipPath id="clip_hdr_izq"><rect x="30" y="0" width="{disp_izq:.1f}" height="{y_header_h:.1f}"/></clipPath></defs>',
        f'  <rect x="0" y="0" width="{ancho:.1f}" height="{alto:.1f}" fill="{bg}"/>',
        # Encabezado
        f'  <rect x="0" y="0" width="{ancho:.1f}" height="{y_header_h:.1f}" fill="{panel_bg}"/>',
        f'  <line x1="0" y1="{y_header_h:.1f}" x2="{ancho:.1f}" y2="{y_header_h:.1f}" stroke="{border}" stroke-width="1.2"/>',
        f'  <rect x="20" y="16" width="5" height="42" rx="2.5" fill="{color_ver}"/>',
        f'  <g clip-path="url(#clip_hdr_izq)">',
        f'    <text x="34" y="34" font-size="14.5" font-weight="700" fill="{fg}">'
        f'<tspan font-weight="900">IMLOptic</tspan> · Mapa Unifilar Óptico  —  {titulo_izq}</text>',
        f'    <text x="34" y="55" font-size="10.5" fill="{sub_fg}">{subtitulo}</text>',
        f'  </g>',
        f'  <rect x="{ancho - badge_w - 20:.1f}" y="20" width="{badge_w:.1f}" height="32" rx="6" fill="{color_ver}"/>',
        f'  <text x="{ancho - badge_w / 2.0 - 20:.1f}" y="40" text-anchor="middle" font-size="10.5" font-weight="700" fill="#ffffff">{veredicto_txt}</text>',
    ]

    # Guías verticales sutiles de eventos hacia la regla de distancia
    for i, ev in enumerate(eventos):
        x = xs[i]
        partes.append(
            f'  <line x1="{x:.1f}" y1="{y_linea + 12:.1f}" x2="{x:.1f}" y2="{y_ruler:.1f}" '
            f'stroke="{border}" stroke-width="0.9" stroke-dasharray="2 3" opacity="0.7"/>'
        )

    # Dibujar secciones (tramos de fibra) y sus etiquetas
    for idx_s, (i, sec, x0, x1, xm) in enumerate(sec_datos):
        color = COLOR_ESTADO.get(sec.estado, "#58a6ff")
        grosor = 7.0 if sec.estado == "NO CUMPLE" else 5.5
        partes.append(
            f'  <line x1="{x0:.1f}" y1="{y_linea:.1f}" x2="{x1:.1f}" y2="{y_linea:.1f}" '
            f'stroke="{color}" stroke-width="{grosor:.1f}" stroke-linecap="butt"/>'
        )
        # Núcleo óptico interior sutil
        partes.append(
            f'  <line x1="{x0:.1f}" y1="{y_linea:.1f}" x2="{x1:.1f}" y2="{y_linea:.1f}" '
            f'stroke="{core_glow}" stroke-width="1.2" stroke-opacity="0.45"/>'
        )

        nivel = niveles_sec[idx_s]
        py = y_sec_base + nivel * altura_nivel_sec
        pw, ph = 136.0, 36.0
        px = xm - pw / 2.0
        es_mal = sec.estado == "NO CUMPLE"
        borde_s = color if es_mal or "tolerancia" in sec.estado.lower() else border
        partes.append(
            f'  <line x1="{xm:.1f}" y1="{y_linea + 4:.1f}" x2="{xm:.1f}" y2="{py:.1f}" '
            f'stroke="{borde_s}" stroke-width="0.9" stroke-dasharray="2 2"/>'
        )
        partes.append(
            f'  <rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="5" '
            f'fill="{card_bg}" stroke="{borde_s}" stroke-width="{"1.5" if es_mal else "0.9"}"/>'
        )
        partes.append(
            f'  <rect x="{px:.1f}" y="{py:.1f}" width="4" height="{ph:.1f}" rx="2" fill="{color}"/>'
        )
        partes.append(
            f'  <text x="{xm + 2:.1f}" y="{py + 14:.1f}" text-anchor="middle" font-size="9.5" '
            f'font-weight="600" fill="{fg}">{sec.longitud_km:.2f} km · {sec.perdida_dB:.2f} dB</text>'
        )
        partes.append(
            f'  <text x="{xm + 2:.1f}" y="{py + 27:.1f}" text-anchor="middle" font-size="9.2" '
            f'font-weight="{"700" if es_mal else "500"}" fill="{color if es_mal else sub_fg}">'
            f'{sec.pendiente_dB_km:.3f} dB/km</text>'
        )

    # Dibujar tarjetas de eventos y nodos vectoriales
    for i, (ev, x, cw, ch, sug, alerta) in enumerate(cards_info):
        color = COLOR_ESTADO.get(ev.estado, "#58a6ff")
        nivel = niveles_ev[i]
        # Nivel 0 más cercano a la fibra, niveles mayores más arriba
        cy_bottom = y_linea - 34.0 - nivel * altura_nivel_ev
        cy_top = cy_bottom - ch
        cx_left = max(14.0, min(ancho - cw - 14.0, x - cw / 2.0))

        # Línea conectora desde el nodo hasta la tarjeta
        partes.append(
            f'  <line x1="{x:.1f}" y1="{y_linea - 13:.1f}" x2="{x:.1f}" y2="{cy_bottom:.1f}" '
            f'stroke="{color if alerta else border}" stroke-width="{"1.5" if alerta else "1.0"}" '
            f'stroke-dasharray="{"none" if alerta else "3 2"}"/>'
        )

        # Tarjeta vectorial del evento
        partes.append(
            f'  <rect x="{cx_left:.1f}" y="{cy_top:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="6" '
            f'fill="{card_bg}" stroke="{color if alerta else border}" stroke-width="{"1.8" if alerta else "1.0"}"/>'
        )
        partes.append(
            f'  <rect x="{cx_left:.1f}" y="{cy_top:.1f}" width="{cw:.1f}" height="4" rx="2" fill="{color}"/>'
        )

        tipo_lbl = html.escape(ETIQUETA_TIPO.get(ev.tipo, ev.tipo.upper()))
        partes.append(
            f'  <text x="{cx_left + 8:.1f}" y="{cy_top + 18:.1f}" font-size="9.5" font-weight="700" '
            f'fill="{color if alerta else fg}">#{ev.n} {tipo_lbl}</text>'
        )
        partes.append(
            f'  <text x="{cx_left + cw - 8:.1f}" y="{cy_top + 18:.1f}" text-anchor="end" font-size="8.8" '
            f'font-family="Consolas, monospace" fill="{sub_fg}">{ev.pos_km:.3f} km</text>'
        )

        linea_y = cy_top + 33.0
        perd_txt = f"{ev.perdida_dB:+.3f} dB" if ev.perdida_dB is not None else "—"
        partes.append(
            f'  <text x="{cx_left + 8:.1f}" y="{linea_y:.1f}" font-size="9.5" font-family="Consolas, monospace" '
            f'font-weight="{"700" if alerta else "600"}" fill="{color if alerta else fg}">P: {perd_txt}</text>'
        )

        if mostrar_detalle:
            est_corto = html.escape(ev.estado.replace("CUMPLE (tolerancia)", "TOLERANCIA") or "INFO")
            linea_y += 14.0
            partes.append(
                f'  <text x="{cx_left + 8:.1f}" y="{linea_y:.1f}" font-size="8.3" font-weight="600" '
                f'fill="{color}">● {est_corto}</text>'
            )
            if ev.reflectancia_dB is not None:
                linea_y += 13.0
                partes.append(
                    f'  <text x="{cx_left + 8:.1f}" y="{linea_y:.1f}" font-size="8.6" '
                    f'font-family="Consolas, monospace" fill="{sub_fg}">R: {ev.reflectancia_dB:.1f} dB</text>'
                )

        if sug:
            linea_y += 15.0
            partes.append(
                f'  <rect x="{cx_left + 6:.1f}" y="{linea_y - 11.0:.1f}" width="{cw - 12:.1f}" height="15" rx="3" '
                f'fill="{color}" fill-opacity="0.16"/>'
            )
            partes.append(
                f'  <text x="{cx_left + 10:.1f}" y="{linea_y:.1f}" font-size="8.0" font-weight="600" '
                f'fill="{color}">➜ {html.escape(sug)}</text>'
            )

        # Icono vectorial sobre la fibra
        partes.append("  " + _icono_evento_svg(ev.tipo, x, y_linea, color, bg, fg, alerta))

    # Regla de distancia inferior
    if xs:
        partes.append(
            f'  <line x1="{xs[0]:.1f}" y1="{y_ruler:.1f}" x2="{xs[-1]:.1f}" y2="{y_ruler:.1f}" '
            f'stroke="{ruler_fg}" stroke-width="1.1"/>'
        )
        ultimo_tick_x = -999.0
        for i, ev in enumerate(eventos):
            x = xs[i]
            partes.append(
                f'  <line x1="{x:.1f}" y1="{y_ruler - 4:.1f}" x2="{x:.1f}" y2="{y_ruler + 4:.1f}" '
                f'stroke="{ruler_fg}" stroke-width="1.1"/>'
            )
            if x - ultimo_tick_x >= 52.0 or i == len(eventos) - 1:
                partes.append(
                    f'  <text x="{x:.1f}" y="{y_ruler + 16:.1f}" text-anchor="middle" font-size="8.5" '
                    f'font-family="Consolas, monospace" fill="{sub_fg}">{ev.pos_km:.2f} km</text>'
                )
                ultimo_tick_x = x

    # Barra de leyenda vectorial
    partes.append(
        f'  <rect x="20" y="{y_leyenda:.1f}" width="{ancho - 40:.1f}" height="30" rx="6" '
        f'fill="{panel_bg}" stroke="{border}" stroke-width="0.9"/>'
    )
    items_leyenda = [
        ("#2ea043", "CUMPLE"),
        ("#d29922", "TOLERANCIA (7.1)"),
        ("#f85149", "NO CUMPLE"),
        ("#db6d28", "NO CONCLUYENTE"),
        ("#7b8494", "NO EVALUABLE"),
        ("#9aa4b2", "INFORMATIVO"),
    ]
    lx = 36.0
    ly = y_leyenda + 19.0
    for col, lbl in items_leyenda:
        partes.append(f'  <rect x="{lx:.1f}" y="{y_leyenda + 10:.1f}" width="11" height="11" rx="2.5" fill="{col}"/>')
        partes.append(f'  <text x="{lx + 16:.1f}" y="{ly:.1f}" font-size="9.0" fill="{fg}">{lbl}</text>')
        lx += 34.0 + len(lbl) * 7.4

    # Simbología compacta a la derecha de la leyenda
    sim_txt = "Símbolos:  [TX] Inicio   ○× Empalme   >|< Conector   △ Ganancia   ■| Fin"
    partes.append(
        f'  <text x="{ancho - 34:.1f}" y="{ly:.1f}" text-anchor="end" font-size="8.8" fill="{sub_fg}">'
        f'{html.escape(sim_txt)}</text>'
    )

    partes.append("</svg>")
    return "\n".join(partes)


def generar_unifilar_svg(
    resultado: ResultadoEvaluacion,
    ruta_svg: str,
    tema_oscuro: bool = False,
    escala_proporcional: bool = False,
    mostrar_detalle: bool = True,
    mostrar_recomendaciones: bool = False,
    fuente: str = "Calibri",
) -> str:
    """
    Genera y guarda el Mapa Unifilar Óptico en formato SVG vectorial puro.
    Devuelve la ruta absoluta del archivo SVG generado.
    """
    os.makedirs(os.path.dirname(os.path.abspath(ruta_svg)), exist_ok=True)
    svg = generar_unifilar_svg_texto(
        resultado,
        tema_oscuro=tema_oscuro,
        escala_proporcional=escala_proporcional,
        mostrar_detalle=mostrar_detalle,
        mostrar_recomendaciones=mostrar_recomendaciones,
        fuente=fuente,
    )
    with open(ruta_svg, "w", encoding="utf-8") as f:
        f.write(svg)
    return os.path.abspath(ruta_svg)


def generar_unifilar_png(
    resultado: ResultadoEvaluacion,
    ruta_png: str,
    tema_oscuro: bool = False,
) -> str:
    """
    Genera el Mapa Unifilar Óptico en PNG de alta resolución (compatible con PDF/Excel y CLI).
    Devuelve la ruta absoluta del PNG generado.
    """
    med = resultado.medicion
    eventos = med.eventos
    secciones = med.secciones

    os.makedirs(os.path.dirname(os.path.abspath(ruta_png)), exist_ok=True)

    bg = "#1e1f22" if tema_oscuro else "#ffffff"
    fg = "#e6edf3" if tema_oscuro else "#1f2328"
    sub_fg = "#8b949e" if tema_oscuro else "#57606a"

    n_ev = max(len(eventos), 2)
    ancho = max(12.5, min(22.0, 1.18 * n_ev))
    fig, ax = plt.subplots(figsize=(ancho, 4.9), dpi=160)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    xs = list(range(len(eventos)))
    y_linea = 0.0

    for i, sec in enumerate(secciones):
        if i + 1 >= len(xs):
            break
        x0, x1 = xs[i], xs[i + 1]
        color = COLOR_ESTADO.get(sec.estado, "#58a6ff")
        ax.plot([x0, x1], [y_linea, y_linea], color=color, linewidth=4.5, solid_capstyle="butt", zorder=2)

        xm = 0.5 * (x0 + x1)
        etiqueta_sec = f"{sec.longitud_km:.2f} km\n{sec.pendiente_dB_km:.3f} dB/km"
        y_off = -0.34 if (i % 2 == 0) else -0.62
        ax.text(
            xm,
            y_off,
            etiqueta_sec,
            ha="center",
            va="top",
            fontsize=7.2,
            color=color if sec.estado == "NO CUMPLE" else sub_fg,
            fontweight="bold" if sec.estado == "NO CUMPLE" else "normal",
        )

    for i, ev in enumerate(eventos):
        x = xs[i]
        color = COLOR_ESTADO.get(ev.estado, "#58a6ff")
        marker = MARCADOR_TIPO.get(ev.tipo, "o")
        size = 115 if ev.tipo in ("inicio", "fin", "fin_alcance", "conector") else 85

        ax.scatter([x], [y_linea], s=size, c=color, marker=marker, edgecolors=fg, linewidths=1.0, zorder=4)

        y_top = 0.30 if (i % 2 == 0) else 0.72
        ax.plot([x, x], [0.06, y_top - 0.04], color=sub_fg, linewidth=0.7, linestyle=":", zorder=1)

        perd_txt = f"{ev.perdida_dB:+.3f} dB" if ev.perdida_dB is not None else "—"
        refl_txt = f"\nR:{ev.reflectancia_dB:.1f} dB" if ev.reflectancia_dB is not None else ""
        etiqueta_ev = f"#{ev.n} {ev.tipo.upper()}\n{ev.pos_km:.3f} km\n{perd_txt}{refl_txt}"

        ax.text(
            x,
            y_top,
            etiqueta_ev,
            ha="center",
            va="bottom",
            fontsize=7.0,
            color=color if ev.estado == "NO CUMPLE" else fg,
            fontweight="bold" if ev.estado == "NO CUMPLE" else "normal",
            bbox=dict(
                boxstyle="round,pad=0.22",
                facecolor=bg,
                edgecolor=color,
                linewidth=0.9 if ev.estado == "NO CUMPLE" else 0.5,
                alpha=0.92,
            ),
        )

    color_ver = "#2ea043" if resultado.veredicto_base == "EN BUENAS CONDICIONES" else "#f85149"
    # Encabezado en dos niveles separados del badge de veredicto para impedir cualquier solapamiento
    nombre_arc = med.archivo_origen or med.equipo or "Enlace OTDR"
    max_arc = max(24, int(ancho * 4.2))
    if len(nombre_arc) > max_arc:
        nombre_arc = nombre_arc[: max_arc - 1].rstrip() + "…"
    titulo_linea1 = f"IMLOptic · Mapa Unifilar Óptico  |  {nombre_arc}"
    sub_linea2 = (
        f"{med.lambda_nm} nm · Pulso {med.pulso_ns:.0f} ns · L = {med.longitud_km:.3f} km · "
        f"Pérd = {med.perdida_tramo_dB:.3f} dB · {resultado.empalmes_total} empalmes"
    )
    ax.text(
        0.0,
        1.14,
        titulo_linea1,
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=9.6,
        fontweight="bold",
        color=fg,
    )
    ax.text(
        0.0,
        1.05,
        sub_linea2,
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=8.0,
        color=sub_fg,
    )
    ax.text(
        1.0,
        1.12,
        resultado.veredicto,
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.2,
        fontweight="bold",
        color="#ffffff",
        bbox=dict(boxstyle="round,pad=0.32", facecolor=color_ver, edgecolor="none"),
    )

    parches = [
        mpatches.Patch(color="#2ea043", label="CUMPLE"),
        mpatches.Patch(color="#d29922", label="TOLERANCIA (7.1)"),
        mpatches.Patch(color="#f85149", label="NO CUMPLE"),
        mpatches.Patch(color="#db6d28", label="NO CONCLUYENTE (Ganancia)"),
        mpatches.Patch(color="#8b949e", label="NO EVALUABLE (< máx(0.2 km, 2·Δz))"),
        mpatches.Patch(color="#58a6ff", label="INFORMATIVO"),
    ]
    ax.legend(
        handles=parches,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.15),
        ncol=6,
        frameon=False,
        fontsize=7.3,
        labelcolor=fg,
    )

    ax.set_xlim(-0.7, max(len(xs) - 0.3, 1.0))
    ax.set_ylim(-1.10, 1.55)
    ax.axis("off")

    fig.subplots_adjust(top=0.82, bottom=0.14, left=0.02, right=0.98)
    fig.savefig(ruta_png, dpi=160, facecolor=bg, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return os.path.abspath(ruta_png)


def generar_perfil_optico_png(
    resultado: ResultadoEvaluacion,
    ruta_png: str,
    tema_oscuro: bool = False,
) -> str:
    """
    Genera una captura en PNG de alta resolución del Perfil Óptico del enlace
    (curva real SOR o perfil de pérdida acumulada por secciones) con marcas de eventos.
    """
    med = resultado.medicion
    os.makedirs(os.path.dirname(os.path.abspath(ruta_png)), exist_ok=True)

    bg = "#18191c" if tema_oscuro else "#ffffff"
    fg = "#e6edf3" if tema_oscuro else "#1f2328"
    sub_fg = "#9aa4b2" if tema_oscuro else "#57606a"
    grid_c = "#363a42" if tema_oscuro else "#d0d7de"

    es_real = len(med.curva_km) > 0 and len(med.curva_km) == len(med.curva_dB)
    if es_real:
        x, y = list(med.curva_km), list(med.curva_dB)
    else:
        x, y = [], []
        total = 0.0
        for i, ev in enumerate(med.eventos):
            if i and i <= len(med.secciones):
                sec = med.secciones[i - 1]
                total += (
                    sec.perdida_por_niveles_dB
                    if (med.viavi_modo_columna == "pendiente" and sec.perdida_por_niveles_dB is not None)
                    else sec.perdida_dB
                )
            x.append(ev.pos_km)
            y.append(total)
            if 0 < i < len(med.eventos) - 1:
                total += ev.perdida_dB or 0.0
                x.append(ev.pos_km)
                y.append(total)

    fig, ax = plt.subplots(figsize=(11.0, 4.0), dpi=160)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    if x and y:
        ax.plot(x, y, color="#e5e7eb" if tema_oscuro else "#0B3D91", linewidth=2.0, zorder=3, label="Curva SOR" if es_real else "Pérdida acumulada")
        y_min, y_max = min(y), max(y)
        rango_y = max(y_max - y_min, 0.5)
        ax.set_ylim(y_min - 0.08 * rango_y, y_max + 0.14 * rango_y)
    else:
        y_max = 1.0

    for ev in med.eventos:
        c_ev = COLOR_ESTADO.get(ev.estado, "#8b949e")
        ax.axvline(ev.pos_km, color=c_ev, linestyle="--", linewidth=0.85, alpha=0.82, zorder=2)

    ax.grid(True, color=grid_c, linestyle=":", linewidth=0.7, alpha=0.75, zorder=1)
    ax.set_xlabel("Distancia (km)", color=fg, fontsize=8.5, fontweight="bold")
    ax.set_ylabel("Nivel SOR (dB)" if es_real else "Pérdida acumulada (dB)", color=fg, fontsize=8.5, fontweight="bold")
    ax.tick_params(colors=fg, labelsize=8.0)
    for spine in ax.spines.values():
        spine.set_color(grid_c)

    nombre_arc = med.archivo_origen or med.equipo or "Enlace OTDR"
    if len(nombre_arc) > 58:
        nombre_arc = nombre_arc[:57].rstrip() + "…"
    modo_perfil = "Curva SOR" if es_real else "Perfil calculado por secciones"
    ax.set_title(
        f"IMLOptic · Perfil Óptico  |  {nombre_arc}  ({med.lambda_nm} nm · L={med.longitud_km:.3f} km · {modo_perfil})",
        color=fg,
        fontsize=9.2,
        fontweight="bold",
        loc="left",
        pad=10,
    )

    parches = [
        mpatches.Patch(color="#0B3D91" if not tema_oscuro else "#e5e7eb", label=modo_perfil),
        mpatches.Patch(color="#2ea043", label="Evento Cumple"),
        mpatches.Patch(color="#f85149", label="Evento No Cumple"),
        mpatches.Patch(color="#db6d28", label="No Concluyente (Ganancia)"),
        mpatches.Patch(color="#9aa4b2", label="Informativo / No Evaluable"),
    ]
    ax.legend(
        handles=parches,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.24),
        ncol=5,
        frameon=False,
        fontsize=7.4,
        labelcolor=fg,
    )

    plt.tight_layout()
    fig.savefig(ruta_png, dpi=160, facecolor=bg, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return os.path.abspath(ruta_png)
