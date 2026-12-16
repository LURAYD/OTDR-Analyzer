from __future__ import annotations

import base64
import hashlib
import html
import os
import tempfile
from datetime import datetime
from typing import Optional

from imloptic.modelo import (
    ResultadoBidireccional,
    ResultadoEvaluacion,
    ResultadoVentanas,
)
from imloptic.unifilar import (
    generar_perfil_optico_png,
    generar_unifilar_png,
    generar_unifilar_svg_texto,
)


def _hash_auditoria(resultado: ResultadoEvaluacion) -> str:
    m = resultado.medicion
    payload = (
        f"{m.archivo_origen}|{m.formato}|{m.lambda_nm}|{m.longitud_km:.4f}|"
        f"{m.perdida_tramo_dB:.4f}|{len(m.eventos)}|{resultado.veredicto}"
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16].upper()


def _filas_fuera_de_rango(resultado: ResultadoEvaluacion) -> list[list[str]]:
    filas: list[list[str]] = []
    m = resultado.medicion
    for s in m.secciones:
        if s.estado == "NO CUMPLE":
            filas.append([
                "Sección",
                f"{s.inicio_km:.3f}–{s.fin_km:.3f} km",
                f"{s.pendiente_dB_km:.3f} dB/km",
                s.clausula or "7.1",
                s.estado,
                s.observaciones[0].texto if s.observaciones else "Pendiente fuera de norma",
            ])
    for ev in m.eventos:
        if ev.estado in ("NO CUMPLE", "NO CONCLUYENTE"):
            val_parts = []
            if ev.perdida_dB is not None:
                val_parts.append(f"P={ev.perdida_dB:.3f} dB")
            if ev.reflectancia_dB is not None:
                val_parts.append(f"R={ev.reflectancia_dB:.2f} dB")
            if ev.observaciones:
                # Priorizar alarma de reflectancia/pérdida antes de la nota 8.1.2 de bobina de lanzamiento
                ordenadas = sorted(
                    ev.observaciones,
                    key=lambda o: (0 if o.codigo.startswith(("OBS-C", "OBS-E")) else 1),
                )
                if ev.tipo == "inicio" and any(o.codigo == "OBS-C02" for o in ordenadas) and any(o.codigo == "OBS-L04" for o in ordenadas):
                    obs_c = next(o.texto for o in ordenadas if o.codigo == "OBS-C02")
                    obs_l = next(o.texto for o in ordenadas if o.codigo == "OBS-L04")
                    texto_obs = f"Alarma por reflectancia (7.3): {obs_c} Nota de evaluación (8.1.2): {obs_l}"
                else:
                    texto_obs = " | ".join(o.texto for o in ordenadas)
            else:
                texto_obs = "Fuera de umbral"
            filas.append([
                f"Evento #{ev.n} ({ev.tipo})",
                f"{ev.pos_km:.3f} km",
                " / ".join(val_parts) or "—",
                ev.clausula or "7.2",
                ev.estado,
                texto_obs,
            ])
    return filas


