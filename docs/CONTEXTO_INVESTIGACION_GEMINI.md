# Contexto del Proyecto: IMLOptic (Análisis Determinista de Trazas OTDR)

> **Propósito de este documento:** Proveer a Gemini el contexto técnico, normativo y arquitectónico completo del proyecto **IMLOptic** para investigar soluciones, algoritmos deterministas y buenas prácticas de implementación sin necesidad de acceder al repositorio local.

---

## 1. Resumen Ejecutivo

**IMLOptic** es un analizador determinista multivendor de informes OTDR (en PDF, CSV y `.sor`) desarrollado en Python, diseñado para funcionar **100 % offline y sin IA en el motor de análisis**. Evalúa enlaces de fibra óptica monomodo conforme al **Apartado 7 (y criterios complementarios del Apartado 8) de la Norma de Medidas de FO Monomodo – General (Ed. 6, 01/03/2023)**.

- **Estado actual:** Núcleo funcional por CLI y suite de 8 pruebas unitarias (`test_trazas_ejemplo.py` y `test_esquinas_estres.py`) ejecutándose y pasando correctamente.
- **Stack principal (`requirements.txt` / `pyproject.toml`, Python ≥ 3.10):**
  - `pypdf==6.18.0`
  - `numpy==2.2.6`
  - `scipy==1.16.3`
  - `matplotlib==3.10.7`
  - *Opcionales previstas para fases futuras:* `PySide6` (GUI), `reportlab` (reportes PDF), `openpyxl` (Excel), `pytest`.

---

## 2. Estructura del Workspace

```text
SEMESTRAL/
├── DOCUMENTOS_ASIGNACION_INDICACIONES_DATOS/
│   ├── Proyecto_Semestral_1156_Analisis_OTDR v2.pdf
│   ├── Anexo_Proyecto_Semestral_1156_Analisis_OTDR V2.pdf
│   └── Lecturas OTDR - Para Semestral/   # 12 PDFs reales (EXFO, VeEX, VIAVI .msor.pdf)
└── IMLOptic/
    ├── config/
    │   ├── umbrales_norma.json           # Parámetros normativos Ed. 6
    │   └── observaciones.json            # Catálogo de códigos de observación (ej. OBS-L07)
    ├── docs/
    │   └── TODO.md                       # Pendientes técnicos y de validación
    ├── src/imloptic/
    │   ├── extraccion/
    │   │   ├── api.py                    # Punto de entrada: cargar_pdf / cargar_archivo
    │   │   ├── detectar.py               # Detección de fabricante/formato
    │   │   ├── exfo_en.py                # Extractor EXFO inglés
    │   │   ├── exfo_es.py                # Extractor EXFO español
    │   │   ├── veex.py                   # Extractor VeEX
    │   │   ├── viavi.py                  # Extractor VIAVI SmartOTDR
    │   │   ├── generico_xy.py            # Extractor genérico por coordenadas 2D
    │   │   ├── sor_reader.py             # Lector de archivos .sor
    │   │   ├── manual.py                 # Respaldo CSV / captura manual
    │   │   └── validacion.py             # Validación de cierre de pérdidas y consistencia
    │   ├── modelo.py                     # Dataclasses: Medicion, Evento, Seccion, Observacion, ValidacionCierre
    │   ├── normalizacion.py              # Limpieza Unicode, unidades, delta_z_km, distancia_fisica_km
    │   ├── reglas.py                     # Motor de reglas normativas (Apartado 7 y 8)
    │   ├── observaciones.py              # Renderizado de plantillas normativas
    │   ├── correlacion.py                # Alineamiento DP bidireccional (A->B / B->A) y 1310/1550 nm
    │   ├── cable_lote.py                 # Auditoría multi-fibra y correlación de mufas
    │   └── cli.py                        # Interfaz de línea de comandos para auditoría de lote
    └── tests/
        ├── test_trazas_ejemplo.py
        └── test_esquinas_estres.py
```

---

## 3. Reglas y Umbrales Normativos Configurados (`umbrales_norma.json`)

- **Norma:** Norma de Medidas de FO Monomodo - General, Ed. 6 (01/03/2023).
- **Ventanas de operación:**
  - `1310 nm` (±35 nm): pendiente máx. `0.36 dB/km`, tolerada `0.45 dB/km`.
  - `1550 nm` (±35 nm): pendiente máx. `0.25 dB/km`, tolerada `0.35 dB/km`.
  - `1625 nm`: referencial (`pendiente_max: null`).
- **Secciones:** Longitud mínima `0.2 km`; fracción máxima de secciones en tolerancia `0.10` (10 %).
- **Empalmes:**
  - Máximo individual: `0.10 dB` | Media del enlace: `0.08 dB` | Mínimo: `-0.01 dB`.
  - Diferencia `1550 - 1310 nm`: máx. `0.02 dB`. No admite reflexión.
  - Excepcional 8.1.3: `0.25 dB` (media `0.20 dB` con `<= 5` empalmes).
  - Mecánicos: máx. `0.40 dB`, media `0.20 dB`, pérdida de retorno mín. `40 dB`.
