from __future__ import annotations

from imloptic.modelo import Medicion, ValidacionCierre


def validar_extraccion(medicion: Medicion, tol_cierre_dB: float = 0.02, tol_long_km: float = 0.005) -> ValidacionCierre:
    """
    Valida la extracción de una medición (Paso 4 del procesamiento, apartado 3.2):
    - Posiciones estrictamente no decrecientes
    - Longitud de cada sección consistente con diferencia de posiciones
    - Cierre de pérdidas: suma(secciones) + suma(eventos intermedios) == perdida_tramo_dB ± tol
      (En VIAVI con columna 'Pend. dB/km', valida con la suma de pérdida por niveles si está disponible)
    """
    pos_crecientes = True
    for i in range(1, len(medicion.eventos)):
        if medicion.eventos[i].pos_km < medicion.eventos[i - 1].pos_km - 1e-6:
            pos_crecientes = False
            break

    longs_ok = True
    for sec in medicion.secciones:
        diff_pos = sec.fin_km - sec.inicio_km
        if abs(sec.longitud_km - diff_pos) > tol_long_km:
            longs_ok = False
            break

    # Eventos intermedios: ni el primero (inicio) ni el último (fin / fin_alcance)
    intermedios = medicion.eventos[1:-1] if len(medicion.eventos) >= 2 else []
    suma_eventos = sum(e.perdida_dB for e in intermedios if e.perdida_dB is not None)

    if medicion.formato == "viavi" and medicion.viavi_modo_columna == "pendiente":
        # En VIAVI con Pend. dB/km, el cierre exacto del equipo se verifica con pérdida por niveles (Pérd. T)
        if all(s.perdida_por_niveles_dB is not None for s in medicion.secciones) and medicion.secciones:
            suma_secciones = sum(s.perdida_por_niveles_dB or 0.0 for s in medicion.secciones)
            detalle_extra = " (cierre verificado con columna Pérd. T)"
        else:
            suma_secciones = sum(s.perdida_dB for s in medicion.secciones)
            detalle_extra = " (usando Pend. * Long)"
    else:
        suma_secciones = sum(s.perdida_dB for s in medicion.secciones)
        detalle_extra = ""

    total_calc = suma_secciones + suma_eventos
    diferencia = abs(total_calc - medicion.perdida_tramo_dB)
    valido = (diferencia <= tol_cierre_dB) and pos_crecientes and longs_ok

    detalle = (
        f"Secciones={suma_secciones:.3f} dB + Eventos={suma_eventos:.3f} dB = "
        f"{total_calc:.3f} dB vs Tramo={medicion.perdida_tramo_dB:.3f} dB "
        f"(dif={diferencia:.4f} dB){detalle_extra}"
    )

    vc = ValidacionCierre(
        valido=valido,
        suma_secciones_dB=round(suma_secciones, 4),
        suma_eventos_dB=round(suma_eventos, 4),
        total_calculado_dB=round(total_calc, 4),
        perdida_tramo_dB=round(medicion.perdida_tramo_dB, 4),
        diferencia_dB=round(diferencia, 4),
        posiciones_crecientes=pos_crecientes,
        longitudes_consistentes=longs_ok,
        detalle=detalle,
    )
    medicion.validacion_cierre = vc
    return vc
