"""La medición editable nunca recibe las anotaciones que agrega el evaluador."""
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from imloptic.cable_lote import analizar_lote_cable
from imloptic.correlacion import analizar_bidireccional, comparar_ventanas
from imloptic.extraccion.api import cargar_archivo
from imloptic.extraccion.validacion import validar_extraccion
from imloptic.modelo import Medicion, ResultadoEvaluacion
from imloptic.observaciones import CatalogoObservaciones
from imloptic.reglas import cargar_configuracion, evaluar_medicion

CONFIG = Path(__file__).resolve().parents[3] / "config" / "umbrales_norma.json"
EXTENSIONES = {".pdf", ".csv", ".sor"}


@dataclass(eq=False)
class Traza:
    base: Medicion
    archivo: str
    grupo: int
    opciones: dict = field(default_factory=dict)
    par: int | None = None
    resultado: ResultadoEvaluacion | None = None
    nombre_reporte: str = ""

    @property
    def titulo(self):
        return f"{Path(self.archivo).name} · {self.base.lambda_nm} nm"


class Sesion:
    def __init__(self):
        self.cfg = cargar_configuracion(str(CONFIG))
        self.catalogo = CatalogoObservaciones()
        self.trazas: list[Traza] = []
        self.activa = None
        self.lote = None
        self._prox_grupo = 0

    def reservar_grupos(self, cantidad=1):
        inicio = self._prox_grupo
        self._prox_grupo += max(1, cantidad)
        return inicio

    def archivos_disco(self):
        return list(dict.fromkeys(t.archivo for t in self.trazas if Path(t.archivo).is_absolute()))

    def eliminar_trazas(self, seleccion):
        """Elimina una o varias trazas y devuelve (eliminadas, requiere_recorrelacionar_lote)."""
        objetivos = set(seleccion)
        if not objetivos:
            return 0, False
        archivos_antes = self.archivos_disco()
        idx_activa = self.trazas.index(self.activa) if self.activa in self.trazas else -1
        antes = len(self.trazas)
        self.trazas = [t for t in self.trazas if t not in objetivos]
        eliminadas = antes - len(self.trazas)
        if not eliminadas:
            return 0, False

        # Reasignar traza activa de forma predecible
        if not self.trazas:
            self.activa = None
        elif self.activa not in self.trazas:
            nuevo_idx = min(max(idx_activa, 0), len(self.trazas) - 1)
            self.activa = self.trazas[nuevo_idx]

        # Recalcular las trazas restantes por si se rompió un par bidireccional
        if self.trazas:
            self.recalcular()

        archivos_despues = self.archivos_disco()
        if len(archivos_despues) < 2:
            self.lote = None
            return eliminadas, False
        requiere_lote = archivos_despues != archivos_antes
        if requiere_lote:
            self.lote = None
        return eliminadas, requiere_lote

    def asociada(self, t):
        if t.par is None:
            return None
        candidatas = [
            x
            for x in self.trazas
            if x.par == t.par
            and x.base.sentido != t.base.sentido
            and x.base.lambda_nm == t.base.lambda_nm
        ]
        if len(candidatas) == 1:
            propias = [
                x
                for x in self.trazas
                if x.par == t.par
                and x.base.sentido == t.base.sentido
                and x.base.lambda_nm == t.base.lambda_nm
            ]
            if len(propias) == 1:
                return candidatas[0]
        return None

    def evaluar(self, t, cfg):
        m = deepcopy(t.base)
        validar_extraccion(m, float(cfg["tolerancia_cierre_dB"]))
        res = evaluar_medicion(
            m,
            cfg,
            self.catalogo,
            es_bidireccional=self.asociada(t) is not None,
            **t.opciones,
        )
        if t.nombre_reporte:
            res.nombre_reporte_sugerido = t.nombre_reporte
        return res

    def recalcular(self, cfg=None):
        # Se publican los cambios juntos para evitar mezclar criterios distintos.
        cfg = self.cfg if cfg is None else cfg
        resultados = [self.evaluar(t, cfg) for t in self.trazas]
        self.cfg = cfg
        for t, res in zip(self.trazas, resultados):
            t.resultado = res

    def comparar(self):
        t = self.activa
        if t is None:
            return None, None
        ventanas = bidir = None
        hermanas = [x.resultado.medicion for x in self.trazas if x.grupo == t.grupo]
        bandas = [[m for m in hermanas if abs(m.lambda_nm - onda) <= 35] for onda in (1310, 1550)]
        if all(len(b) == 1 for b in bandas) and any(t.resultado.medicion is b[0] for b in bandas):
            ventanas = comparar_ventanas(bandas[0][0], bandas[1][0], self.cfg, self.catalogo)
        otra = self.asociada(t)
        if otra:
            ab, ba = (t, otra) if t.base.sentido == "OE" else (otra, t)
            bidir = analizar_bidireccional(
                ab.resultado.medicion,
                ba.resultado.medicion,
                self.cfg,
                self.catalogo,
            )
        return ventanas, bidir


class Carga(QThread):
    """Solo procesa datos. La ventana incorpora el resultado tras finished."""

    progreso = Signal(str)

    def __init__(self, rutas, modo, sesion):
        super().__init__()
        self.rutas = rutas
        self.modo = modo
        self.cfg = deepcopy(sesion.cfg)
        self.inicio = sesion.reservar_grupos(len(rutas) or 1)
        self.anteriores = sesion.archivos_disco()
        self.nuevas = []
        self.errores = []
        self.lote = sesion.lote
        self.validas = []

    def run(self):
        try:
            for i, ruta in enumerate(self.rutas):
                self.progreso.emit(f"Leyendo {i + 1}/{len(self.rutas)} · {Path(ruta).name}")
                try:
                    meds, formato, error = cargar_archivo(ruta, self.cfg["tolerancia_cierre_dB"])
                    if error or not meds:
                        raise ValueError(error or "Sin mediciones")
                    for m in meds:
                        if not m.eventos:
                            raise ValueError("Tabla de eventos vacía")
                        t = Traza(m, ruta, self.inicio + i)
                        if self.modo == "par":
                            t.par = self.inicio
                            m.sentido = ("OE", "EO")[i]
                        self.nuevas.append(t)
                    self.validas.append(ruta)
                except Exception as exc:
                    self.errores.append(f"{Path(ruta).name} · {exc}")
            self.validas = list(dict.fromkeys(self.anteriores + self.validas))
            if len(self.validas) >= 2 and (self.nuevas or self.modo == "actualizar"):
                self.lote = None
                self.progreso.emit("Correlacionando fallas de los archivos originales…")
                self.lote = analizar_lote_cable(self.validas, cfg=self.cfg)
            elif len(self.validas) < 2:
                self.lote = None
        except Exception as exc:
            self.errores.append(f"Lote · {exc}")
