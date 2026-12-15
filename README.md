# IMLOptic · Analizador Determinista de Trazas OTDR

Aplicación de escritorio en Python 3.10+ (PySide6 / Qt 6) que lee informes OTDR en PDF de múltiples fabricantes (**EXFO MAX-730C ES**, **EXFO AXS-100 EN**, **VeEX ES**, **VIAVI SmartOTDR 1310/1550 nm**, además de un extractor heurístico 2D para formatos nuevos, respaldo **CSV** y archivos binarios **`.sor`**), valida matemáticamente el cierre de pérdidas, evalúa salto por salto contra el **Apartado 7 de la Norma de Medidas de FO Monomodo – General (Ed. 6, 01/03/2023)** y genera reportes exportables en **PDF, Excel y HTML** con valores fuera de norma en rojo y **Mapa Unifilar Óptico**.

* **100 % determinista y sin inteligencia artificial** (Regla R1).
* **Funciona sin conexión a internet** (Regla R2).
* Desarrollado por **Isela, Melany y Luis** · Universidad Tecnológica de Panamá (Comunicaciones Ópticas 1156).

## Estructura del proyecto

```text
IMLOptic/
├── app_escritorio.py        # Punto de entrada de la interfaz gráfica (PySide6)
├── config/
│   ├── umbrales_norma.json  # Umbrales del Apartado 7 y complementarios (editables)
│   └── observaciones.json   # Catálogo de plantillas de observaciones con cláusula
├── src/imloptic/
│   ├── extraccion/          # exfo_es, exfo_en, veex, viavi (coords 2D), generico_xy, manual, sor_reader, validacion, api
│   ├── interfaz/            # Workbench Qt 6 estilo EDA (docks, tablas, gráfica pyqtgraph, editor manual R8)
│   ├── modelo.py            # Clases Medicion, Seccion, Evento, ResultadoEvaluacion
│   ├── normalizacion.py     # Limpieza Unicode, unidades y resolución espacial Δz
│   ├── reglas.py            # Motor normativo Apartado 7 + complementarios (Ap. 8, 10, 12)
│   ├── correlacion.py       # Alineamiento DP 1310↔1550 nm (Marcuse G.652) y Bidireccional A↔B (ΔMFD)
│   ├── cable_lote.py        # Auditoría multi-fibra en lote y fallas correlacionadas
│   ├── observaciones.py     # Renderizado de observaciones trazables
│   ├── unifilar.py          # Generador de Mapa Unifilar Vectorial (PNG)
│   ├── reporte.py           # Exportador Corporativo (PDF, Excel .xlsx y HTML · Apartado 11)
│   └── cli.py               # Ejecución por línea de comandos
├── scripts/
│   └── generar_12_reportes.py
├── trazas_ejemplo/          # Las 12 trazas OTDR PDF de ejemplo (15 mediciones)
├── docs/reportes_12_trazas/ # Reportes generados (PDF, XLSX, HTML) para las 12 trazas
├── tests/                   # Suite de pruebas (12 trazas reales + esquinas de estrés + reportes)
├── pyproject.toml
└── requirements.txt
```

## Instalación paso a paso (Windows PowerShell)

### Con conexión a internet
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Sin conexión a internet (si se incluye la carpeta `paquetes/`)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install --no-index --find-links paquetes -r requirements.txt
```

## Ejecución

### Interfaz Gráfica de Escritorio (Recomendado)
```powershell
python app_escritorio.py
```

### Auditoría por consola (las 12 trazas)
```powershell
$env:PYTHONPATH = "src"
python -m imloptic.cli
```

### Pruebas automatizadas
```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
