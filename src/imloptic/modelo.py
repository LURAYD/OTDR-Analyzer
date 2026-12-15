from __future__ import annotations #Como dice el nombre, permite usar anotaciones de tipo que se refieren a clases que aún no han sido definidas en el momento de la anotación.

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Observacion:
    codigo: str
    clausula: str
    texto: str
    severidad: str = "INFORMATIVO"
    pos_km: Optional[float] = None


@dataclass
class Evento:
    n: int
    tipo: str  # inicio, empalme, ganancia, conector, fin, fin_alcance
    pos_km: float
    perdida_dB: Optional[float]
    reflectancia_dB: Optional[float]
    tipo_original: str
    perdida_estimada: bool = False
    reflectancia_estimada: bool = False
    estado: str = ""
    clausula: str = ""
    observaciones: list[Observacion] = field(default_factory=list)


@dataclass
class Seccion:
    inicio_km: float
    fin_km: float
    longitud_km: float
    perdida_dB: float
    pendiente_dB_km: float
    pendiente_por_niveles_dB_km: Optional[float] = None
    perdida_por_niveles_dB: Optional[float] = None
    estado: str = ""
    clausula: str = ""
    observaciones: list[Observacion] = field(default_factory=list)


@dataclass
class ValidacionCierre:
    valido: bool
    suma_secciones_dB: float
    suma_eventos_dB: float
    total_calculado_dB: float
    perdida_tramo_dB: float
    diferencia_dB: float
    posiciones_crecientes: bool
    longitudes_consistentes: bool
    detalle: str = ""


@dataclass
class Medicion:
    formato: str
    equipo: str
    serie: str
    fecha: str
    calibracion: Optional[str]
    lambda_nm: int
    pulso_ns: float
    alcance_km: float
    ior: float
    longitud_km: float
    perdida_tramo_dB: float
    orl_dB: Optional[float]
    origen: str = ""
    extremo: str = ""
    fibra: str = ""
    cable: str = ""
    operario: str = ""
    empresa: str = ""
    archivo_origen: str = ""
    sentido: str = "OE"  # OE (A->B) o EO (B->A)
    duracion_s: Optional[float] = None
    rbs_dB: Optional[float] = None
    semaforo_equipo: Optional[str] = None
    umbrales_equipo: dict = field(default_factory=dict)
    fecha_ambigua: bool = False
    viavi_modo_columna: Optional[str] = None  # "pendiente" | "atenuacion"
    eventos: list[Evento] = field(default_factory=list)
    secciones: list[Seccion] = field(default_factory=list)
    validacion_cierre: Optional[ValidacionCierre] = None
    curva_km: list[float] = field(default_factory=list)
    curva_dB: list[float] = field(default_factory=list)


@dataclass
class CriterioResumen:
    criterio: str
    clausula: str
    valor: str
    umbral: str
    resultado: str  # CUMPLE, NO CUMPLE, NO CONCLUYENTE, NO EVALUABLE, INFORMATIVO


@dataclass
class HallazgoIntegridad:
    codigo: str
    titulo: str
    detalle: str
    clausula: str  


@dataclass
class ResultadoEvaluacion:
    medicion: Medicion
    veredicto: str
    veredicto_base: str  # "EN BUENAS CONDICIONES" | "NO CONFORME"
    es_preliminar: bool
    es_referencial: bool
    medicion_incompleta: bool
    empalmes_total: int
    empalmes_sobre_010: int
    media_empalmes_dB: Optional[float]
    max_empalme_dB: Optional[float]
    ganancias_count: int
    secciones_evaluables: int
    secciones_en_tolerancia: int
    secciones_fuera: int
    secciones_cortas: int
    media_pendiente_ponderada: Optional[float]
    conectores_intermedios_total: int
    conectores_intermedios_no_cumplen: int
    origen_cumple: Optional[bool]
    extremo_cumple: Optional[bool]
    ate_calculado_dB: Optional[float]
    criterios: list[CriterioResumen] = field(default_factory=list)
    observaciones: list[Observacion] = field(default_factory=list)
    hallazgos_integridad: list[HallazgoIntegridad] = field(default_factory=list)
    nombre_reporte_sugerido: str = ""


@dataclass
class ParVentanas:
    pos_1310_km: Optional[float]
    perdida_1310_dB: Optional[float]
    pos_1550_km: Optional[float]
    perdida_1550_dB: Optional[float]
    diferencia_dB: Optional[float]
    gamma_espectral: Optional[float]
    radio_estimado_mm: Optional[str]
    diagnostico: str
    clausula: str = ""
    es_no_conforme: bool = False


@dataclass
class ResultadoVentanas:
    pares: list[ParVentanas]
    curvaturas_confirmadas: int
    solo_1550_count: int
    tolerancia_m: float
    observaciones: list[Observacion] = field(default_factory=list)


@dataclass
class ParBidireccional:
    pos_ab_km: Optional[float]
    pos_ba_reflejada_km: Optional[float]
    tipo: str
    perdida_ab_dB: Optional[float]
    perdida_ba_dB: Optional[float]
    perdida_real_dB: Optional[float]
    delta_k_dB: Optional[float]
    delta_mfd_pct: Optional[float]
    estado: str
    diagnostico: str


@dataclass
class ResultadoBidireccional:
    pares: list[ParBidireccional]
    media_empalmes_real_dB: Optional[float]
    ganancias_resueltas: int
    tolerancia_m: float
    observaciones: list[Observacion] = field(default_factory=list)


@dataclass
class FallaCorrelacionada:
    pos_media_km: float
    fibras_afectadas: list[str]
    perdidas_dB: list[float]
    observacion: Observacion


@dataclass
class ResultadoLoteCable:
    resultados: list[ResultadoEvaluacion]
    fallas_correlacionadas: list[FallaCorrelacionada]
    total_mediciones: int
    conformes: int
    no_conformes: int
