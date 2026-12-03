"""Sistema visual: tema claro, paleta validada para superficie blanca, plantilla Plotly y CSS."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

PLANO = "#F5F6F8"
SUPERFICIE = "#FFFFFF"
ELEVADA = "#F7F8FA"
TINTA = "#141824"
TINTA_2 = "#596174"
REJILLA = "#E9EBF0"
EJE = "#C2C8D3"
BORDE = "rgba(15,23,42,0.10)"
ORO = "#8C6A24"          # acento de interfaz; nunca identifica una serie
INVERSION = "#B9A272"    # barras de inversión (no es una versión)

FUENTE = "'Segoe UI Variable Text', 'Segoe UI', Inter, system-ui, -apple-system, sans-serif"

# Categórica (orden fijo; nunca se recicla: por encima de 8 versiones se colorea por parámetro)
CATEGORICA = {
    "Azul": "#257de0", "Naranja": "#f47230", "Aguamarina": "#00b894", "Ámbar": "#f2a600",
    "Magenta": "#ee7fac", "Verde": "#008a17", "Violeta": "#6a4ce2", "Rojo": "#ec4647",
}
OPCIONES_COLOR = ["Auto", *CATEGORICA]
# Secuencial de un solo tono (claro -> oscuro) para parámetros ordenados
RAMPA = ["#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1a62bb", "#1757ac", "#0f4a96", "#0e3d7e"]
TRAZOS = ["solid", "dash", "dot", "dashdot"]
TRAZOS_MPL = {"solid": "-", "dash": "--", "dot": ":", "dashdot": "-."}

NOMBRE_PARAM = {"alpha": "α adstock", "ec": "EC50", "s": "pendiente s", "max_lag": "max_lag"}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def con_alpha(color: str, a: float) -> str:
    r, g, b = _rgb(color)
    return f"rgba({r},{g},{b},{a})"


def rampa(n: int) -> list[str]:
    """n pasos ordenados de la rampa secuencial (interpolados si n > 10)."""
    if n <= 1:
        return [RAMPA[5]]
    base = np.array([_rgb(c) for c in RAMPA], dtype=float)
    pos = np.linspace(0, len(RAMPA) - 1, n)
    canales = [np.interp(pos, np.arange(len(RAMPA)), base[:, i]) for i in range(3)]
    return ["#%02x%02x%02x" % tuple(int(round(c[k])) for c in canales) for k in range(n)]


def param_mas_variado(versiones) -> str:
    cuenta = {p: len({getattr(v, p) for v in versiones}) for p in ("s", "ec", "alpha", "max_lag")}
    return max(cuenta, key=cuenta.get)


def asignar_colores(versiones, modo: str = "auto") -> tuple[list[dict], str | None]:
    """Estilo por versión: {color, trazo, grupo}. Devuelve también el parámetro usado (None = por versión)."""
    if not versiones:
        return [], None
    if modo in ("auto", "version") and len(versiones) <= len(CATEGORICA):
        usados = {v.color for v in versiones if v.color in CATEGORICA}
        libres = [c for n, c in CATEGORICA.items() if n not in usados] + list(CATEGORICA.values())
        estilos, i = [], 0
        for v in versiones:
            if v.color in CATEGORICA:
                color = CATEGORICA[v.color]
            else:
                color, i = libres[i], i + 1
            estilos.append({"color": color, "trazo": "solid", "grupo": v.nombre})
        return estilos, None
    param = modo if modo in NOMBRE_PARAM else param_mas_variado(versiones)
    valores = sorted({getattr(v, param) for v in versiones})
    colores = dict(zip(valores, rampa(len(valores))))
    simbolo = {"alpha": "α", "ec": "EC50", "s": "s", "max_lag": "max_lag"}[param]
    return [{"color": colores[getattr(v, param)], "trazo": "solid",
             "grupo": f"{simbolo} = {getattr(v, param):.4g}" if getattr(v, param) is not None else f"{simbolo} = ∞"} for v in versiones], param


def registrar_plantilla() -> str:
    eje = dict(gridcolor=REJILLA, linecolor=EJE, zerolinecolor=EJE, tickcolor=EJE, ticks="outside", ticklen=4,
               tickfont=dict(color=TINTA_2, size=11), title=dict(font=dict(color=TINTA_2, size=12), standoff=10),
               showline=True, zeroline=False, automargin=True)
    pio.templates["premium"] = go.layout.Template(layout=dict(
        paper_bgcolor=SUPERFICIE, plot_bgcolor=SUPERFICIE,
        font=dict(family=FUENTE, color=TINTA, size=12),
        title=dict(font=dict(size=15, color=TINTA), x=0.012, xanchor="left", y=0.975, yanchor="top"),
        colorway=list(CATEGORICA.values()),
        xaxis=eje, yaxis=eje,
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=TINTA_2, size=11)),
        hoverlabel=dict(bgcolor=SUPERFICIE, bordercolor=EJE, font=dict(color=TINTA, family=FUENTE, size=12)),
        margin=dict(l=62, r=24, t=62, b=56),
        separators=",.",
    ))
    pio.templates.default = "premium"
    return "premium"


CSS = f"""
<style>
.stApp {{
  background:
    radial-gradient(1100px 460px at 12% -10%, rgba(185,162,114,0.14), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(37,125,224,0.07), transparent 62%),
    {PLANO};
}}
html, body, .stApp, .stMarkdown, button, input, textarea {{ font-family: {FUENTE}; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1560px; }}
section[data-testid="stSidebar"] {{ background: {SUPERFICIE}; border-right: 1px solid {BORDE}; }}

