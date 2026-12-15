"""Catálogo explicativo de cláusulas de la Norma de Medidas de FO Monomodo (Ed. 6)."""
from __future__ import annotations

import re

CLAUSULAS_NORMA: dict[str, tuple[str, str]] = {
    "7.1": (
        "Cláusula 7.1 · Atenuación kilométrica de la fibra (pendiente)",
        "Establece los límites máximos de atenuación por kilómetro de cada sección evaluable:\n"
        "• 2.ª ventana (1310 nm ± 35 nm): límite nominal ≤ 0,36 dB/km; banda de tolerancia hasta 0,45 dB/km.\n"
        "• 3.ª ventana (1550 nm ± 35 nm): límite nominal ≤ 0,25 dB/km; banda de tolerancia hasta 0,35 dB/km.\n\n"
        "Condición de aceptación: ninguna sección puede superar el máximo tolerado, como máximo el 10 % de las "
        "secciones evaluables pueden estar en tolerancia y la media ponderada del enlace debe ser inferior al límite nominal.",
    ),
    "7.2": (
        "Cláusula 7.2 · Empalmes por fusión y comparación multiventana",
        "Fija los criterios normativos para empalmes por fusión:\n"
        "• Pérdida individual máxima: ≤ 0,10 dB.\n"
        "• Pérdida media del enlace: ≤ 0,08 dB.\n"
        "• Pérdida mínima bidireccional: ≥ −0,01 dB (una ganancia aparente exige promediar A→B y B→A).\n"
        "• Reflexión: un empalme por fusión no admite reflectancia.\n"
        "• Multiventana (1310 vs 1550 nm): la diferencia (1550 − 1310 nm) no debe exceder 0,02 dB; "
        "una pérdida significativamente mayor en 1550 nm indica macrocurvatura.",
    ),
    "7.3": (
        "Cláusula 7.3 · Conectores ópticos",
        "Define los umbrales de pérdida y reflectancia para conectores ópticos:\n"
        "• Pérdida individual máxima: ≤ 0,50 dB.\n"
        "• Media del repartidor: ≤ 0,40 dB (evaluada preferentemente con media bidireccional).\n"
        "• Reflectancia máxima según tipo de pulido:\n"
        "   - SC/APC: ≤ −55,0 dB\n"
        "   - FC/UPC: ≤ −40,0 dB\n"
        "   - FC/SPC: ≤ −35,0 dB",
    ),
    "7.4": (
        "Cláusula 7.4 · Dispersión por modo de polarización (PMD)",
        "Limita el coeficiente de dispersión por modo de polarización en fibra monomodo instalada:\n"
        "• Valor máximo admisible: ≤ 0,5 ps/√km.\n\n"
        "Un PMD superior compromete la transmisión en sistemas de alta velocidad y suele asociarse a esfuerzos "
        "mecánicos, compresión en el cableado o fibra envejecida.",
    ),
    "8.1.2": (
        "Cláusula 8.1.2 · Zona lineal, resolución espacial y bobina de lanzamiento",
        "Regula las condiciones de validez espacial de la traza OTDR:\n"
        "• Longitud mínima de sección evaluable: máx(200 m, 2·Δz). Las secciones más cortas no tienen zona lineal "
        "suficiente y se clasifican como NO EVALUABLE.\n"
        "• Bobina de lanzamiento: se requiere al menos 1000 m para evaluar el conector de origen y los eventos iniciales.\n"
        "• Resolución del pulso: dos eventos separados menos de Δz se evalúan de forma combinada.\n"
        "• Marcadores LSA: deben ubicarse dentro de la zona lineal limpia, sin contaminación de eventos vecinos.",
    ),
    "8.1.3": (
        "Cláusula 8.1.3 · Criterio excepcional para empalmes",
        "Contempla márgenes excepcionales únicamente cuando existe justificación técnica documentada:\n"
        "• Empalme individual excepcional: hasta 0,25 dB.\n"
        "• Media excepcional en enlaces con ≤ 5 empalmes: hasta 0,20 dB.\n\n"
        "Por encima de 0,25 dB el empalme es defectuoso y debe rehacerse obligatoriamente.",
    ),
    "8.1.4": (
        "Cláusula 8.1.4 · Bobina de recepción y extremo final",
        "Para caracterizar correctamente la pérdida y reflectancia del conector del extremo final del enlace "
        "es indispensable conectar una bobina de recepción de al menos 1000 m.\n\n"
        "Sin bobina de recepción, el evento final de la traza queda como informativo y no permite validar el conector extremo.",
    ),
    "8.1.5": (
        "Cláusula 8.1.5 · Configuración del OTDR (alcance, pulso y bidireccionalidad)",
        "Define los parámetros de adquisición obligatorios para medidas fiables:\n"
        "• Alcance: al menos el doble de la longitud total del enlace (evita trazas truncadas).\n"
        "• Ancho de pulso máximo según longitud:\n"
        "   - Hasta 10 km: ≤ 100 ns\n"
        "   - De 10 a 40 km: ≤ 300 ns\n"
        "   - Más de 40 km: ≤ 1000 ns (hasta 3000 ns en > 60 km a 1310 nm)\n"
        "• Ganancias aparentes: requieren medida en sentido inverso (A→B y B→A) y promediado con signo.",
    ),
    "8.2.4": (
        "Cláusula 8.2.4 · Atenuación Total Esperada (ATE)",
        "Calcula el presupuesto óptico máximo teórico del enlace:\n"
        "  ATE = Ac · L + Pe · N_empalmes + Pc · N_conectores\n\n"
        "Parámetros de referencia:\n"
        "• Ac: 0,36 dB/km (1310 nm) · 0,25 dB/km (1550 nm)\n"
        "• Pe: 0,10 dB por empalme · Pc: 0,50 dB por conector.\n\n"
        "Sirve como referencia global para comprobar si la pérdida medida total excede el presupuesto teórico.",
    ),
    "10": (
        "Apartado 10 · Calibración del equipo de medida",
        "Todo equipo OTDR empleado en certificación debe mantener su calibración vigente (menos de 1 año / 365 días "
        "entre la fecha de calibración y la fecha de medición).",
    ),
    "11": (
        "Apartado 11 · Estructura del informe de auditoría",
        "El informe de aceptación debe recoger las propiedades completas de la medida, el detalle salto por salto, "
        "el resumen normativo y destacar en rojo los valores fuera de rango.",
    ),
    "12.1": (
        "Cláusula 12.1 · Trazabilidad y registro de fecha (Anexo I)",
        "Exige que la fecha y hora registradas por el equipo sean reales, plausibles y sin ambigüedad de formato, "
        "junto con la identificación completa del enlace conforme al Anexo I.",
    ),
    "IEC 61746-1": (
        "Referencia IEC 61746-1 · Ecos Fresnel (Ghosts) y Zona Muerta de Atenuación (ADZ)",
        "Norma internacional de calibración y desempeño de OTDR aplicada como verificación de integridad:\n"
        "• Evento fantasma (eco Fresnel): reflexión secundaria sin pérdida real (|P| ≤ 0,05 dB) ubicada en un múltiplo "
        "entero o rebote cruzado de un reflector previo fuerte (> −40 dB).\n"
        "• Zona muerta de atenuación (ADZ): región inmediatamente posterior a un evento reflexivo donde la saturación "
        "del fotodetector puede distorsionar la pérdida y pendiente medidas.",
    ),
    "Integridad": (
        "Verificación de Integridad · Cierre de pérdidas",
        "Comprueba que la suma de las pérdidas de todas las secciones y eventos intermedios coincida con la pérdida "
        "total del tramo dentro de la tolerancia de cierre (0,02 dB) y que las posiciones sean estrictamente crecientes.",
    ),
}


