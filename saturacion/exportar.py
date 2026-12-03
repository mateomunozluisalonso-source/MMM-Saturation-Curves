"""Resultados estáticos (PNG, PDF, CSV), informe HTML interactivo y ZIP descargable.

Las imágenes se dibujan con matplotlib (no requiere kaleido ni un navegador).
"""
from __future__ import annotations

import html
import io
import zipfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

from . import estilo, graficos, motor  # noqa: E402
from .graficos import Vista  # noqa: E402

# Solo las fuentes instaladas: en Linux (Streamlit Cloud) no existe Segoe UI
_INSTALADAS = {f.name for f in font_manager.fontManager.ttflist}
FUENTES = [f for f in ("Segoe UI", "Inter") if f in _INSTALADAS] + ["DejaVu Sans"]

RC = {
    "figure.facecolor": "#FFFFFF", "savefig.facecolor": "#FFFFFF", "axes.facecolor": estilo.SUPERFICIE,
    "axes.edgecolor": estilo.EJE, "axes.labelcolor": estilo.TINTA_2, "axes.titlecolor": estilo.TINTA,
    "text.color": estilo.TINTA, "xtick.color": estilo.TINTA_2, "ytick.color": estilo.TINTA_2,
    "grid.color": estilo.REJILLA, "grid.linewidth": 0.8, "axes.grid": True, "axes.spines.top": False,
    "axes.spines.right": False, "font.family": FUENTES, "font.size": 10,
    "axes.titlesize": 11, "axes.labelsize": 10, "legend.frameon": False, "legend.labelcolor": estilo.TINTA_2,
    "pdf.fonttype": 42,
}

PANELES_POR_PAGINA = 12
SERIES_POR_PAGINA = 8


def _miles(v, _=None):
    if abs(v) >= 1e6:
        return f"{estilo.num(v / 1e6, 1)} M"
    if abs(v) >= 1e4:
        return f"{estilo.num(v / 1e3, 0)} mil"
    if abs(v) >= 100 or v == int(v):
        return estilo.num(v, 0)
    return f"{v:g}".replace(".", ",")


def _ejes(ax, metrica: str | None = None):
    """Formato de ejes; en saturación el eje Y va en porcentaje."""
    ax.xaxis.set_major_formatter(FuncFormatter(_miles))
    if metrica == "saturacion":
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=None, symbol=" %"))
    else:
        ax.yaxis.set_major_formatter(FuncFormatter(_miles))
    ax.margins(x=0)


def _cabecera(fig, titulo: str, subtitulo: str = ""):
    alto = fig.get_figheight()
    fig.text(0.012, 1 - 0.16 / alto, "MMM · LABORATORIO DE SATURACIÓN", color=estilo.ORO, fontsize=8, va="top", weight="bold")
    fig.text(0.012, 1 - 0.34 / alto, titulo, color=estilo.TINTA, fontsize=16, va="top", weight="bold")
    if subtitulo:
        fig.text(0.012, 1 - 0.66 / alto, subtitulo, color=estilo.TINTA_2, fontsize=9.5, va="top")


def descripcion(ctx: motor.Contexto) -> str:
    lag = "sin truncar" if motor.MODOS[ctx.modo]["lag"] is None else "max_lag por configuración"
    return (f"Adstock {motor.MODOS[ctx.modo]['corto']} ({lag}) · EC50: {motor.BASES_EC50[ctx.base]['nombre']} · "
            f"patrón: {ctx.patron} · nivel típico {estilo.compacto(ctx.u0)} USD/día")


def paginas(elementos: list, n: int) -> list[list]:
    return [elementos[i:i + n] for i in range(0, len(elementos), n)]


def _sufijo(i: int, total: int) -> str:
    return "" if total == 1 else f"_{i + 1}"