.hero {{ padding: 4px 0 18px; border-bottom: 1px solid {BORDE}; margin-bottom: 18px; }}
.hero .sobre {{ color: {ORO}; font-size: 11px; letter-spacing: .28em; text-transform: uppercase; font-weight: 700; }}
.hero h1 {{ font-size: 34px; font-weight: 650; letter-spacing: -0.02em; margin: 6px 0 4px; padding: 0; color: {TINTA}; }}
.hero p {{ color: {TINTA_2}; margin: 0; font-size: 14px; }}

.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin: 4px 0 16px; }}
.kpi {{ background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: 14px; padding: 14px 16px 13px;
        box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 10px 28px rgba(15,23,42,.06); position: relative; overflow: hidden; }}
.kpi::before {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 2px;
        background: linear-gradient(90deg, {ORO}, rgba(140,106,36,0) 70%); }}
.kpi .l {{ color: {TINTA_2}; font-size: 10.5px; letter-spacing: .14em; text-transform: uppercase; }}
.kpi .v {{ color: {TINTA}; font-size: 25px; font-weight: 600; margin-top: 5px; letter-spacing: -0.01em; }}
.kpi .d {{ color: {TINTA_2}; font-size: 12px; margin-top: 2px; }}

.nota {{ border: 1px solid rgba(140,106,36,.30); background: rgba(185,162,114,.12); border-radius: 12px;
         padding: 11px 15px; margin: 4px 0 14px; font-size: 13px; color: {TINTA}; line-height: 1.55; }}
.nota b {{ color: {ORO}; }}

.vacio {{ background: {SUPERFICIE}; border: 1px dashed {EJE}; border-radius: 18px; padding: 46px 40px; text-align: center; }}
.vacio h3 {{ margin: 0 0 8px; padding: 0; font-weight: 650; color: {TINTA}; }}
.vacio p {{ margin: 4px auto; color: {TINTA_2}; max-width: 680px; font-size: 14px; line-height: 1.6; }}

div[data-testid="stPlotlyChart"] {{ background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: 16px;
         overflow: hidden; box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 14px 34px rgba(15,23,42,.07); }}
div[data-testid="stExpander"] details {{ background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: 12px; }}
button[data-baseweb="tab"] {{ letter-spacing: .02em; }}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {{ border-radius: 10px; }}
</style>
"""


def kpi(etiqueta: str, valor: str, detalle: str = "") -> str:
    return f'<div class="kpi"><div class="l">{etiqueta}</div><div class="v">{valor}</div><div class="d">{detalle}</div></div>'


def num(v: float, dec: int = 0) -> str:
    """Formato es-CO: coma decimal, punto de miles."""
    if v is None or not np.isfinite(v):
        return "—" if v is None or np.isnan(v) else "∞"
    return f"{v:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def compacto(v: float) -> str:
    if v is None or not np.isfinite(v):
        return num(v)
    if abs(v) >= 1e6:
        return f"{num(v / 1e6, 1)} M"
    if abs(v) >= 1e4:
        return f"{num(v / 1e3, 1)} mil"
    return num(v, 0 if abs(v) >= 100 else 2)