- **Conectores:** Máx. individual `0.50 dB`, media repartidor `0.40 dB`. Reflectancias máx.: `SC/APC: -55.0 dB`, `FC/UPC: -40.0 dB`, `FC/SPC: -35.0 dB`.
- **Parámetros de prueba e integridad:**
  - IOR por defecto `1.467`, bobina de lanzamiento mín. `1000 m`.
  - Pulsos máximos (`ns`): `>= 40 km -> 1000 ns`, `>= 10 km -> 300 ns`, `>= 0 km -> 100 ns` (y regla especial `> 60 km` en `1310 nm -> 3000 ns`).
  - Calibración máx. `365` días.
  - Tolerancia de cierre de pérdidas: `0.02 dB`.
  - Tolerancia de emparejamiento bidireccional/multiventana: `50 m`.
  - **ATE (cláusula 8.2.4):** `Ac` (`1310: 0.36`, `1550: 0.25`), `Pe: 0.10`, `Pc: 0.50`.

---

## 4. Problemas Abiertos y Áreas de Investigación (`docs/TODO.md`)

### A. Extracción determinista de tablas en PDFs de fabricantes desconocidos (`pypdf` + coordenadas `(x, y)`, sin IA)
Se busca robustecer `generico_xy.py` y `viavi.py` usando únicamente `pypdf` directo sobre texto y coordenadas `(x, y)` aplicando técnicas clásicas de análisis de documentos:
1. **Filtro por tamaño de fuente (`font_size`):** agrupar líneas o bloques con tamaño de fuente uniforme para aislar la tabla de eventos del resto del texto del informe *(referencia: TableSeer, Liu et al., 2007)*.
2. **Alineación multi-referencia de columnas:** asignar tokens a columnas comprobando coincidencia en `x_left`, `x_center` y `x_right` dentro de una tolerancia $\tau$, en lugar de depender de un único borde o del centro *(referencia: Tran et al., 2015)*.
3. **Detección de grilla por huecos horizontales:** usar la distancia entre tokens y la repetición de intervalos entre filas para separar celdas y descartar párrafos alineados por casualidad *(referencia: Kim & Hwang, 2020)*.
4. **Limpieza Unicode previa:** asegurar que todo extractor pase por `limpiar_texto()` para normalizar el guion invisible de VeEX (`\u00ad`), menos matemático (`\u2212`), en-dash (`\u2013`) y espacios no separables (`\u00a0`).

### B. Validaciones normativas y funcionales pendientes
1. **Cálculo de ATE (cláusula 8.2.4 / `OBS-L07`):** verificar con la traza `Lectura OTDR - #2 - F1.pdf` que $\text{ATE} = 13.820\text{ dB}$ frente a $14.351\text{ dB}$ medidos y se dispare la observación `OBS-L07`.
2. **Medición bidireccional (`A→B` y `B→A`, apartados 7.2 y 7.3):** validar con casos sintéticos / CSV el emparejamiento reflejado ($x' = L_{B\to A} - x_{B\to A}$) y la media con signo $(\text{Pérdida}_{A\to B} + \text{Pérdida}_{B\to A})/2$ para compensar ganancias aparentes por diferencia de MFD.
3. **Interfaz gráfica (GUI) y exportación de reportes:** diseñar la interfaz (`PySide6` sugerido) con tabla salto por salto, resumen ejecutivo, resaltado en rojo de valores fuera de rango, captura/corrección manual de respaldo ante formato desconocido, y exportación a PDF/Excel (`reportlab` / `openpyxl`).

---

## 5. Preguntas Sugeridas para Investigar con Gemini

1. **Extracción con `pypdf` (`visitor_text`):** ¿Cuál es la forma más precisa y robusta en `pypdf 6.x` de capturar `(x, y, width, font_size, text)` desde `page.extract_text(visitor_text=...)` manejando matrices de transformación (`tm` y `cm`) y rotaciones de página?
2. **Algoritmos deterministas de detección de tablas:** ¿Cómo implementar eficientemente en Python puro / NumPy el clustering de columnas multi-referencia (`x_left`, `x_center`, `x_right`) y la detección de grilla por huecos horizontales sin falsos positivos en encabezados o pies de página de OTDR?
3. **Cálculo de ATE (8.2.4) y bidireccionalidad (7.2 / 7.3):** ¿Qué casos borde existen al emparejar eventos `A→B` y `B→A` cuando hay eventos detectados en un solo sentido o diferencias de IOR/escala entre trazas?
4. **Arquitectura de GUI (`PySide6`) + `matplotlib`:** ¿Cuál es el patrón más limpio para desacoplar el motor `imloptic` (CLI/librería) de una GUI con tabla editable (captura manual de respaldo) y exportación a PDF/Excel?