def explicar_clausula(texto_clausula: str) -> tuple[str, str]:
    """
    Resuelve una o varias cláusulas (ej. '7.1', '7.1, 7.2', '8.1.2, IEC 61746-1')
    y devuelve (titulo_dialogo, cuerpo_explicacion).
    """
    crudo = (texto_clausula or "").strip()
    if not crudo or crudo in ("—", "-"):
        return (
            "Sin cláusula asociada",
            "Este elemento no tiene una cláusula normativa específica asignada.",
        )

    claves_encontradas: list[str] = []
    partes = [p.strip() for p in re.split(r"[,;/]+", crudo) if p.strip()]
    for parte in partes:
        if parte in CLAUSULAS_NORMA:
            claves_encontradas.append(parte)
            continue
        # Búsqueda tolerante (ej. "Cláus. 7.2" o "Apartado 10")
        coincidencia = None
        for clave in CLAUSULAS_NORMA:
            if clave.lower() == parte.lower() or re.search(rf"\b{re.escape(clave)}\b", parte, re.IGNORECASE):
                coincidencia = clave
                break
        if coincidencia and coincidencia not in claves_encontradas:
            claves_encontradas.append(coincidencia)

    if not claves_encontradas:
        return (
            f"Cláusula {crudo}",
            f"Referencia normativa: {crudo} (Norma de Medidas de FO Monomodo - General, Ed. 6).",
        )

    if len(claves_encontradas) == 1:
        titulo, cuerpo = CLAUSULAS_NORMA[claves_encontradas[0]]
        return titulo, cuerpo

    bloques = []
    for clave in claves_encontradas:
        t, c = CLAUSULAS_NORMA[clave]
        bloques.append(f"■ {t}\n{c}")
    return (
        f"Cláusulas {crudo} · Norma FO Monomodo Ed. 6",
        "\n\n".join(bloques),
    )