def fig_superpuesto(resueltas, ctx, vista: Vista, modo_color: str = "auto", titulo: str = "Curvas superpuestas"):
    with plt.rc_context(RC):
        estilos, param = estilo.asignar_colores([r.v for r in resueltas], modo_color)
        curvas = graficos.calcular(resueltas, ctx, vista)
        et = graficos.etiquetas(vista)
        grupos = list(dict.fromkeys(e["grupo"] for e in estilos))
        ncol = min(len(grupos), 4 if param is None else 7)
        filas = int(np.ceil(len(grupos) / ncol))
        alto = 6.4 + 0.24 * filas
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, alto))
        for r, c, e in zip(resueltas, curvas, estilos):
            kw = dict(color=e["color"], lw=2.0 if len(curvas) <= 12 else 1.4, ls=estilo.TRAZOS_MPL[e["trazo"]])
            a1.plot(c.x, c.y, **kw)
            a2.plot(c.x, c.retorno, **kw)
            a1.plot(*c.punto, marker="D", ms=6, color=e["color"], mec=estilo.SUPERFICIE, mew=1.4)
        a1.set(xlabel=et["x"], ylabel=et["y"], title="Respuesta")
        a2.set(xlabel=et["x"], ylabel=et["retorno"], title="Retorno")
        _ejes(a1, vista.metrica)
        _ejes(a2, vista.metrica if vista.retorno == "marginal" else None)
        for a in (a1, a2):
            a.set_ylim(bottom=0)
            if vista.relativo:
                a.axvline(1, color=estilo.EJE, ls="--", lw=1)
        tope = graficos._tope_retorno(curvas)
        if tope:
            a2.set_ylim(0, max(tope, 1.2) if vista.retorno != "marginal" else tope)
        if vista.retorno == "mroas":
            a2.axhline(1, color=estilo.ORO, ls="--", lw=1)
        if vista.metrica == "saturacion":
            a1.set_ylim(0, 1.02)
            for nivel in (0.6, 0.8):
                a1.axhline(nivel, color=estilo.EJE, ls=":", lw=1)
        manejadores = [Line2D([], [], color=next(e["color"] for e in estilos if e["grupo"] == g), lw=2.4) for g in grupos]
        fig.legend(manejadores, grupos, loc="lower center", ncol=ncol, fontsize=9,
                   title=f"Color: {estilo.NOMBRE_PARAM[param]}" if param else None,
                   title_fontproperties={"size": 9})
        _cabecera(fig, titulo, descripcion(ctx))
        fig.tight_layout(rect=[0, (0.34 + 0.24 * filas) / alto, 1, 1 - 0.95 / alto])
    return fig


def figs_rejilla(resueltas, ctx, vista: Vista, modo_color: str = "auto", titulo: str = "Rejilla por configuración") -> list:
    """Un panel por configuración; PANELES_POR_PAGINA por figura. Eje Y común a todas las páginas."""
    with plt.rc_context(RC):
        estilos, _ = estilo.asignar_colores([r.v for r in resueltas], modo_color)
        curvas = graficos.calcular(resueltas, ctx, vista)
        et = graficos.etiquetas(vista)
        techo = max(float(np.nanmax(c.y)) for c in curvas) * 1.06 or 1.0
        ancho_x = max(float(c.x[-1]) for c in curvas)
        grupos = paginas(list(zip(resueltas, curvas, estilos)), PANELES_POR_PAGINA)
        figs = []
        for n, grupo in enumerate(grupos):
            ncols = min(len(resueltas), 3)
            filas = int(np.ceil(len(grupo) / ncols))
            alto = 3.0 * filas + 1.5
            fig, axes = plt.subplots(filas, ncols, figsize=(max(4.7 * ncols, 11), alto), sharex=True, sharey=True,
                                     squeeze=False)
            for ax in axes.flat[len(grupo):]:
                ax.axis("off")
            for ax, (r, c, e) in zip(axes.flat, grupo):
                ax.plot(c.x, c.y, color=e["color"], lw=2.2)
                ax.fill_between(c.x, c.y, color=e["color"], alpha=0.10)
                ax.plot(*c.punto, marker="D", ms=6, color=e["color"], mec=estilo.SUPERFICIE, mew=1.4)
                ax.set_title(f"{r.v.nombre}\n{graficos.texto_tipico(c, vista)}", fontsize=9.5)
                _ejes(ax, vista.metrica)
                ax.xaxis.set_tick_params(labelbottom=True)
                if vista.relativo:
                    ax.axvline(1, color=estilo.EJE, ls="--", lw=0.9)
            axes[0][0].set_xlim(0, ancho_x)
            axes[0][0].set_ylim(0, techo)
            fig.supxlabel(et["x"], color=estilo.TINTA_2, fontsize=10)
            fig.supylabel(et["y"], color=estilo.TINTA_2, fontsize=10)
            extra = f" ({n + 1}/{len(grupos)})" if len(grupos) > 1 else ""
            _cabecera(fig, titulo + extra, descripcion(ctx))
            fig.tight_layout(rect=[0, 0, 1, 1 - 0.95 / alto])
            figs.append(fig)
    return figs