def exportar_reporte_html(
    resultado: ResultadoEvaluacion,
    ruta_html: str,
    res_ventanas: Optional[ResultadoVentanas] = None,
    res_bidir: Optional[ResultadoBidireccional] = None,
) -> str:
    """Exporta reporte completo HTML autocontenido (Apartado 11, valores fuera de rango en rojo + Unifilar)."""
    m = resultado.medicion
    os.makedirs(os.path.dirname(os.path.abspath(ruta_html)), exist_ok=True)

    # Generar mapa unifilar vectorial (SVG puro) embebido directamente
    svg_unifilar = generar_unifilar_svg_texto(resultado, tema_oscuro=False)

    badge_cls = "ok" if resultado.veredicto_base == "EN BUENAS CONDICIONES" else "fail"
    h_id = _hash_auditoria(resultado)
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Filas salto por salto
    filas_salto = []
    for idx, ev in enumerate(m.eventos):
        sec = m.secciones[idx - 1] if (idx >= 1 and idx - 1 < len(m.secciones)) else None
        sec_tramo = f"{sec.inicio_km:.3f}–{sec.fin_km:.3f}" if sec else "—"
        sec_long = f"{sec.longitud_km:.4f}" if sec else "—"
        sec_pend = f"{sec.pendiente_dB_km:.3f}" if sec else "—"
        sec_est = sec.estado if sec else "—"
        cls_sec = "bad" if sec_est == "NO CUMPLE" else ("warn" if "tolerancia" in sec_est.lower() else "")

        ev_perd = f"{ev.perdida_dB:.3f}" if ev.perdida_dB is not None else "—"
        ev_refl = f"{ev.reflectancia_dB:.2f}" if ev.reflectancia_dB is not None else "—"
        cls_ev = "bad" if ev.estado == "NO CUMPLE" else ("warn" if ev.estado == "NO CONCLUYENTE" else "")
        obs_cod = ", ".join(o.codigo for o in ev.observaciones) if ev.observaciones else "—"

        filas_salto.append(
            f"<tr>"
            f"<td>{ev.n}</td>"
            f"<td>{sec_tramo}</td><td>{sec_long}</td>"
            f"<td class='{cls_sec}'>{sec_pend}</td><td class='{cls_sec}'>{html.escape(sec_est)}</td>"
            f"<td>{html.escape(ev.tipo)}</td><td>{ev.pos_km:.4f}</td>"
            f"<td class='{cls_ev}'>{ev_perd}</td><td class='{cls_ev}'>{ev_refl}</td>"
            f"<td class='{cls_ev}'><b>{html.escape(ev.estado)}</b></td>"
            f"<td>{html.escape(ev.clausula or '—')}</td><td>{html.escape(obs_cod)}</td>"
            f"</tr>"
        )

    filas_fr = _filas_fuera_de_rango(resultado)
    html_fr = (
        "".join(
            f"<tr><td>{html.escape(r[0])}</td><td>{html.escape(r[1])}</td>"
            f"<td class='bad'><b>{html.escape(r[2])}</b></td><td>{html.escape(r[3])}</td>"
            f"<td class='bad'><b>{html.escape(r[4])}</b></td><td>{html.escape(r[5])}</td></tr>"
            for r in filas_fr
        )
        if filas_fr
        else "<tr><td colspan='6'>Sin valores fuera de rango.</td></tr>"
    )

    html_crit = "".join(
        f"<tr><td>{html.escape(c.criterio)}</td><td>{html.escape(c.clausula)}</td>"
        f"<td>{html.escape(c.valor)}</td><td>{html.escape(c.umbral)}</td>"
        f"<td class='{'bad' if c.resultado == 'NO CUMPLE' else ('warn' if c.resultado == 'NO CONCLUYENTE' else '')}'>"
        f"<b>{html.escape(c.resultado)}</b></td></tr>"
        for c in resultado.criterios
    )

    html_obs = "".join(
        f"<li><b>[{html.escape(o.codigo)} · Cláus. {html.escape(o.clausula)}]</b> {html.escape(o.texto)}</li>"
        for o in resultado.observaciones
    )

    bloque_vent = ""
    if res_ventanas and res_ventanas.pares:
        rows_v = "".join(
            f"<tr><td>{'' if p.pos_1310_km is None else f'{p.pos_1310_km:.3f}'}</td>"
            f"<td>{'' if p.perdida_1310_dB is None else f'{p.perdida_1310_dB:.3f}'}</td>"
            f"<td>{'' if p.pos_1550_km is None else f'{p.pos_1550_km:.3f}'}</td>"
            f"<td>{'' if p.perdida_1550_dB is None else f'{p.perdida_1550_dB:.3f}'}</td>"
            f"<td class='{'bad' if p.es_no_conforme else ''}'>"
            f"{'' if p.diferencia_dB is None else f'{p.diferencia_dB:+.3f}'}</td>"
            f"<td>{html.escape(p.radio_estimado_mm or '—')}</td>"
            f"<td class='{'bad' if p.es_no_conforme else ''}'>{html.escape(p.diagnostico)}</td></tr>"
            for p in res_ventanas.pares
        )
        bloque_vent = (
            f"<h2>Comparación Multiventana 1310 nm vs 1550 nm (Cláusula 7.2 · Tol. {res_ventanas.tolerancia_m:.1f} m)</h2>"
            f"<table><thead><tr><th>Pos 1310 (km)</th><th>Pérd 1310 (dB)</th><th>Pos 1550 (km)</th>"
            f"<th>Pérd 1550 (dB)</th><th>1550−1310 (dB)</th><th>Radio Marcuse</th><th>Diagnóstico</th></tr></thead>"
            f"<tbody>{rows_v}</tbody></table>"
        )

    bloque_bidir = ""
    if res_bidir and res_bidir.pares:
        rows_b = "".join(
            f"<tr><td>{'' if p.pos_ab_km is None else f'{p.pos_ab_km:.3f}'}</td>"
            f"<td>{'' if p.pos_ba_reflejada_km is None else f'{p.pos_ba_reflejada_km:.3f}'}</td>"
            f"<td>{html.escape(p.tipo)}</td>"
            f"<td>{'' if p.perdida_ab_dB is None else f'{p.perdida_ab_dB:.3f}'}</td>"
            f"<td>{'' if p.perdida_ba_dB is None else f'{p.perdida_ba_dB:.3f}'}</td>"
            f"<td class='{'bad' if p.estado == 'NO CUMPLE' else ''}'>"
            f"{'' if p.perdida_real_dB is None else f'{p.perdida_real_dB:.3f}'}</td>"
            f"<td>{'' if p.delta_mfd_pct is None else f'{p.delta_mfd_pct:.1f} %'}</td>"
            f"<td class='{'bad' if p.estado == 'NO CUMPLE' else ''}'>{html.escape(p.estado)}</td></tr>"
            for p in res_bidir.pares
        )
        bloque_bidir = (
            f"<h2>Análisis Bidireccional A↔B (Cláusula 7.2 / 7.3 · Tol. {res_bidir.tolerancia_m:.1f} m)</h2>"
            f"<table><thead><tr><th>Pos A→B</th><th>Pos B→A refl.</th><th>Tipo</th><th>P A→B</th>"
            f"<th>P B→A</th><th>Media Real (dB)</th><th>ΔMFD est.</th><th>Estado</th></tr></thead>"
            f"<tbody>{rows_b}</tbody></table>"
        )

    cierre_txt = m.validacion_cierre.detalle if m.validacion_cierre else "No validado"
    doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>IMLOptic · Reporte {html.escape(resultado.nombre_reporte_sugerido)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #1f2328; margin: 24px; font-size: 12px; }}
  h1 {{ margin: 0 0 4px 0; color: #0b3d91; font-size: 20px; }}
  h2 {{ color: #0b3d91; border-bottom: 1.5px solid #d0d7de; padding-bottom: 3px; margin-top: 20px; font-size: 14px; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #0b3d91; padding-bottom: 10px; }}
  .badge {{ padding: 8px 14px; border-radius: 6px; font-weight: bold; color: #fff; font-size: 13px; }}
  .badge.ok {{ background: #1a7f37; }}
  .badge.fail {{ background: #cf222e; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 11px; }}
  th, td {{ border: 1px solid #d0d7de; padding: 4px 6px; text-align: left; }}
  th {{ background: #f3f6fa; color: #0b3d91; }}
  td.bad {{ background: #ffebe9; color: #cf222e; }}
  td.warn {{ background: #fff8c5; color: #9a6700; }}
  .meta {{ color: #57606a; font-size: 11px; }}
  .unifilar-wrap {{ width: 100%; overflow-x: auto; border: 1px solid #d0d7de; margin-top: 8px; border-radius: 6px; background: #fff; }}
  .unifilar-wrap svg {{ display: block; width: 100%; height: auto; }}
  ol {{ padding-left: 18px; line-height: 1.45; }}
</style>
</head>
<body>
  <div class="hdr">
    <div>
      <h1>IMLOptic · Certificado de Auditoría OTDR (Apartado 11)</h1>
      <div class="meta">Archivo: {html.escape(m.archivo_origen)} · Sugerido: <b>{html.escape(resultado.nombre_reporte_sugerido)}</b> · Generado: {ahora} · Hash SHA-256: <code>{h_id}</code></div>
    </div>
    <div class="badge {badge_cls}">{html.escape(resultado.veredicto)}</div>
  </div>

  <h2>1. Propiedades de la Medida</h2>
  <table>
    <tr><th>Equipo / Serie</th><td>{html.escape(m.equipo)} / {html.escape(m.serie or '—')}</td><th>Formato</th><td>{html.escape(m.formato)}</td></tr>
    <tr><th>Origen / Extremo</th><td>{html.escape(m.origen or '—')} / {html.escape(m.extremo or '—')}</td><th>Fibra / Cable</th><td>{html.escape(m.fibra or '—')} / {html.escape(m.cable or '—')}</td></tr>
    <tr><th>Fecha / Calibración</th><td>{html.escape(m.fecha or '—')} / {html.escape(m.calibracion or 'N/D')}</td><th>Sentido / Operario</th><td>{html.escape(m.sentido)} / {html.escape(m.operario or '—')}</td></tr>
    <tr><th>λ / Pulso / Alcance</th><td>{m.lambda_nm} nm / {m.pulso_ns:.0f} ns / {m.alcance_km:.1f} km</td><th>IOR / ORL</th><td>{m.ior} / {f'{m.orl_dB:.2f} dB' if m.orl_dB is not None else 'N/D'}</td></tr>
    <tr><th>Longitud / Pérdida Total</th><td>{m.longitud_km:.4f} km / {m.perdida_tramo_dB:.3f} dB</td><th>Cierre de Pérdidas</th><td>{html.escape(cierre_txt)}</td></tr>
  </table>

  <h2>2. Mapa Unifilar Vectorial del Enlace</h2>
  <div class="unifilar-wrap">{svg_unifilar}</div>

  <h2>3. Análisis Salto por Salto (Secciones y Eventos)</h2>
  <table>
    <thead>
      <tr><th>#</th><th>Tramo (km)</th><th>Long (km)</th><th>dB/km</th><th>Estado Sec.</th>
          <th>Evento</th><th>Pos (km)</th><th>Pérd (dB)</th><th>Refl (dB)</th>
          <th>Estado Ev.</th><th>Cláus.</th><th>Obs.</th></tr>
    </thead>
    <tbody>{''.join(filas_salto)}</tbody>
  </table>

  <h2>4. Resumen Normativo (Apartado 7 y Complementarios)</h2>
  <table>
    <thead><tr><th>Criterio</th><th>Cláusula</th><th>Valor Medido</th><th>Umbral Norma</th><th>Resultado</th></tr></thead>
    <tbody>{html_crit}</tbody>
  </table>

  <h2>5. Tabla de Valores Fuera de Rango (Apartado 11)</h2>
  <table>
    <thead><tr><th>Elemento</th><th>Posición</th><th>Valor</th><th>Cláusula</th><th>Estado</th><th>Detalle</th></tr></thead>
    <tbody>{html_fr}</tbody>
  </table>

  {bloque_vent}
  {bloque_bidir}

  <h2>6. Observaciones Automáticas Numeradas</h2>
  <ol>{html_obs}</ol>
</body>
</html>
"""
    with open(ruta_html, "w", encoding="utf-8") as f:
        f.write(doc)
    return os.path.abspath(ruta_html)


def exportar_reporte_pdf(
    resultado: ResultadoEvaluacion,
    ruta_pdf: str,
    res_ventanas: Optional[ResultadoVentanas] = None,
    res_bidir: Optional[ResultadoBidireccional] = None,
) -> str:
    """Exporta reporte corporativo en PDF (ReportLab) conforme al Apartado 11 con valores en rojo."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    import re
    from imloptic.clausulas import explicar_clausula

    m = resultado.medicion
    os.makedirs(os.path.dirname(os.path.abspath(ruta_pdf)), exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp_png = tf.name
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf_perf:
        tmp_perfil_png = tf_perf.name

    try:
        generar_unifilar_png(resultado, tmp_png, tema_oscuro=False)
        generar_perfil_optico_png(resultado, tmp_perfil_png, tema_oscuro=False)

        doc = SimpleDocTemplate(
            ruta_pdf,
            pagesize=letter,
            leftMargin=0.45 * inch,
            rightMargin=0.45 * inch,
            topMargin=0.45 * inch,
            bottomMargin=0.45 * inch,
        )
        styles = getSampleStyleSheet()
        st_title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#0B3D91"), spaceAfter=4)
        st_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=10.5, textColor=colors.HexColor("#0B3D91"), spaceBefore=10, spaceAfter=4)
        st_small = ParagraphStyle("Sm", parent=styles["Normal"], fontSize=7.3, leading=9.2, alignment=TA_LEFT, splitLongWords=1)
        st_lbl = ParagraphStyle("Lbl", parent=st_small, fontName="Helvetica-Bold")
        st_hdr_c = ParagraphStyle("HdrC", parent=st_small, fontName="Helvetica-Bold", fontSize=6.9, leading=8.5, textColor=colors.white, alignment=TA_CENTER)
        st_hdr_l = ParagraphStyle("HdrL", parent=st_hdr_c, alignment=TA_LEFT)
        st_cell_c = ParagraphStyle("CellC", parent=st_small, fontSize=6.8, leading=8.5, alignment=TA_CENTER, splitLongWords=1)
        st_cell_c_red = ParagraphStyle("CellCRed", parent=st_cell_c, textColor=colors.HexColor("#CF222E"))
        st_cell_l = ParagraphStyle("CellL", parent=st_small, fontSize=7.1, leading=9.0, alignment=TA_LEFT, splitLongWords=1)
        st_cell_l_red = ParagraphStyle("CellLRed", parent=st_cell_l, textColor=colors.HexColor("#CF222E"))
        st_red = ParagraphStyle("Red", parent=st_small, textColor=colors.HexColor("#CF222E"), splitLongWords=1)
        st_obs = ParagraphStyle("Obs", parent=styles["Normal"], fontSize=8.0, leading=10.5, spaceAfter=2, splitLongWords=1)

        def _hdr(cols: list[str], estilo=st_hdr_c) -> list[Paragraph]:
            return [Paragraph(html.escape(c), estilo) for c in cols]

        clausulas_citadas: list[str] = []

        def _ancla_claus(tok: str) -> str:
            return "claus_" + re.sub(r"[^a-zA-Z0-9]+", "_", tok.strip()).strip("_").lower()

        def _link_clausula(texto: str, estilo=st_cell_c) -> Paragraph:
            raw = (texto or "").strip()
            if not raw or raw == "—":
                return Paragraph("—", estilo)
            partes = []
            for tok in [p.strip() for p in raw.split(",") if p.strip()]:
                if tok not in clausulas_citadas:
                    clausulas_citadas.append(tok)
                ancla = _ancla_claus(tok)
                partes.append(f'<a href="#{ancla}" color="#0B3D91"><u>{html.escape(tok)}</u></a>')
            return Paragraph(", ".join(partes), estilo)

        elems = []
        h_id = _hash_auditoria(resultado)
        elems.append(Paragraph("IMLOptic · Certificado de Auditoría OTDR (Norma FO Monomodo Ed. 6)", st_title))
        elems.append(
            Paragraph(
                f"<b>Archivo:</b> {html.escape(m.archivo_origen)} &nbsp;|&nbsp; "
                f"<b>Nombre Anexo I:</b> {html.escape(resultado.nombre_reporte_sugerido)} &nbsp;|&nbsp; "
                f"<b>Hash:</b> {h_id}",
                st_small,
            )
        )
        elems.append(Spacer(1, 4))

        # Banner Veredicto
        bg_ver = colors.HexColor("#1A7F37") if resultado.veredicto_base == "EN BUENAS CONDICIONES" else colors.HexColor("#CF222E")
        t_ver = Table([[Paragraph(f"<b>VEREDICTO: {html.escape(resultado.veredicto)}</b>", ParagraphStyle("V", parent=st_small, textColor=colors.white, fontSize=9.5))]], colWidths=[7.6 * inch])
        t_ver.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg_ver), ("PADDING", (0, 0), (-1, -1), 6)]))
        elems.append(t_ver)

        # 1. Propiedades
        elems.append(Paragraph("1. Propiedades de la Medida", st_h2))
        cierre_txt = m.validacion_cierre.detalle if m.validacion_cierre else "N/D"
        datos_prop = [
            [Paragraph("Equipo / Serie", st_lbl), Paragraph(html.escape(f"{m.equipo} / {m.serie or '—'}"), st_small), Paragraph("Formato", st_lbl), Paragraph(html.escape(m.formato), st_small)],
            [Paragraph("Origen / Extremo", st_lbl), Paragraph(html.escape(f"{m.origen or '—'} / {m.extremo or '—'}"), st_small), Paragraph("Fibra / Cable", st_lbl), Paragraph(html.escape(f"{m.fibra or '—'} / {m.cable or '—'}"), st_small)],
            [Paragraph("Fecha / Calibración", st_lbl), Paragraph(html.escape(f"{m.fecha or '—'} / {m.calibracion or 'N/D'}"), st_small), Paragraph("Sentido / λ", st_lbl), Paragraph(html.escape(f"{m.sentido} / {m.lambda_nm} nm"), st_small)],
            [Paragraph("Pulso / Alcance / IOR", st_lbl), Paragraph(html.escape(f"{m.pulso_ns:.0f} ns / {m.alcance_km:.1f} km / {m.ior}"), st_small), Paragraph("Long / Pérd / ORL", st_lbl), Paragraph(html.escape(f"{m.longitud_km:.3f} km / {m.perdida_tramo_dB:.3f} dB / {f'{m.orl_dB:.2f} dB' if m.orl_dB is not None else 'N/D'}"), st_small)],
            [Paragraph("Cierre de Pérdidas", st_lbl), Paragraph(html.escape(cierre_txt), st_small), Paragraph("Medición", st_lbl), Paragraph("Incompleta" if resultado.medicion_incompleta else "Completa", st_small)],
        ]
        t_prop = Table(datos_prop, colWidths=[1.35 * inch, 2.55 * inch, 1.2 * inch, 2.5 * inch])
        t_prop.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D7DE")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F6FA")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F6FA")),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("PADDING", (0, 0), (-1, -1), 3),
        ]))
        elems.append(t_prop)

        # 2. Mapa Unifilar
        elems.append(Paragraph("2. Mapa Unifilar Óptico", st_h2))
        img = Image(tmp_png, width=7.5 * inch, height=2.45 * inch, kind="proportional")
        elems.append(img)

        # 3. Salto por salto
        elems.append(Paragraph("3. Análisis Salto por Salto", st_h2))
        rows_s = [_hdr(["#", "Tramo (km)", "Long", "dB/km", "Est. Sec", "Evento", "Pos (km)", "Pérd", "Refl", "Est. Ev", "Cláus"], st_hdr_c)]
        style_s = [
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D0D7DE")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D91")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
            ("PADDING", (0, 0), (-1, -1), 2.5),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ]
        for idx, ev in enumerate(m.eventos):
            r_idx = idx + 1
            sec = m.secciones[idx - 1] if (idx >= 1 and idx - 1 < len(m.secciones)) else None
            sec_est = sec.estado if sec else "—"
            est_sec_st = st_cell_c_red if sec_est == "NO CUMPLE" else st_cell_c
            est_ev_st = st_cell_c_red if ev.estado == "NO CUMPLE" else st_cell_c
            rows_s.append([
                Paragraph(str(ev.n), st_cell_c),
                Paragraph(f"{sec.inicio_km:.2f}-{sec.fin_km:.2f}" if sec else "—", st_cell_c),
                Paragraph(f"{sec.longitud_km:.3f}" if sec else "—", st_cell_c),
                Paragraph(f"<b>{sec.pendiente_dB_km:.3f}</b>" if (sec and sec_est == "NO CUMPLE") else (f"{sec.pendiente_dB_km:.3f}" if sec else "—"), est_sec_st),
                Paragraph(f"<b>{html.escape(sec_est)}</b>" if sec_est == "NO CUMPLE" else html.escape(sec_est), est_sec_st),
                Paragraph(html.escape(ev.tipo), st_cell_c),
                Paragraph(f"{ev.pos_km:.3f}", st_cell_c),
                Paragraph(f"<b>{ev.perdida_dB:.3f}</b>" if (ev.perdida_dB is not None and ev.estado == "NO CUMPLE") else (f"{ev.perdida_dB:.3f}" if ev.perdida_dB is not None else "—"), est_ev_st),
                Paragraph(f"<b>{ev.reflectancia_dB:.1f}</b>" if (ev.reflectancia_dB is not None and ev.estado == "NO CUMPLE") else (f"{ev.reflectancia_dB:.1f}" if ev.reflectancia_dB is not None else "—"), est_ev_st),
                Paragraph(f"<b>{html.escape(ev.estado)}</b>" if ev.estado == "NO CUMPLE" else html.escape(ev.estado), est_ev_st),
                _link_clausula(ev.clausula or "—", st_cell_c),
            ])
            if sec_est == "NO CUMPLE":
                style_s.append(("BACKGROUND", (3, r_idx), (4, r_idx), colors.HexColor("#FFEBE9")))
            if ev.estado == "NO CUMPLE":
                style_s.append(("BACKGROUND", (7, r_idx), (9, r_idx), colors.HexColor("#FFEBE9")))
        style_s.append(("VALIGN", (0, 0), (-1, -1), "MIDDLE"))
        t_salto = Table(
            rows_s,
            colWidths=[0.28 * inch, 0.86 * inch, 0.50 * inch, 0.50 * inch, 0.96 * inch, 0.64 * inch, 0.58 * inch, 0.50 * inch, 0.50 * inch, 1.00 * inch, 0.62 * inch],
            repeatRows=1,
        )
        t_salto.setStyle(TableStyle(style_s))
        elems.append(t_salto)

        # 4. Resumen criterios
        elems.append(Paragraph("4. Resumen de Criterios del Enlace", st_h2))
        rows_c = [_hdr(["Criterio", "Cláus.", "Valor", "Umbral", "Resultado"], st_hdr_l)]
        style_c = [
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D0D7DE")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D91")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("PADDING", (0, 0), (-1, -1), 3.5),
        ]
        for idx_c, c in enumerate(resultado.criterios, start=1):
            es_fail = c.resultado == "NO CUMPLE"
            rows_c.append([
                Paragraph(html.escape(c.criterio), st_cell_l),
                _link_clausula(c.clausula, st_cell_c),
                Paragraph(html.escape(c.valor), st_cell_l),
                Paragraph(html.escape(c.umbral), st_cell_l),
                Paragraph(f"<b>{html.escape(c.resultado)}</b>" if es_fail else html.escape(c.resultado), st_cell_c_red if es_fail else st_cell_c),
            ])
            if es_fail:
                style_c.append(("BACKGROUND", (4, idx_c), (4, idx_c), colors.HexColor("#FFEBE9")))
        t_crit = Table(rows_c, colWidths=[1.55 * inch, 0.62 * inch, 2.38 * inch, 1.85 * inch, 1.15 * inch], repeatRows=1)
        t_crit.setStyle(TableStyle(style_c))
        elems.append(t_crit)

        # 5. Valores fuera de rango en rojo
        elems.append(Paragraph("5. Valores Fuera de Rango (Apartado 11)", st_h2))
        fr = _filas_fuera_de_rango(resultado)
        if fr:
            rows_fr = [_hdr(["Elemento", "Posición", "Valor", "Cláus.", "Estado", "Observación"], st_hdr_l)]
            for row in fr:
                rows_fr.append([
                    Paragraph(html.escape(row[0]), st_small),
                    Paragraph(html.escape(row[1]), st_small),
                    Paragraph(f"<b>{html.escape(row[2])}</b>", st_red),
                    _link_clausula(row[3], st_cell_c),
                    Paragraph(f"<b>{html.escape(row[4])}</b>", st_cell_c_red),
                    Paragraph(html.escape(row[5]), st_small),
                ])
            t_fr = Table(rows_fr, colWidths=[1.10 * inch, 0.95 * inch, 0.95 * inch, 0.58 * inch, 0.92 * inch, 3.05 * inch], repeatRows=1)
            t_fr.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D0D7DE")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CF222E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#FFF5F5")),
                ("FONTSIZE", (0, 0), (-1, -1), 7.0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 3),
            ]))
            elems.append(t_fr)
        else:
            elems.append(Paragraph("No se detectaron valores fuera de rango.", st_small))

        # Tabla 1310 vs 1550 si aplica
        if res_ventanas and res_ventanas.pares:
            elems.append(Paragraph(f"Comparación 1310 nm vs 1550 nm (Cláusula 7.2 · Tol. {res_ventanas.tolerancia_m:.1f} m)", st_h2))
            rows_v = [_hdr(["Pos 1310", "P 1310", "Pos 1550", "P 1550", "Dif", "Radio Marcuse", "Diagnóstico"], st_hdr_c)]
            for p in res_ventanas.pares:
                st_dif = st_cell_c_red if p.es_no_conforme else st_cell_c
                rows_v.append([
                    Paragraph("—" if p.pos_1310_km is None else f"{p.pos_1310_km:.3f}", st_cell_c),
                    Paragraph("—" if p.perdida_1310_dB is None else f"{p.perdida_1310_dB:.3f}", st_cell_c),
                    Paragraph("—" if p.pos_1550_km is None else f"{p.pos_1550_km:.3f}", st_cell_c),
                    Paragraph("—" if p.perdida_1550_dB is None else f"{p.perdida_1550_dB:.3f}", st_cell_c),
                    Paragraph("—" if p.diferencia_dB is None else f"{p.diferencia_dB:+.3f}", st_dif),
                    Paragraph(html.escape(p.radio_estimado_mm or "—"), st_cell_c),
                    Paragraph(html.escape(p.diagnostico), st_red if p.es_no_conforme else st_small),
                ])
            t_v = Table(rows_v, colWidths=[0.62 * inch, 0.54 * inch, 0.62 * inch, 0.54 * inch, 0.54 * inch, 1.44 * inch, 3.25 * inch], repeatRows=1)
            t_v.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D0D7DE")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D91")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 2.5),
            ]))
            elems.append(t_v)

        # 6. Observaciones numeradas
        elems.append(Paragraph("6. Observaciones Automáticas Numeradas", st_h2))
        for idx_o, o in enumerate(resultado.observaciones, start=1):
            for tok in [p.strip() for p in (o.clausula or "").split(",") if p.strip() and p.strip() != "—"]:
                if tok not in clausulas_citadas:
                    clausulas_citadas.append(tok)
            elems.append(
                Paragraph(
                    f"<b>{idx_o}. [{html.escape(o.codigo)} · Cláus. {html.escape(o.clausula)}]</b> {html.escape(o.texto)}",
                    st_obs,
                )
            )

        # 7. Referencia de cláusulas (destinos de los hipervínculos internos)
        if clausulas_citadas:
            elems.append(Paragraph("7. Referencia de Cláusulas Normativas", st_h2))
            for tok in clausulas_citadas:
                ancla = _ancla_claus(tok)
                tit_cl, det_cl = explicar_clausula(tok)
                det_html = html.escape(det_cl).replace("\n", "<br/>")
                elems.append(
                    Paragraph(
                        f'<a name="{ancla}"/><b>{html.escape(tit_cl)}</b><br/>{det_html}',
                        st_obs,
                    )
                )

        # Perfil Óptico al final del certificado
        num_sec_perfil = 8 if clausulas_citadas else 7
        img_perfil = Image(tmp_perfil_png, width=7.5 * inch, height=3.1 * inch, kind="proportional")
        elems.append(Spacer(1, 6))
        elems.append(
            KeepTogether([
                Paragraph(f"{num_sec_perfil}. Perfil Óptico del Enlace", st_h2),
                img_perfil,
            ])
        )

        doc.build(elems)
    finally:
        if os.path.exists(tmp_png):
            os.remove(tmp_png)
        if os.path.exists(tmp_perfil_png):
            os.remove(tmp_perfil_png)

    return os.path.abspath(ruta_pdf)


def exportar_reporte_excel(
    resultado: ResultadoEvaluacion,
    ruta_xlsx: str,
    res_ventanas: Optional[ResultadoVentanas] = None,
    res_bidir: Optional[ResultadoBidireccional] = None,
) -> str:
    """Exporta libro Excel (.xlsx) multi-hoja conforme al Apartado 11 con celdas fuera de rango en rojo."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    m = resultado.medicion
    os.makedirs(os.path.dirname(os.path.abspath(ruta_xlsx)), exist_ok=True)

    wb = Workbook()
    fill_hdr = PatternFill("solid", fgColor="0B3D91")
    font_hdr = Font(color="FFFFFF", bold=True)
    fill_bad = PatternFill("solid", fgColor="FFC7CE")
    font_bad = Font(color="9C0006", bold=True)
    fill_ok = PatternFill("solid", fgColor="C6EFCE")
    font_ok = Font(color="006100", bold=True)

    # Hoja 1: Resumen
    ws_res = wb.active
    ws_res.title = "Resumen"
    ws_res.append(["IMLOptic · Certificado de Auditoría OTDR", resultado.nombre_reporte_sugerido])
    ws_res.append(["Veredicto", resultado.veredicto])
    if resultado.veredicto_base == "EN BUENAS CONDICIONES":
        ws_res["B2"].fill, ws_res["B2"].font = fill_ok, font_ok
    else:
        ws_res["B2"].fill, ws_res["B2"].font = fill_bad, font_bad

    ws_res.append(["Archivo", m.archivo_origen])
    ws_res.append(["Equipo / Serie", f"{m.equipo} / {m.serie}"])
    ws_res.append(["λ (nm)", m.lambda_nm])
    ws_res.append(["Pulso (ns) / Alcance (km)", f"{m.pulso_ns} / {m.alcance_km}"])
    ws_res.append(["Longitud (km) / Pérdida (dB)", f"{m.longitud_km} / {m.perdida_tramo_dB}"])
    ws_res.append(["IOR / ORL (dB)", f"{m.ior} / {m.orl_dB}"])
    ws_res.append([])
    ws_res.append(["Criterio", "Cláusula", "Valor", "Umbral", "Resultado"])
    for cell in ws_res[ws_res.max_row]:
        cell.fill, cell.font = fill_hdr, font_hdr
    for c in resultado.criterios:
        ws_res.append([c.criterio, c.clausula, c.valor, c.umbral, c.resultado])
        if c.resultado == "NO CUMPLE":
            cell = ws_res.cell(row=ws_res.max_row, column=5)
            cell.fill, cell.font = fill_bad, font_bad

    # Hoja 2: Salto por Salto
    ws_s = wb.create_sheet("Salto_por_Salto")
    ws_s.append(["#", "Inicio (km)", "Fin (km)", "Long (km)", "Pend (dB/km)", "Estado Sec", "Evento", "Pos (km)", "Pérdida (dB)", "Reflectancia (dB)", "Estado Ev", "Cláusula"])
    for cell in ws_s[1]:
        cell.fill, cell.font = fill_hdr, font_hdr
    for idx, ev in enumerate(m.eventos):
        sec = m.secciones[idx - 1] if (idx >= 1 and idx - 1 < len(m.secciones)) else None
        ws_s.append([
            ev.n,
            sec.inicio_km if sec else None,
            sec.fin_km if sec else None,
            sec.longitud_km if sec else None,
            sec.pendiente_dB_km if sec else None,
            sec.estado if sec else "",
            ev.tipo,
            ev.pos_km,
            ev.perdida_dB,
            ev.reflectancia_dB,
            ev.estado,
            ev.clausula,
        ])
        row_i = ws_s.max_row
        if sec and sec.estado == "NO CUMPLE":
            for col_i in (5, 6):
                ws_s.cell(row=row_i, column=col_i).fill = fill_bad
                ws_s.cell(row=row_i, column=col_i).font = font_bad
        if ev.estado == "NO CUMPLE":
            for col_i in (9, 10, 11):
                ws_s.cell(row=row_i, column=col_i).fill = fill_bad
                ws_s.cell(row=row_i, column=col_i).font = font_bad

    # Hoja 3: Fuera de Rango
    ws_fr = wb.create_sheet("Fuera_de_Rango")
    ws_fr.append(["Elemento", "Posición", "Valor", "Cláusula", "Estado", "Detalle"])
    for cell in ws_fr[1]:
        cell.fill, cell.font = fill_hdr, font_hdr
    for row in _filas_fuera_de_rango(resultado):
        ws_fr.append(row)
        for col_i in (3, 5):
            ws_fr.cell(row=ws_fr.max_row, column=col_i).fill = fill_bad
            ws_fr.cell(row=ws_fr.max_row, column=col_i).font = font_bad

    # Hoja 4: Observaciones
    ws_obs = wb.create_sheet("Observaciones")
    ws_obs.append(["#", "Código", "Cláusula", "Severidad", "Texto"])
    for cell in ws_obs[1]:
        cell.fill, cell.font = fill_hdr, font_hdr
    for i_o, o in enumerate(resultado.observaciones, start=1):
        ws_obs.append([i_o, o.codigo, o.clausula, o.severidad, o.texto])

    if res_ventanas and res_ventanas.pares:
        ws_v = wb.create_sheet("Ventanas_1310_1550")
        ws_v.append(["Pos 1310", "Pérd 1310", "Pos 1550", "Pérd 1550", "1550-1310", "Gamma", "Radio Marcuse", "Diagnóstico"])
        for cell in ws_v[1]:
            cell.fill, cell.font = fill_hdr, font_hdr
        for p in res_ventanas.pares:
            ws_v.append([p.pos_1310_km, p.perdida_1310_dB, p.pos_1550_km, p.perdida_1550_dB, p.diferencia_dB, p.gamma_espectral, p.radio_estimado_mm, p.diagnostico])
            if p.es_no_conforme:
                ws_v.cell(row=ws_v.max_row, column=5).fill = fill_bad
                ws_v.cell(row=ws_v.max_row, column=5).font = font_bad

    if res_bidir and res_bidir.pares:
        ws_b = wb.create_sheet("Bidireccional")
        ws_b.append(["Pos A->B", "Pos B->A refl.", "Tipo", "P A->B", "P B->A", "Media Real", "Delta K", "Delta MFD %", "Estado"])
        for cell in ws_b[1]:
            cell.fill, cell.font = fill_hdr, font_hdr
        for p in res_bidir.pares:
            ws_b.append([p.pos_ab_km, p.pos_ba_reflejada_km, p.tipo, p.perdida_ab_dB, p.perdida_ba_dB, p.perdida_real_dB, p.delta_k_dB, p.delta_mfd_pct, p.estado])
            if p.estado == "NO CUMPLE":
                ws_b.cell(row=ws_b.max_row, column=6).fill = fill_bad
                ws_b.cell(row=ws_b.max_row, column=6).font = font_bad

    wb.save(ruta_xlsx)
    return os.path.abspath(ruta_xlsx)
