# Lista de tareas pendientes — IMLOptic

## 1. Mejoras al extractor genérico de PDFs (sin IA · Regla R1)
Para mejorar la extracción en formatos de fabricantes desconocidos (módulos `generico_xy.py` / `viavi.py`) manteniendo `pypdf` directo sobre texto y coordenadas `(x, y)`:

- [ ] **Filtro por tamaño de fuente (`font_size`):** agrupar líneas/bloques con tamaño de fuente uniforme para aislar la tabla de eventos del resto del texto del informe *(idea de TableSeer, Liu et al. 2007)*.
- [ ] **Alineación multi-referencia de columnas:** al asignar tokens a columnas, comprobar coincidencia en `x_left`, `x_center` y `x_right` dentro de una tolerancia $\tau$, en lugar de depender solo de un borde o del centro *(idea de Tran et al., 2015)*.
- [ ] **Detección de grilla por huecos horizontales:** usar la distancia entre tokens y la repetición de intervalos entre filas para separar celdas y descartar párrafos alineados por casualidad *(idea de Kim & Hwang, 2020)*.
- [ ] **Limpieza Unicode previa:** asegurar que todo extractor pase por `limpiar_texto()` para normalizar el guion invisible de VeEX (`\u00ad`), menos matemático (`\u2212`), en-dash (`\u2013`) y espacios no separables (`\u00a0`).

## 2. Pruebas y validaciones clave
- [ ] **ATE (cláusula 8.2.4 / `OBS-L07`):** verificar con la Lectura 2 (`F1`) que $\text{ATE} = 13{,}820\text{ dB}$ frente a $14{,}351\text{ dB}$ medidos y se genere `OBS-L07`.
- [ ] **Medición bidireccional (`A→B` y `B→A`):** probar con casos sintéticos / CSV el emparejamiento reflejado ($x' = L_{B\to A} - x_{B\to A}$) y la media con signo $(\text{Pérdida}_{A\to B} + \text{Pérdida}_{B\to A})/2$ (apartados 7.2 y 7.3).
- [ ] **Interfaz gráfica (GUI) y reporte exportable:** verificar tabla salto por salto, resumen, valores fuera de rango en rojo y captura manual de respaldo ante formato desconocido.