def fig_dinamica(resueltas, ctx, modo_color: str = "auto", titulo: str = "Del gasto a la saturación, día a día"):
    resueltas = resueltas[:SERIES_POR_PAGINA]
    with plt.rc_context(RC):
        estilos, _ = estilo.asignar_colores([r.v for r in resueltas], modo_color)
        x = ctx.x[ctx.mask]
        t = np.arange(1, len(x) + 1)
        fig, axes = plt.subplots(3, 1, figsize=(15, 9.4), sharex=True, height_ratios=[1, 1.7, 1.7])
        axes[0].bar(t, x, color=estilo.INVERSION, width=0.75)
        for r, e in zip(resueltas, estilos):
            axes[1].plot(t, r.a, color=e["color"], lw=1.8, label=r.v.nombre)
            axes[2].plot(t, motor.hill(r.a, r.ec50, r.v.s), color=e["color"], lw=1.8)
        for ax, titulo_eje, metrica in zip(axes, ("Inversión diaria (USD)", "Adstock A(t)", "Saturación H(t)"),
                                           (None, None, "saturacion")):
            ax.set_title(titulo_eje, loc="left", fontsize=10, color=estilo.TINTA_2)
            _ejes(ax, metrica)
            ax.set_ylim(bottom=0)
        axes[2].set_xlabel("Día")
        fig.legend(*axes[1].get_legend_handles_labels(), loc="lower center", ncol=4, fontsize=9)
        _cabecera(fig, titulo, descripcion(ctx))
        fig.tight_layout(rect=[0, 0.07, 1, 1 - 0.95 / 9.4])
    return fig


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
ENCABEZADOS = {
    "version": "Configuración", "alpha": "α", "ec": "EC50", "s": "s", "max_lag": "max_lag", "beta": "β",
    "vida_media_dias": "Vida media (d)", "G_alpha": "G(α)", "ec50_adstock": "EC50 en adstock",
    "inversion_tipica_dia": "Inversión típica/día", "saturacion_tipica": "Saturación típica", "zona": "Zona",
    "u50_dia": "Inv./día al 50 %", "u80_dia": "Inv./día al 80 %", "u90_dia": "Inv./día al 90 %",
    "inflexion_dia": "Inflexión (inv./día)", "ventas_dia": "Ventas/día", "ventas_por_1000_marginal": "Ventas por +1.000 USD",
    "roas_tipico": "ROAS típico", "mroas_tipico": "mROAS típico", "equilibrio_dia": "Equilibrio mROAS=1",
    "vuelo_inversion": "Inversión vuelo", "vuelo_saturacion_media": "Saturación media vuelo", "vuelo_ventas": "Ventas vuelo",
    "vuelo_roas": "ROAS vuelo", "cpa_vuelo": "CPA vuelo",
}


def tabla_metricas(resueltas, ctx) -> pd.DataFrame:
    return pd.DataFrame([motor.metricas(r, ctx) for r in resueltas])


