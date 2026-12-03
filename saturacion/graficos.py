"""Figuras Plotly."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import estilo, motor
from .motor import Contexto, Resuelta

estilo.registrar_plantilla()


@dataclass(frozen=True)
class Vista:
    lectura: str = "sostenida"
    metrica: str = "saturacion"
    retorno: str = "marginal"
    relativo: bool = True
    x_max: float = 3.0


def etiquetas(v: Vista) -> dict:
    if v.lectura == "vuelo":
        x = "ω · múltiplo del vuelo (1 = histórico)" if v.relativo else "Inversión total del vuelo (USD)"
        y = {"saturacion": "Saturación media diaria", "ventas": "Ventas atribuidas en el vuelo",
             "ingreso": "Ingreso atribuido en el vuelo (USD)"}[v.metrica]
    else:
        if v.lectura == "sostenida":
            x = "Inversión diaria sostenida (× típica)" if v.relativo else "Inversión diaria sostenida (USD/día)"
        else:
            x = "Adstock (× adstock típico)" if v.relativo else "Adstock (unidades)"
        y = {"saturacion": "Saturación (% del máximo)", "ventas": "Ventas atribuidas por día",
             "ingreso": "Ingreso atribuido por día (USD)"}[v.metrica]
    if v.retorno == "roas":
        ret = "ROAS (ingreso / inversión)"
    elif v.retorno == "mroas":
        ret = "mROAS (ingreso del siguiente USD)"
    else:
        que = {"saturacion": "saturación", "ventas": "ventas", "ingreso": "ingreso"}[v.metrica]
        por = "1× típico" if v.relativo else ("+1.000 USD" if v.lectura != "adstock" else "+1.000 de adstock")
        ret = f"Δ {que} por {por}"
    return {"x": x, "y": y, "retorno": ret}


def calcular(resueltas: list[Resuelta], ctx: Contexto, vista: Vista) -> list[motor.Curva]:
    ref_max = motor.ref_maxima(resueltas, vista.lectura)
    return [motor.curva(r, ctx, vista.lectura, vista.metrica, vista.retorno, vista.relativo, vista.x_max, ref_max)
            for r in resueltas]


def curvas_coincidentes(curvas: list[motor.Curva]) -> int:
    """Número de curvas que quedan ocultas por ser idénticas a otra."""
    vistas = set()
    for c in curvas:
        vistas.add((np.round(c.x, 6).tobytes(), np.round(c.y, 8).tobytes()))
    return len(curvas) - len(vistas)


def _formato_y(fig, metrica: str, **kw):
    if metrica == "saturacion":
        fig.update_yaxes(tickformat=".0%", **kw)


def _hover_y(metrica: str) -> str:
    return "%{y:.1%}" if metrica == "saturacion" else "%{y:,.1f}"


def _traza(c, y, e, nombre, hover, leyenda, mostrar, ancho=2.0, **kw):
    return go.Scatter(x=c.x, y=y, mode="lines", name=leyenda, legendgroup=e["grupo"], showlegend=mostrar,
                      line=dict(color=e["color"], width=ancho, dash=e["trazo"]),
                      hovertemplate=f"{hover}<extra>{nombre}</extra>", **kw)


def superpuesto(resueltas, curvas, estilos, vista: Vista, param: str | None, tipo: str = "respuesta",
                relleno: bool = True) -> go.Figure:
    et = etiquetas(vista)
    es_ret = tipo == "retorno"
    n = len(curvas)
    fig = go.Figure()
    vistos = set()
    unificado = n <= 8
    for r, c, e in zip(resueltas, curvas, estilos):
        y = c.retorno if es_ret else c.y
        hover = "%{y:,.4g}" if es_ret and not (vista.retorno == "marginal" and vista.metrica == "saturacion") else _hover_y(vista.metrica)
        if not unificado:
            hover = f"x = %{{x:,.3g}}<br>y = {hover}"
        extra = {}
        if relleno and not es_ret and n <= 3:
            extra = dict(fill="tozeroy", fillcolor=estilo.con_alpha(e["color"], 0.10))
        fig.add_trace(_traza(c, y, e, r.v.nombre, hover, e["grupo"] if param else r.v.nombre,
                             e["grupo"] not in vistos, 2.2 if n <= 12 else 1.6, **extra))
        vistos.add(e["grupo"])
    if not es_ret:
        # punto típico / histórico de cada versión
        fig.add_trace(go.Scatter(
            x=[c.punto[0] for c in curvas], y=[c.punto[1] for c in curvas], mode="markers", name="Nivel típico",
            marker=dict(size=9, symbol="diamond", color=[e["color"] for e in estilos],
                        line=dict(color=estilo.SUPERFICIE, width=2)),
            text=[r.v.nombre for r in resueltas], hovertemplate="%{text}<br>x = %{x:,.3g}<extra>Nivel típico</extra>",
            hoverinfo="skip" if unificado else None, showlegend=False))
        if vista.metrica == "saturacion":
            for nivel, txt in ((0.6, "60 % · zona intermedia"), (0.8, "80 % · cerca del techo")):
                fig.add_hline(y=nivel, line=dict(color=estilo.EJE, width=1, dash="dot"),
                              annotation_text=txt, annotation_position="top left",
                              annotation_font=dict(size=10, color=estilo.TINTA_2))
    if vista.relativo:
        fig.add_vline(x=1, line=dict(color=estilo.EJE, width=1, dash="dash"))
    if es_ret and vista.retorno == "mroas":
        fig.add_hline(y=1, line=dict(color=estilo.ORO, width=1, dash="dash"),
                      annotation_text="equilibrio · mROAS = 1", annotation_font=dict(size=10, color=estilo.ORO))
    titulo = et["retorno"].split(" (")[0] if es_ret else et["y"].split(" (")[0]
    filas_leyenda = int(np.ceil(len(vistos) / 4))
    fig.update_layout(
        title_text=("Retorno · " if es_ret else "Respuesta · ") + titulo,
        height=(420 if es_ret else 520) + 22 * min(filas_leyenda, 8),
        hovermode="x unified" if unificado else "closest",
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0,
                    title_text=f"Color: {estilo.NOMBRE_PARAM[param]}  " if param else ""),
        margin=dict(b=70 + 22 * min(filas_leyenda, 8)),
    )
    fig.update_xaxes(title_text=et["x"], rangemode="tozero")
    fig.update_yaxes(title_text=et["retorno"] if es_ret else et["y"], rangemode="tozero")
    if not es_ret or vista.retorno == "marginal":
        _formato_y(fig, vista.metrica)
    if es_ret:
        tope = _tope_retorno(curvas)
        if tope:
            fig.update_yaxes(range=[0, tope if vista.retorno == "marginal" else max(tope, 1.2)])
    return fig


def _tope_retorno(curvas) -> float | None:
    maximos = []
    for c in curvas:
        ok = np.isfinite(c.retorno)
        y, x = c.retorno[ok], c.x[ok]
        if y.size and np.argmax(y) <= 2:          # decrece desde 0 (s < 1, ROAS cóncavo): se ignora el arranque
            y = y[x >= 0.12 * c.x.max()]
        sel = y
        if sel.size:
            maximos.append(sel.max())
    return float(max(maximos) * 1.15) if maximos and max(maximos) > 0 else None


# ---------------------------------------------------------------------------
# Rejilla: un panel por configuración
# ---------------------------------------------------------------------------
def texto_tipico(c: motor.Curva, vista: Vista) -> str:
    nombre = "ω = 1" if vista.lectura == "vuelo" else "típico"
    valor = f"{estilo.num(100 * c.punto[1], 1)} %" if vista.metrica == "saturacion" else estilo.compacto(c.punto[1])
    return f"{nombre}: {valor}"


def rejilla(resueltas, curvas, estilos, vista: Vista, es_ret: bool = False, ncols: int = 3) -> go.Figure:
    et = etiquetas(vista)
    ncols = min(ncols, len(resueltas))
    filas = int(np.ceil(len(resueltas) / ncols))
    alto = 280 * filas + 130
    titulos = [f"<b>{r.v.nombre}</b><br>{texto_tipico(c, vista)}" for r, c in zip(resueltas, curvas)]
    fig = make_subplots(rows=filas, cols=ncols, shared_xaxes="all", shared_yaxes="all", subplot_titles=titulos,
                        horizontal_spacing=0.022, vertical_spacing=70 / alto)
    for k, (r, c, e) in enumerate(zip(resueltas, curvas, estilos)):
        i, j = k // ncols + 1, k % ncols + 1
        marginal_pct = es_ret and vista.retorno == "marginal" and vista.metrica == "saturacion"
        hover = "x = %{x:,.3g}<br>y = " + ("%{y:,.4g}" if es_ret and not marginal_pct else _hover_y(vista.metrica))
        extra = {} if es_ret else dict(fill="tozeroy", fillcolor=estilo.con_alpha(e["color"], 0.10))
        fig.add_trace(_traza(c, c.retorno if es_ret else c.y, e, r.v.nombre, hover, r.v.nombre, False, **extra),
                      row=i, col=j)
        if not es_ret:
            fig.add_trace(go.Scatter(x=[c.punto[0]], y=[c.punto[1]], mode="markers", showlegend=False,
                                     marker=dict(size=9, symbol="diamond", color=e["color"],
                                                 line=dict(color=estilo.SUPERFICIE, width=2)),
                                     hoverinfo="skip"), row=i, col=j)
    fig.update_annotations(font=dict(size=11.5, color=estilo.TINTA))
    fig.update_layout(title_text="Rejilla · " + ("retorno" if es_ret else "respuesta") + " por configuración",
                      height=alto, margin=dict(t=108, b=72, l=74))
    fig.update_layout(title=dict(y=1, yref="container", pad=dict(t=16)))
    fig.update_xaxes(rangemode="tozero")
    fig.update_yaxes(rangemode="tozero")
    if vista.relativo:
        fig.add_vline(x=1, line=dict(color=estilo.EJE, width=1, dash="dash"), row="all", col="all")
    if es_ret:
        tope = _tope_retorno(curvas)
        if tope:
            fig.update_yaxes(range=[0, tope])
    if not es_ret or vista.retorno == "marginal":
        _formato_y(fig, vista.metrica)
    fig.add_annotation(text=et["x"], xref="paper", yref="paper", x=0.5, y=0, yshift=-46, showarrow=False,
                       font=dict(size=12, color=estilo.TINTA_2))
    fig.add_annotation(text=et["retorno"] if es_ret else et["y"], xref="paper", yref="paper", x=0, y=0.5, xshift=-58,
                       textangle=-90, showarrow=False, font=dict(size=12, color=estilo.TINTA_2))
    return fig


# ---------------------------------------------------------------------------
# Adstock en el tiempo
# ---------------------------------------------------------------------------
def pesos_adstock(resueltas, estilos, ctx: Contexto) -> go.Figure:
    """Pesos de cada combinación (α, max_lag) presente en las configuraciones elegidas."""
    pares = {}
    for r, e in zip(resueltas, estilos):
        pares.setdefault((r.v.alpha, r.v.max_lag), e["color"])
    fig = go.Figure()
    for (a, lag), color in pares.items():
        L = lag if lag is not None else min(max(motor.lag_efectivo(a, 0.01), 14), 60)
        w = motor.pesos(a, L, ctx.normalizado)
        etiqueta = f"α {a:g}" + ("" if lag is None else f" · max_lag {lag}")
        fig.add_trace(go.Scatter(x=np.arange(L + 1), y=w, mode="lines+markers",
                                 name=f"{etiqueta} · vida media {motor.vida_media(a):.1f} d",
                                 line=dict(color=color, width=2), marker=dict(size=6, color=color),
                                 hovertemplate="rezago %{x} d · peso %{y:.3f}<extra>" + etiqueta + "</extra>"))
    fig.update_layout(title_text="Pesos de recordación por rezago" + (" (normalizados)" if ctx.normalizado else ""),
                      height=400, showlegend=True,
                      legend=dict(x=1, xanchor="right", y=1, bgcolor="rgba(255,255,255,.85)"))
    fig.update_xaxes(title_text="Rezago (días)", rangemode="tozero")
    fig.update_yaxes(title_text="Peso", rangemode="tozero")
    return fig


def dinamica(resueltas, estilos, ctx: Contexto) -> go.Figure:
    x = ctx.x[ctx.mask]
    t = np.arange(1, len(x) + 1)
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.065, row_heights=[0.22, 0.39, 0.39],
                        subplot_titles=["Inversión diaria (USD)", "Adstock A(t)", "Saturación H(t)"])
    fig.add_trace(go.Bar(x=t, y=x, marker=dict(color=estilo.INVERSION, cornerradius=3), name="Inversión", showlegend=False,
                         hovertemplate="día %{x} · %{y:,.0f} USD<extra></extra>"), row=1, col=1)
    for r, e in zip(resueltas, estilos):
        for fila, y, fmt in ((2, r.a, "%{y:,.0f}"), (3, motor.hill(r.a, r.ec50, r.v.s), "%{y:.1%}")):
            fig.add_trace(go.Scatter(x=t, y=y, mode="lines", name=r.v.nombre, legendgroup=r.v.nombre,
                                     showlegend=fila == 2, line=dict(color=e["color"], width=2, dash=e["trazo"]),
                                     hovertemplate=fmt + f"<extra>{r.v.nombre}</extra>"), row=fila, col=1)
    fig.update_layout(title_text="Del gasto a la saturación, día a día", height=760, hovermode="x unified", bargap=0.25,
                      legend=dict(orientation="h", y=-0.085, x=0, yanchor="top"), margin=dict(b=120, t=86))
    fig.update_annotations(font=dict(size=12, color=estilo.TINTA_2))
    fig.update_xaxes(title_text="Día", row=3, col=1)
    fig.update_yaxes(rangemode="tozero")
    fig.update_yaxes(tickformat=".0%", row=3, col=1)
    return fig
