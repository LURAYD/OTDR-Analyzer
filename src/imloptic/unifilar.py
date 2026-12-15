from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

from imloptic.modelo import ResultadoEvaluacion

COLOR_ESTADO = {
    "CUMPLE": "#2ea043",
    "CUMPLE (tolerancia)": "#d29922",
    "TOLERANCIA": "#d29922",
    "NO CUMPLE": "#f85149",
    "NO CONCLUYENTE": "#db6d28",
    "NO EVALUABLE": "#8b949e",
    "INFORMATIVO": "#58a6ff",
}

MARCADOR_TIPO = {
    "inicio": "s",
    "empalme": "o",
    "ganancia": "^",
    "conector": "D",
    "fin": "s",
    "fin_alcance": "X",
}


def generar_unifilar_png(
    resultado: ResultadoEvaluacion,
    ruta_png: str,
    tema_oscuro: bool = False,
) -> str:
    """
    Genera el Mapa Unifilar Óptico Vectorial (esquema del enlace) a partir de un ResultadoEvaluacion.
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
    ancho = max(11.0, min(22.0, 1.15 * n_ev))
    fig, ax = plt.subplots(figsize=(ancho, 4.4), dpi=160)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    # Posiciones uniformes en X para legibilidad tipo LinkMap (VeEX / VIAVI)
    xs = list(range(len(eventos)))
    y_linea = 0.0

    # Dibujar secciones (tramos de fibra)
    for i, sec in enumerate(secciones):
        if i + 1 >= len(xs):
            break
        x0, x1 = xs[i], xs[i + 1]
        color = COLOR_ESTADO.get(sec.estado, "#58a6ff")
        ax.plot([x0, x1], [y_linea, y_linea], color=color, linewidth=4.5, solid_capstyle="butt", zorder=2)

        # Etiqueta de sección debajo de la fibra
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

    # Dibujar nodos de eventos
    for i, ev in enumerate(eventos):
        x = xs[i]
        color = COLOR_ESTADO.get(ev.estado, "#58a6ff")
        marker = MARCADOR_TIPO.get(ev.tipo, "o")
        size = 115 if ev.tipo in ("inicio", "fin", "fin_alcance", "conector") else 85

        ax.scatter([x], [y_linea], s=size, c=color, marker=marker, edgecolors=fg, linewidths=1.0, zorder=4)

        # Etiqueta superior alternada en altura para evitar solapamiento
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

    # Encabezado y veredicto
    color_ver = "#2ea043" if resultado.veredicto_base == "EN BUENAS CONDICIONES" else "#f85149"
    titulo = (
        f"IMLOptic · Mapa Unifilar Óptico  |  {med.archivo_origen or med.equipo}  "
        f"({med.lambda_nm} nm · {med.pulso_ns:.0f} ns · L={med.longitud_km:.3f} km · "
        f"Pérd={med.perdida_tramo_dB:.3f} dB)"
    )
    ax.set_title(titulo, color=fg, fontsize=10.0, fontweight="bold", pad=12, loc="left")
    ax.text(
        0.995,
        1.03,
        resultado.veredicto,
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.5,
        fontweight="bold",
        color="#ffffff",
        bbox=dict(boxstyle="round,pad=0.3", facecolor=color_ver, edgecolor="none"),
    )

    # Leyenda compacta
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
        bbox_to_anchor=(0.5, -0.14),
        ncol=6,
        frameon=False,
        fontsize=7.3,
        labelcolor=fg,
    )

    ax.set_xlim(-0.7, max(len(xs) - 0.3, 1.0))
    ax.set_ylim(-1.05, 1.45)
    ax.axis("off")

    plt.tight_layout()
    fig.savefig(ruta_png, dpi=160, facecolor=bg, bbox_inches="tight")
    plt.close(fig)
    return os.path.abspath(ruta_png)