def tabla_formateada(df: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    dec = {"alpha": 2, "ec": 3, "s": 2, "vida_media_dias": 1, "G_alpha": 2, "ventas_dia": 1, "ventas_por_1000_marginal": 2,
           "roas_tipico": 2, "mroas_tipico": 2, "vuelo_roas": 2, "cpa_vuelo": 1}
    out = {}
    for c in columnas:
        col = df[c]
        if c in ("version", "zona"):
            out[ENCABEZADOS[c]] = col
        elif c == "max_lag":
            out[ENCABEZADOS[c]] = ["∞" if pd.isna(v) else f"{v:.0f}" for v in col]
        elif c.startswith(("saturacion", "vuelo_saturacion")):
            out[ENCABEZADOS[c]] = [f"{estilo.num(100 * v, 1)} %" for v in col]
        elif c in dec:
            out[ENCABEZADOS[c]] = [estilo.num(v, dec[c]) for v in col]
        else:
            out[ENCABEZADOS[c]] = [estilo.compacto(v) for v in col]
    return pd.DataFrame(out)


def tabla_curvas(resueltas, ctx, vista: Vista) -> pd.DataFrame:
    partes = []
    for r, c in zip(resueltas, graficos.calcular(resueltas, ctx, vista)):
        partes.append(pd.DataFrame({"version": r.v.nombre, "alpha": r.v.alpha, "ec": r.v.ec, "s": r.v.s,
                                    "max_lag": r.v.max_lag, "lectura": vista.lectura, "eje_x": c.x, vista.metrica: c.y,
                                    vista.retorno: c.retorno}))
    return pd.concat(partes, ignore_index=True)


def snippet(resueltas, ctx) -> str:
    lineas = [f"# {descripcion(ctx)}", f"NORMALIZADO = {ctx.normalizado}", "", "CONFIGURACIONES = ["]
    for r in resueltas:
        v = r.v
        lineas.append(f"    dict(nombre={v.nombre!r}, alpha={v.alpha:g}, ec={v.ec:g}, s={v.s:g}, max_lag={v.max_lag}, "
                      f"beta={v.beta:.6g}, ec50_adstock={r.ec50:.6g}),")
    lineas.append("]")
    if ctx.modo == "mediapulse" and ctx.base == "mediana_adstock":
        lineas += ["", "# Filas para curvas_manuales.xlsx de MediaPulse (alpha | EC50 = k | s).",
                   "# Allí max_lag es global: se define en la pestaña Modelo de config.xlsx."]
        lineas += [f"# {r.v.alpha:g}\t{r.v.ec:g}\t{r.v.s:g}\t(max_lag {r.v.max_lag})" for r in resueltas]
    return "\n".join(lineas)


def fig_tabla(df: pd.DataFrame, titulo: str, subtitulo: str, anchos=None):
    with plt.rc_context(RC):
        alto = max(1.7 + 0.27 * (len(df) + 1), 4)
        fig, ax = plt.subplots(figsize=(15, alto))
        ax.axis("off")
        ax.set_position([0.012, 0.01, 0.976, 1 - 1.1 / alto - 0.01])
        parte = min(1, 0.27 * (len(df) + 1) / (alto - 1.2))
        t = ax.table(cellText=df.astype(str).values, colLabels=list(df.columns), cellLoc="right", colLoc="right",
                     bbox=[0, 1 - parte, 1, parte], colWidths=anchos)
        t.auto_set_font_size(False)
        t.set_fontsize(8.2)
        for (i, j), celda in t.get_celld().items():
            celda.set_edgecolor(estilo.REJILLA)
            celda.set_linewidth(0.8)
            celda.set_facecolor(estilo.ELEVADA if i == 0 else estilo.SUPERFICIE)
            celda.get_text().set_color(estilo.ORO if i == 0 else estilo.TINTA)
            if j == 0:
                celda.set_text_props(ha="left")
                celda._loc = "left"
        _cabecera(fig, titulo, subtitulo)
    return fig


def paginas_tabla(resueltas, ctx, por_pagina: int = 28) -> list:
    df = tabla_metricas(resueltas, ctx)
    cols = ["version", "alpha", "ec", "s", "max_lag", "vida_media_dias", "inversion_tipica_dia", "saturacion_tipica",
            "u50_dia", "u80_dia", "ventas_dia", "roas_tipico", "mroas_tipico", "vuelo_saturacion_media", "vuelo_ventas"]
    cortos = ["Configuración", "α", "EC50", "s", "max_lag", "Vida m. (d)", "Típica/día", "Sat. típica", "Al 50 %",
              "Al 80 %", "Ventas/día", "ROAS", "mROAS", "Sat. vuelo", "Ventas vuelo"]
    texto = tabla_formateada(df, cols)
    texto.columns = cortos
    anchos = [0.22] + [0.78 / (len(cols) - 1)] * (len(cols) - 1)
    total = int(np.ceil(len(texto) / por_pagina))
    return [fig_tabla(texto.iloc[i * por_pagina:(i + 1) * por_pagina],
                      "Métricas por configuración" + (f" ({i + 1}/{total})" if total > 1 else ""), descripcion(ctx), anchos)
            for i in range(total)]


# ---------------------------------------------------------------------------
# Empaquetado
# ---------------------------------------------------------------------------
def png(fig, dpi: int = 160) -> bytes:
    buf = io.BytesIO()
    with plt.rc_context(RC):
        fig.savefig(buf, format="png", dpi=dpi)
    return buf.getvalue()


def figuras_estandar(resueltas, ctx, vista: Vista, modo_color: str = "auto") -> dict:
    """Juego completo de figuras: solo las configuraciones recibidas."""
    figs = {"01_superpuesto": fig_superpuesto(resueltas, ctx, vista, modo_color)}
    rejillas = figs_rejilla(resueltas, ctx, vista, modo_color)
    for i, f in enumerate(rejillas):
        figs[f"02_rejilla{_sufijo(i, len(rejillas))}"] = f
    grupos = paginas(list(resueltas), SERIES_POR_PAGINA)
    for i, g in enumerate(grupos):
        figs[f"03_adstock_en_el_tiempo{_sufijo(i, len(grupos))}"] = fig_dinamica(g, ctx, modo_color)
    return figs


def pdf(figuras) -> bytes:
    buf = io.BytesIO()
    with plt.rc_context(RC), PdfPages(buf) as doc:
        for f in figuras:
            doc.savefig(f)
    return buf.getvalue()


def cerrar(figuras):
    for f in figuras:
        plt.close(f)


def informe_html(figs_plotly: list, tabla: pd.DataFrame, titulo: str, subtitulo: str, codigo: str = "") -> str:
    """HTML autocontenido (plotly.js incrustado: funciona sin conexión)."""
    bloques = []
    for i, f in enumerate(figs_plotly):
        bloques.append('<section class="tarjeta">' + f.to_html(full_html=False, include_plotlyjs=(i == 0),
                                                               default_width="100%",
                                                               config={"displaylogo": False, "responsive": True}) + "</section>")
    css = estilo.CSS.replace("<style>", "").replace("</style>", "")
    extra = f"""
body {{ margin:0; background:{estilo.PLANO}; color:{estilo.TINTA}; font-family:{estilo.FUENTE}; }}
main {{ max-width:1480px; margin:0 auto; padding:36px 28px 72px; }}
.tarjeta {{ background:{estilo.SUPERFICIE}; border:1px solid {estilo.BORDE}; border-radius:16px; overflow:hidden; margin:0 0 20px; box-shadow:0 14px 34px rgba(15,23,42,.07); }}
.tabla {{ overflow:auto; max-height:620px; }}
table {{ border-collapse:collapse; width:100%; font-size:12px; font-variant-numeric:tabular-nums; }}
th,td {{ padding:8px 12px; border-bottom:1px solid {estilo.REJILLA}; text-align:right; white-space:nowrap; }}
th {{ position:sticky; top:0; background:{estilo.ELEVADA}; color:{estilo.ORO}; font-weight:600; }}
th:first-child,td:first-child {{ text-align:left; }}
pre {{ margin:0; padding:18px; overflow:auto; font-size:12px; color:{estilo.TINTA_2}; }}
"""
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titulo)}</title><style>{css}{extra}</style></head><body><main>
<div class="hero"><div class="sobre">MMM · Laboratorio de saturación</div><h1>{html.escape(titulo)}</h1><p>{html.escape(subtitulo)}</p></div>
{''.join(bloques)}
<section class="tarjeta tabla">{tabla.to_html(index=False, border=0)}</section>
{f'<section class="tarjeta"><pre>{html.escape(codigo)}</pre></section>' if codigo else ''}
</main></body></html>"""


def informe_interactivo(resueltas, ctx, vista: Vista, modo_color: str, titulo: str) -> str:
    estilos, param = estilo.asignar_colores([r.v for r in resueltas], modo_color)
    curvas = graficos.calcular(resueltas, ctx, vista)
    figs = [graficos.superpuesto(resueltas, curvas, estilos, vista, param),
            graficos.superpuesto(resueltas, curvas, estilos, vista, param, "retorno")]
    for grupo in paginas(list(zip(resueltas, curvas, estilos)), 30):
        figs.append(graficos.rejilla(*map(list, zip(*grupo)), vista))
    for grupo in paginas(list(resueltas), SERIES_POR_PAGINA):
        propios = estilo.asignar_colores([r.v for r in grupo])[0]
        figs += [graficos.pesos_adstock(grupo, propios, ctx), graficos.dinamica(grupo, propios, ctx)]
    cols = ["version", "alpha", "ec", "s", "max_lag", "vida_media_dias", "inversion_tipica_dia", "saturacion_tipica",
            "zona", "u50_dia", "u80_dia", "ventas_dia", "roas_tipico", "mroas_tipico", "vuelo_saturacion_media",
            "vuelo_ventas"]
    tabla = tabla_formateada(tabla_metricas(resueltas, ctx), cols)
    return informe_html(figs, tabla, titulo, descripcion(ctx), snippet(resueltas, ctx))


def zip_completo(resueltas, ctx, vista: Vista, modo_color: str = "auto", config_csv: bytes | None = None) -> bytes:
    figs = figuras_estandar(resueltas, ctx, vista, modo_color)
    tablas = paginas_tabla(resueltas, ctx)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for nombre, f in figs.items():
            z.writestr(f"{nombre}.png", png(f))
        z.writestr("informe_saturacion.pdf", pdf([*figs.values(), *tablas]))
        z.writestr("metricas.csv", tabla_metricas(resueltas, ctx).to_csv(index=False).encode("utf-8-sig"))
        z.writestr("curvas.csv", tabla_curvas(resueltas, ctx, vista).to_csv(index=False).encode("utf-8-sig"))
        z.writestr("informe_interactivo.html", informe_interactivo(resueltas, ctx, vista, modo_color,
                                                                   "Comparación de curvas de saturación"))
        z.writestr("parametros.py", snippet(resueltas, ctx))
        if config_csv:
            z.writestr("configuraciones.csv", config_csv)
    cerrar([*figs.values(), *tablas])
    return buf.getvalue()
