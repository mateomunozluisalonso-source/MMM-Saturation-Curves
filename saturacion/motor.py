"""Motor numérico: adstock (MediaPulse, Meridian, acumulativo), Hill, lecturas de curva y métricas.

Modo MediaPulse:
    A_t = sum_{l=0..max_lag} alpha^l * X_{t-l}     adstock geométrico diario SIN normalizar
    H_t = A_t^s / (A_t^s + EC50^s),  EC50 = k * mediana(A_t)
    G(alpha) = sum_{l=0..max_lag} alpha^l,  típico = mediana(A) / G(alpha)
    ventas/día(u) = beta * Hill(u / típico; k, s)   u = inversión diaria sostenida

max_lag es un parámetro de cada versión. validar.py comprueba que los cálculos coinciden con MediaPulse.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

# ---------------------------------------------------------------------------
# Modos de adstock y bases del EC50
# ---------------------------------------------------------------------------
MODOS = {
    "mediapulse": {"nombre": "MediaPulse · geométrico sin normalizar", "corto": "MediaPulse",
                   "normalizado": False, "lag": 14, "base": "mediana_adstock",
                   "formula": r"A_t=\sum_{l=0}^{L}\alpha^{l}X_{t-l}"},
    "meridian": {"nombre": "Meridian · geométrico normalizado", "corto": "Meridian",
                 "normalizado": True, "lag": 8, "base": "escala_inversion",
                 "formula": r"A_t=\frac{\sum_{l=0}^{L}\alpha^{l}X_{t-l}}{\sum_{l=0}^{L}\alpha^{l}}"},
    "acumulativo": {"nombre": "Acumulativo ∞ · tipo Robyn", "corto": "Acumulativo ∞",
                    "normalizado": False, "lag": None, "base": "absoluto",
                    "formula": r"A_t=X_t+\alpha A_{t-1}\;\;\Rightarrow\;\;A_{ss}=\frac{u}{1-\alpha}"},
}

BASES_EC50 = {
    "mediana_adstock": {"nombre": "k × mediana del adstock (MediaPulse)", "simbolo": "k"},
    "escala_inversion": {"nombre": "× mediana de la inversión no nula (escala Meridian)", "simbolo": "ec"},
    "absoluto": {"nombre": "Valor absoluto en unidades de adstock", "simbolo": "EC50"},
}

LECTURAS = {
    "sostenida": "Inversión diaria sostenida",
    "adstock": "Respuesta vs adstock",
    "vuelo": "Escalado del vuelo completo",
}

METRICAS_Y = {"saturacion": "Saturación (% del máximo)", "ventas": "Ventas atribuidas", "ingreso": "Ingreso atribuido"}
METRICAS_RETORNO = {"marginal": "Respuesta marginal", "roas": "ROAS", "mroas": "mROAS"}

ALPHA_MAX = 0.99
LAG_MAX = 90
LAG_INFINITO_MAX = 1500


def pesos(alpha: float, max_lag: int, normalizado: bool = False) -> np.ndarray:
    w = float(alpha) ** np.arange(int(max_lag) + 1)
    return w / w.sum() if normalizado else w


def lag_efectivo(alpha: float, tol: float = 1e-6) -> int:
    """Rezagos necesarios para que alpha^l < tol (modo acumulativo)."""
    if alpha <= 0:
        return 0
    return int(min(np.ceil(np.log(tol) / np.log(min(alpha, ALPHA_MAX))), LAG_INFINITO_MAX))


def adstock(x: np.ndarray, alpha: float, max_lag: int | None = 14, normalizado: bool = False) -> np.ndarray:
    """Adstock geométrico truncado en max_lag. max_lag=None: recursión infinita A_t = X_t + alpha*A_{t-1}."""
    x = np.asarray(x, dtype=float)
    if max_lag is None:
        out = np.empty_like(x)
        acc = 0.0
        for i, v in enumerate(x):
            acc = v + alpha * acc
            out[i] = acc
        return out * (1 - alpha) if normalizado else out
    return np.convolve(x, pesos(alpha, max_lag, normalizado))[: len(x)]


def ganancia(alpha: float, max_lag: int | None, normalizado: bool = False) -> float:
    """G(alpha): adstock en estado estable por unidad de inversión diaria sostenida."""
    if normalizado:
        return 1.0
    if max_lag is None:
        return 1.0 / (1.0 - alpha)
    return float(pesos(alpha, max_lag).sum())


def vida_media(alpha: float) -> float:
    return float(np.log(0.5) / np.log(alpha)) if 0 < alpha < 1 else 0.0


def hill(a, ec50: float, s: float) -> np.ndarray:
    p = (np.maximum(np.asarray(a, dtype=float), 0.0) / ec50) ** s
    return p / (1.0 + p)


def hill_inversa(nivel: float, ec50: float, s: float) -> float:
    """Adstock necesario para alcanzar la saturación `nivel` (0-1)."""
    return float(ec50 * (nivel / (1 - nivel)) ** (1 / s))


def inflexion(ec50: float, s: float) -> float:
    """Punto de inflexión (solo curvas en S, s > 1)."""
    return float(ec50 * ((s - 1) / (s + 1)) ** (1 / s)) if s > 1 else float("nan")


def zona(sat: float) -> str:
    """Mismos umbrales que Analisis_medios.html de MediaPulse."""
    if sat >= 0.8:
        return "■ Cerca del techo"
    if sat >= 0.6:
        return "◆ Zona intermedia"
    return "▲ Con espacio para crecer"


# ---------------------------------------------------------------------------
# Versiones y contexto
# ---------------------------------------------------------------------------
@dataclass
class Version:
    nombre: str
    alpha: float
    ec: float                    # k, múltiplo de la escala de inversión o valor absoluto (según la base)
    s: float
    beta: float = 100.0          # ventas/día máximas atribuibles
    valor: float = 0.0           # ingreso por venta (0 = sin valor)
    tipico: float = float("nan") # inversión diaria típica propia (curvas publicadas de MediaPulse)
    color: str = "Auto"
    max_lag: int | None = None   # None: el del modo (en el acumulativo no hay truncado)


@dataclass
class Contexto:
    modo: str
    base: str
    x: np.ndarray                # inversión diaria, incluidos los días de calentamiento
    mask: np.ndarray             # días evaluados
    u0: float                    # inversión diaria típica del patrón (mediana de los días con inversión)
    patron: str = ""
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def normalizado(self) -> bool:
        return MODOS[self.modo]["normalizado"]

    def lag(self, max_lag=None) -> int | None:
        """Rezagos efectivos de una versión en este modo."""
        defecto = MODOS[self.modo]["lag"]
        if defecto is None:
            return None
        if max_lag is None or not np.isfinite(max_lag):
            return int(defecto)
        return int(max_lag)

    def adstock(self, alpha: float, max_lag: int | None = None) -> np.ndarray:
        key = (round(float(alpha), 8), self.lag(max_lag))
        if key not in self._cache:
            self._cache[key] = adstock(self.x, alpha, key[1], self.normalizado)[self.mask]
        return self._cache[key]

    def ganancia(self, alpha: float, max_lag: int | None = None) -> float:
        return ganancia(alpha, self.lag(max_lag), self.normalizado)


@dataclass
class Resuelta:
    """Una versión con su EC50 ya convertido a unidades de adstock."""
    v: Version
    G: float
    a: np.ndarray                # adstock del patrón en los días evaluados
    ec50: float                  # unidades de adstock
    ref: float                   # inversión diaria de referencia ("× típico" = 1)
    aviso: str = ""


def resolver(v: Version, ctx: Contexto) -> Resuelta:
    v = replace(v, max_lag=ctx.lag(v.max_lag))
    G = ctx.ganancia(v.alpha, v.max_lag)
    a = ctx.adstock(v.alpha, v.max_lag)
    propio = np.isfinite(v.tipico) and v.tipico > 0
    aviso = ""
    if ctx.base == "mediana_adstock":
        if propio:
            ref = float(v.tipico)
            ec50 = v.ec * G * ref
        else:
            mediana = float(np.median(a))
            if mediana <= 0:
                positivos = a[a > 0]
                mediana = float(np.median(positivos)) if positivos.size else G * ctx.u0
                aviso = ("La mediana del adstock es 0 (MediaPulse no modelaría esta serie): "
                         "se usa la mediana de los días con adstock > 0.")
            ref = mediana / G
            ec50 = v.ec * mediana
    else:
        ref = float(v.tipico) if propio else ctx.u0
        ec50 = v.ec * ref if ctx.base == "escala_inversion" else v.ec
    return Resuelta(v=v, G=G, a=a, ec50=float(ec50), ref=float(ref), aviso=aviso)


# ---------------------------------------------------------------------------
# Lecturas de la curva
# ---------------------------------------------------------------------------
@dataclass
class Curva:
    x: np.ndarray
    y: np.ndarray
    retorno: np.ndarray
    punto: tuple[float, float]    # nivel típico / histórico (x, y)


def _escala_y(v: Version, metrica: str) -> float:
    if metrica == "saturacion":
        return 1.0
    if metrica == "ventas":
        return v.beta
    return v.beta * v.valor


def curva(r: Resuelta, ctx: Contexto, lectura: str, metrica: str, retorno: str, relativo: bool,
          x_max: float, ref_max: float, n: int = 241) -> Curva:
    """Curva de una versión.

    relativo=True: eje X en múltiplos del nivel típico (o ω en el vuelo). En caso contrario, en dinero
    (o unidades de adstock), con una grilla común a todas las versiones (hasta x_max × ref_max).
    La Hill cumple dH/dx = s·H·(1−H)/x en cualquier escala lineal de x, de ahí el marginal analítico.
    """
    v = r.v
    if lectura == "vuelo":
        total = float(ctx.x[ctx.mask].sum())
        omega = np.linspace(0, x_max, n)
        omega_all = np.append(omega, 1.0)
        H = hill(np.outer(omega_all, r.a), r.ec50, v.s)
        h = H.sum(axis=1) if metrica != "saturacion" else H.mean(axis=1)
        d = (v.s * H * (1 - H))
        d = d.sum(axis=1) if metrica != "saturacion" else d.mean(axis=1)
        inversion = omega_all * total
        x_all = omega_all if relativo else inversion
        contrib = v.beta * H.sum(axis=1)
        marg_contrib = v.beta * (v.s * H * (1 - H)).sum(axis=1)
    else:
        if lectura == "sostenida":
            if relativo:
                m = np.linspace(0, x_max, n)
                u = np.append(m, 1.0) * r.ref
                x_all = np.append(m, 1.0)
            else:
                grid = np.linspace(0, x_max * ref_max, n)
                u = np.append(grid, r.ref)
                x_all = u
            A = r.G * u
        else:  # adstock
            if relativo:
                m = np.linspace(0, x_max, n)
                x_all = np.append(m, 1.0)
                A = x_all * r.G * r.ref
            else:
                grid = np.linspace(0, x_max * ref_max, n)
                A = np.append(grid, r.G * r.ref)
                x_all = A
            u = A / r.G
        h = hill(A, r.ec50, v.s)
        d = v.s * h * (1 - h)
        inversion = u
        contrib = v.beta * h
        marg_contrib = v.beta * d

    escala = _escala_y(v, metrica)
    y = escala * h
    with np.errstate(divide="ignore", invalid="ignore"):
        if retorno == "roas":
            ret = np.where(inversion > 0, contrib * v.valor / inversion, np.nan)
        elif retorno == "mroas":
            ret = np.where(inversion > 0, marg_contrib * v.valor / inversion, np.nan)
        else:
            por = 1.0 if relativo else 1000.0     # en dinero/unidades: por cada 1.000
            ret = np.where(x_all > 0, por * escala * d / x_all, np.nan)
    return Curva(x=x_all[:-1], y=y[:-1], retorno=ret[:-1], punto=(float(x_all[-1]), float(y[-1])))


def ref_maxima(resueltas: list[Resuelta], lectura: str) -> float:
    if not resueltas:
        return 1.0
    if lectura == "adstock":
        return max(r.G * r.ref for r in resueltas)
    return max(r.ref for r in resueltas)


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------
def equilibrio(r: Resuelta) -> float:
    """Mayor inversión diaria sostenida con mROAS >= 1 (búsqueda hasta 20 × típico, como publicar.py)."""
    v = r.v
    if v.valor <= 0:
        return float("nan")
    u = r.ref * 20 * np.arange(1, 4001) / 4000
    h = hill(r.G * u, r.ec50, v.s)
    m = v.valor * v.beta * v.s * h * (1 - h) / u
    arriba = np.flatnonzero(m >= 1)
    if arriba.size == 0:
        return float("nan")
    i = arriba[-1]
    return float(u[i]) if i < len(u) - 1 else float("inf")


def metricas(r: Resuelta, ctx: Contexto) -> dict:
    v = r.v
    sat = float(hill(r.G * r.ref, r.ec50, v.s))
    ventas = v.beta * sat
    marg = v.beta * v.s * sat * (1 - sat) / r.ref
    con_valor = v.valor > 0
    H = hill(r.a, r.ec50, v.s)
    total = float(ctx.x[ctx.mask].sum())
    contrib = float(v.beta * H.sum())
    eq = equilibrio(r)
    return {
        "version": v.nombre, "alpha": v.alpha, "ec": v.ec, "s": v.s,
        "max_lag": float("nan") if v.max_lag is None else v.max_lag, "beta": v.beta,
        "vida_media_dias": vida_media(v.alpha),
        "G_alpha": r.G,
        "ec50_adstock": r.ec50,
        "inversion_tipica_dia": r.ref,
        "saturacion_tipica": sat,
        "zona": zona(sat),
        "u50_dia": r.ec50 / r.G,
        "u80_dia": hill_inversa(0.8, r.ec50, v.s) / r.G,
        "u90_dia": hill_inversa(0.9, r.ec50, v.s) / r.G,
        "inflexion_dia": inflexion(r.ec50, v.s) / r.G,
        "ventas_dia": ventas,
        "ventas_por_1000_marginal": 1000 * marg,
        "roas_tipico": ventas * v.valor / r.ref if con_valor else float("nan"),
        "mroas_tipico": marg * v.valor if con_valor else float("nan"),
        "equilibrio_dia": eq,
        "vuelo_inversion": total,
        "vuelo_saturacion_media": float(H.mean()),
        "vuelo_ventas": contrib,
        "vuelo_roas": contrib * v.valor / total if con_valor and total > 0 else float("nan"),
        "cpa_vuelo": total / contrib if contrib > 0 else float("nan"),
    }
