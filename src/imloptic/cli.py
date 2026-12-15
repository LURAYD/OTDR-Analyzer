from __future__ import annotations

import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from imloptic.cable_lote import analizar_lote_cable
from imloptic.correlacion import comparar_ventanas
from imloptic.extraccion.api import cargar_pdf
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion


def main() -> None:
    raiz_repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    carpeta = os.path.join(raiz_repo, "trazas_ejemplo")
    if not os.path.isdir(carpeta):
        carpeta = os.path.join(
            os.path.dirname(raiz_repo),
            "DOCUMENTOS_ASIGNACION_INDICACIONES_DATOS",
            "Lecturas OTDR - Para Semestral",
        )
    pdfs = sorted(glob.glob(os.path.join(carpeta, "*.pdf")))
    if not pdfs:
        print("No se encontraron PDFs en:", carpeta)
        return

    cfg = cargar_configuracion()
    cat = CatalogoObservaciones()
    lote = analizar_lote_cable(pdfs, cfg=cfg, catalogo=cat, tipo_conector="SC/APC")

    print("=" * 112)
    print(f"IMLOptic · AUDITORÍA DE LOTE ({lote.total_mediciones} mediciones en {len(pdfs)} PDFs)")
    print("=" * 112)
    enc = f"{'ARCHIVO / MEDIDA':45} {'FMT':8} {'λ':5} {'EMP>0.1':8} {'MEDIA':7} {'GAN':4} {'SECC(T/F/C)':12} {'CIERRE':8} {'VEREDICTO'}"
    print(enc)
    print("-" * 112)

    for res in lote.resultados:
        m = res.medicion
        nombre = f"{m.archivo_origen[:36]} ({m.lambda_nm})"
        emp_str = f"{res.empalmes_sobre_010}/{res.empalmes_total}"
        med_str = f"{res.media_empalmes_dB:.3f}" if res.media_empalmes_dB is not None else "N/D"
        sec_str = f"{res.secciones_en_tolerancia}/{res.secciones_fuera}/{res.secciones_cortas}"
        cierre_ok = "OK" if (m.validacion_cierre and m.validacion_cierre.valido) else "FAIL"
        print(
            f"{nombre:45} {m.formato:8} {m.lambda_nm:<5} {emp_str:8} {med_str:7} "
            f"{res.ganancias_count:<4} {sec_str:12} {cierre_ok:8} {res.veredicto}"
        )

    print("\n--- COMPARACIÓN MULTIVENTANA 1310 vs 1550 nm (VIAVI SmartOTDR) ---")
    for p in pdfs:
        meds, fmt, _ = cargar_pdf(p)
        if fmt == "viavi" and len(meds) == 2:
            m13 = next((m for m in meds if abs(m.lambda_nm - 1310) <= 35), None)
            m15 = next((m for m in meds if abs(m.lambda_nm - 1550) <= 35), None)
            if m13 and m15:
                rv = comparar_ventanas(m13, m15, cfg, cat)
                print(f"* {os.path.basename(p)}: curvaturas={rv.curvaturas_confirmadas}, solo_1550={rv.solo_1550_count} (tol={rv.tolerancia_m} m)")

    print("\n--- CORRELACIÓN DE FALLAS MULTI-FIBRA ---")
    for fc in lote.fallas_correlacionadas:
        print(f"* {fc.observacion.texto}")


if __name__ == "__main__":
    main()
