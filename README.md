# IMLOptic

Analizador e intérprete determinista multivendor de informes OTDR en PDF (EXFO MAX, EXFO AXS, VeEX, VIAVI SmartOTDR, formatos genéricos por coordenadas 2D, CSV y `.sor`) conforme al **Apartado 7 de la Norma de Medidas de FO Monomodo – General (Ed. 6, 2023)**.

100 % offline y sin inteligencia artificial (Reglas R1 y R2).

## Estructura del proyecto

```text
IMLOptic/
├── config/                  # Umbrales y catálogo de observaciones en JSON
├── docs/                    # Documentación técnica y anexos
├── src/
│   └── imloptic/            # Paquete principal del núcleo de análisis
│       ├── extraccion/      # Extractores multivendor, genérico 2D, CSV y .sor
│       ├── cable_lote.py    # Auditoría multi-fibra y correlación de mufas
│       ├── correlacion.py   # Alineamiento DP bidireccional y 1310/1550 nm
│       ├── modelo.py        # Modelos de datos
│       ├── normalizacion.py # Limpieza Unicode, unidades y Δz
│       ├── observaciones.py # Renderizado de plantillas normativas
│       ├── reglas.py        # Motor de reglas del Apartado 7 y complementarios
│       └── cli.py           # Interfaz de línea de comandos
├── tests/                   # Suite de pruebas (12 trazas reales + esquinas)
├── pyproject.toml
└── requirements.txt
```

## Instalación y ejecución (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Ejecutar auditoría por consola

```powershell
$env:PYTHONPATH = "src"
python -m imloptic.cli
```

### Ejecutar pruebas automatizadas

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
