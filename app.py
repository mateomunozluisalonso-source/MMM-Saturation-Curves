"""Laboratorio de curvas de saturación: compara las configuraciones que defina el usuario
(α de adstock, EC50, pendiente Hill s y max_lag).

    streamlit run app.py
"""
from __future__ import annotations

import hashlib
import io

import numpy as np
import pandas as pd
import streamlit as st

from saturacion import escenarios as esc
from saturacion import estilo, exportar, graficos, motor
from saturacion.graficos import Vista

st.set_page_config(page_title="Laboratorio de saturación · MMM", page_icon="📈", layout="wide",
                   initial_sidebar_state=370)
st.markdown(estilo.CSS, unsafe_allow_html=True)

PLOTLY = {"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 2, "filename": "saturacion"},
          "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
PANELES_APP = 24


def grafico(fig, clave: str):
    st.plotly_chart(fig, width="stretch", theme=None, config=PLOTLY, key=clave)


def nota(texto: str):
    st.markdown(f'<div class="nota">{texto}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Estado: una tabla de configuraciones por cada interpretación del EC50
# ---------------------------------------------------------------------------
ss = st.session_state
if "tablas" not in ss:
    ss.tablas, ss.actual, ss.rev, ss.ultima_base = {}, {}, 0, None
    ss.modo, ss.base = "geometrico", "mediana_adstock"
    ss.lectura, ss.relativo = "vuelo", True


def tabla_actual(base: str) -> pd.DataFrame:
    return ss.actual.get(base, esc.tabla_vacia())


def poner_tabla(base: str, df: pd.DataFrame):
    df = df.reset_index(drop=True)
    ss.tablas[base] = df
    ss.actual[base] = df
    ss.rev += 1


def anadir():
    base, modo = ss.base, ss.modo
    lag = None if motor.MODOS[modo]["lag"] is None else int(ss[f"f_lag_{modo}"])
    nueva = esc.fila(ss.f_alpha, ss[f"f_ec_{base}"], ss.f_s, lag, ss.f_nombre, ss.f_beta, ss.f_valor, ss.f_color)
    try:
        poner_tabla(base, esc.unir(tabla_actual(base), nueva))
        ss.ultima_base = base
        ss.f_nombre = ""
        ss.aviso_barra = ""
    except ValueError as exc:
        ss.aviso_barra = str(exc)


def duplicar():
    df = tabla_actual(ss.base)
    i = ss.get("a_duplicar")
    if i is None or i >= len(df):
        return
    copia = df.iloc[[i]].copy()
    if str(copia["nombre"].iloc[0]).strip() not in ("", "nan", "None"):
        copia["nombre"] = copia["nombre"].astype(str) + " (copia)"
    copia["color"] = "Auto"
    try:
        poner_tabla(ss.base, esc.unir(df, copia))
    except ValueError as exc:
        ss.aviso_barra = str(exc)


def visibilidad(valor: bool):
    df = tabla_actual(ss.base).copy()
    df["visible"] = valor
    poner_tabla(ss.base, df)


def vaciar():
    poner_tabla(ss.base, esc.tabla_vacia())


def cargar_config():
    archivo = ss.get("cfg_up")
    if archivo is None:
        return
    try:
        df, modo, base = esc.importar_config(io.BytesIO(archivo.getvalue()))
    except Exception as exc:  # archivo del usuario
        ss.aviso_barra = f"No se pudo cargar el CSV: {exc}"
        return
    ss.modo, ss.base = modo, base
    poner_tabla(base, df)
    ss.ultima_base = base
    ss.aviso_barra = ""


def anadir_series(df: pd.DataFrame, max_lag: int):
    base = "mediana_adstock"
    try:
        poner_tabla(base, esc.unir(tabla_actual(base), esc.versiones_series(df, max_lag)))
    except ValueError as exc:
        ss.aviso_barra = str(exc)
        return
    ss.modo, ss.base, ss.ultima_base = "geometrico", base, base
    ss.lectura, ss.relativo = "sostenida", True
    ss.series_sel = []


# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### Modelo")
    st.selectbox("Modo de adstock", list(motor.MODOS), format_func=lambda k: motor.MODOS[k]["nombre"], key="modo")
    modo = ss.modo
    st.latex(motor.MODOS[modo]["formula"])
    st.selectbox("Cómo se interpreta el EC50", list(motor.BASES_EC50),
                 format_func=lambda k: motor.BASES_EC50[k]["nombre"], key="base",
                 help="Cada interpretación guarda su propia lista de configuraciones.")
    base = ss.base
    otras = sum(len(t) for b, t in ss.actual.items() if b != base)
    if otras:
        st.caption(f"Hay {otras} configuración(es) guardadas con otra interpretación del EC50.")

    st.markdown("### Añadir configuración")
    with st.form("nueva", border=True):
        st.text_input("Nombre (opcional)", key="f_nombre", placeholder="Automático según los parámetros")
        c1, c2 = st.columns(2)
        c1.number_input("α adstock", min_value=0.0, max_value=motor.ALPHA_MAX, value=0.5, step=0.05, format="%.2f",
                        key="f_alpha")
        c2.number_input(f"{motor.BASES_EC50[base]['simbolo']} (EC50)", min_value=0.000001,
                        value=1000.0 if base == "absoluto" else 1.0, step=100.0 if base == "absoluto" else 0.1,
                        format="%.4g", key=f"f_ec_{base}")
        c1, c2 = st.columns(2)
        c1.number_input("s (pendiente Hill)", min_value=0.05, max_value=20.0, value=1.0, step=0.25, format="%.2f", key="f_s")
        sin_lag = motor.MODOS[modo]["lag"] is None
        c2.number_input("max_lag (días)", min_value=0, max_value=motor.LAG_MAX, value=motor.MODOS[modo]["lag"] or 0, step=1,
                        key=f"f_lag_{modo}", disabled=sin_lag,
                        help="En el modo acumulativo el adstock no se trunca." if sin_lag else "Rezagos del adstock.")
        with st.expander("Opcionales"):
            st.number_input("β (ventas/día máx.)", min_value=0.0, value=100.0, step=10.0, key="f_beta")
            st.number_input("Ingreso por venta (USD)", min_value=0.0, value=0.0, step=5.0, key="f_valor",
                            help="Necesario para ingreso, ROAS y mROAS.")
            st.selectbox("Color", estilo.OPCIONES_COLOR, key="f_color")
        st.form_submit_button("Añadir configuración", on_click=anadir, type="primary", width="stretch")
    if ss.get("aviso_barra"):
        st.error(ss.aviso_barra)

    with st.expander("Patrón de inversión"):
        tipo = st.selectbox("Patrón", list(esc.PATRONES), format_func=esc.PATRONES.get, key="patron")
        kw = {}
        warm_csv = esc.CALENTAMIENTO_CSV
        if tipo != "csv":
            kw["nivel"] = st.number_input("Inversión diaria típica (USD)", min_value=1.0, value=1000.0, step=100.0)
            kw["dias"] = st.slider("Días evaluados", 14, 365, 90)
        if tipo == "flights":
            kw["on"] = st.slider("Días encendido", 1, 60, 14)
            kw["off"] = st.slider("Días apagado", 1, 60, 7)
        elif tipo == "pulso":
            kw["pulso"] = st.slider("Duración del pulso (días)", 1, 30, 3)
        elif tipo == "aleatorio":
            kw["cv"] = st.slider("Variabilidad (coef. de variación)", 0.05, 1.5, 0.45, 0.05)
            kw["semilla"] = st.number_input("Semilla", min_value=0, value=42, step=1)
        elif tipo == "csv":
            archivo = st.file_uploader("CSV con una fila por día", type=["csv", "txt"])
            warm_csv = st.number_input("Días iniciales de calentamiento", min_value=0, max_value=motor.LAG_MAX,
                                       value=esc.CALENTAMIENTO_CSV, step=1,
                                       help="Solo inicializan el adstock; no se evalúan.")
            if archivo is not None:
                try:
                    datos = esc.leer_csv(io.BytesIO(archivo.getvalue()))
                    numericas = list(datos.select_dtypes("number").columns)
                    if not numericas:
                        st.error("No hay columnas numéricas (use punto decimal).")
                    else:
                        columna = st.selectbox("Columna de inversión", numericas)
                        kw["datos"] = datos[columna].to_numpy()
                except Exception as exc:  # archivo del usuario: se informa y se sigue con el patrón por defecto
                    st.error(f"No se pudo leer el CSV: {exc}")
            if "datos" not in kw:
                st.info("Sin archivo: se usan flights por defecto.")
                tipo = "flights"

    with st.expander("Guardar y cargar configuraciones"):
        zona_descarga = st.empty()      # se completa después de la tabla, con las ediciones al día
        st.download_button("Descargar plantilla (CSV)", esc.plantilla_config(modo, base),
                           "plantilla_configuraciones.csv", "text/csv", width="stretch",
                           help="Tres filas de ejemplo con el modo y la interpretación de EC50 seleccionados.")
        with st.popover("Formato del CSV", width="stretch"):
            st.markdown(
                "- Cargar un CSV **reemplaza** la lista.\n"
                f"- Un solo `modo` y `base` por archivo; máximo {esc.MAX_VERSIONES} filas.\n"
                "- Separador coma (`,`) y punto decimal; no se admite punto y coma.\n"
                "- Desde Excel, guarde como **CSV UTF-8** y compruebe que el separador sea la coma.\n\n"
                "| Columna | Contenido | Si falta o está vacía |\n"
                "|---|---|---|\n"
                f"| `alpha` **(obligatoria)** | 0 a {motor.ALPHA_MAX} | La fila no se dibuja |\n"
                "| `ec` **(obligatoria)** | EC50 mayor que 0, según `base` | La fila no se dibuja |\n"
                "| `s` **(obligatoria)** | Pendiente Hill mayor que 0 | La fila no se dibuja |\n"
                f"| `max_lag` | Entero de 0 a {motor.LAG_MAX} | El del modo (no aplica en acumulativo) |\n"
                "| `nombre` | Texto | Automático |\n"
                "| `beta` | Ventas/día máximas | 100 |\n"
                "| `valor` | Ingreso por venta | 0 (sin ingreso ni ROAS) |\n"
                "| `tipico` | Inversión diaria típica, USD | Se deduce del patrón |\n"
                f"| `color` | {', '.join(esc.COLORES_VALIDOS)} | Auto |\n"
                "| `visible` | True o False | True |\n"
                f"| `modo` | {', '.join(motor.MODOS)} | geometrico |\n"
                f"| `base` | {', '.join(motor.BASES_EC50)} | mediana_adstock |")
        st.file_uploader("CSV de configuraciones", type=["csv"], key="cfg_up")
        st.button("Cargar CSV (reemplaza la lista)", on_click=cargar_config, width="stretch",
                  disabled=ss.get("cfg_up") is None)

    with st.expander("Curvas estimadas (series.csv)"):
        st.download_button("Descargar plantilla de series (CSV)", esc.plantilla_series(), "series.csv", "text/csv",
                           width="stretch", help="Tres curvas de ejemplo con valores ilustrativos.")
        with st.popover("Formato de series.csv", width="stretch"):
            st.markdown(
                "Una fila por curva. Separador coma (`,`) y punto decimal.\n\n"
                "| Columna | Contenido |\n"
                "|---|---|\n"
                "| `configuracion` | Nombre del grupo de resultados |\n"
                "| `modelo` | Nombre del modelo |\n"
                "| `serie` | Nombre de la curva (canal o medio) |\n"
                "| `alpha` | Adstock |\n"
                "| `k` | EC50 como múltiplo de la mediana del adstock |\n"
                "| `s` | Pendiente Hill |\n"
                "| `beta` | Ventas/día máximas; solo se muestran filas con valor mayor que 0 |\n"
                "| `inversion_tipica_dia` | Inversión diaria típica, USD; las filas vacías se omiten |\n"
                "| `revenue_por_venta` | Ingreso por venta (opcional) |")
        subida = st.file_uploader("Suba su archivo series.csv", type=["csv"], key="series_up")
        if subida is None:
            st.caption("El archivo se usa solo en esta sesión.")
        else:
            try:
                publicadas = esc.leer_series(io.BytesIO(subida.getvalue()))
                conf = st.selectbox("Configuración", sorted(publicadas["configuracion"].astype(str).unique()))
                del_conf = publicadas[publicadas["configuracion"].astype(str) == conf]
                modelo = st.selectbox("Modelo", sorted(del_conf["modelo"].astype(str).unique()))
                sel = del_conf[del_conf["modelo"].astype(str) == modelo].reset_index(drop=True)
                elegidas_series = st.multiselect("Curvas a añadir", list(range(len(sel))),
                                             format_func=lambda i: str(sel["serie"].iloc[i]) if i < len(sel) else "",
                                             key="series_sel")
                lag_series = st.number_input("max_lag con que se estimaron", min_value=0, max_value=motor.LAG_MAX, value=14)
                st.button("Añadir seleccionadas", on_click=anadir_series,
                          args=(sel.iloc[[i for i in elegidas_series if i < len(sel)]], int(lag_series)),
                          width="stretch", disabled=not elegidas_series)
            except Exception as exc:  # archivo del usuario
                st.error(f"No se pudo leer el archivo: {exc}")

# ---------------------------------------------------------------------------
# Cabecera y tabla de configuraciones
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="hero"><div class="sobre">Marketing Mix Modeling</div><h1>Laboratorio de curvas de saturación</h1>'
    "<p>Compare las configuraciones que usted defina: adstock (α, max_lag), EC50 y pendiente Hill (s), con adstock "
    "geométrico sin normalizar, normalizado (Meridian) o acumulativo.</p></div>", unsafe_allow_html=True)

if ss.ultima_base != base:
    poner_tabla(base, tabla_actual(base))
    ss.ultima_base = base

contenedor_kpi = st.container()
editada = tabla_actual(base)

if len(ss.tablas.get(base, [])):
    with st.expander("Mis configuraciones · edite, oculte o elimine filas", expanded=True):
        editada = st.data_editor(
            ss.tablas[base], key=f"editor_{base}_{ss.rev}", num_rows="dynamic", width="stretch", hide_index=True,
            column_config={
                "visible": st.column_config.CheckboxColumn("Ver", default=True, width="small"),
                "nombre": st.column_config.TextColumn("Nombre (vacío = automático)", width="medium", default=""),
                "alpha": st.column_config.NumberColumn("α adstock", min_value=0.0, max_value=motor.ALPHA_MAX, step=0.01,
                                                       format="%.2f"),
                "ec": st.column_config.NumberColumn(motor.BASES_EC50[base]["simbolo"] + " (EC50)", min_value=0.0,
                                                    format="%.4g"),
                "s": st.column_config.NumberColumn("s (Hill)", min_value=0.05, max_value=20.0, step=0.05, format="%.2f"),
                "max_lag": st.column_config.NumberColumn(
                    "max_lag", min_value=0, max_value=motor.LAG_MAX, step=1, format="%d",
                    disabled=motor.MODOS[modo]["lag"] is None, help="Vacío = el del modo."),
                "beta": st.column_config.NumberColumn("β ventas/día", min_value=0.0, default=100.0, format="%.4g"),
                "valor": st.column_config.NumberColumn("Ingreso/venta", min_value=0.0, default=0.0, format="%.4g"),
                "tipico": st.column_config.NumberColumn("Típica USD/día (opcional)", min_value=0.0, format="%.4g",
                                                        help="Vacío: se deduce del patrón de inversión."),
                "color": st.column_config.SelectboxColumn("Color", options=estilo.OPCIONES_COLOR, default="Auto"),
            },
        )
        ss.actual[base] = editada
        if len(editada):
            def etiqueta_fila(i: int) -> str:
                if i >= len(editada):
                    return ""
                v, _ = esc.versiones_desde_tabla(editada.iloc[[i]].assign(visible=True), modo, base)
                return f"{i + 1}. {v[0].nombre}" if v else f"{i + 1}. (incompleta)"

            c1, c2, c3, c4, c5 = st.columns([2.2, 1, 1, 1, 1])
            c1.selectbox("Configuración a duplicar", list(range(len(editada))), format_func=etiqueta_fila,
                         key="a_duplicar", label_visibility="collapsed")
            c2.button("Duplicar", on_click=duplicar, width="stretch")
            c3.button("Mostrar todas", on_click=visibilidad, args=(True,), width="stretch")
            c4.button("Ocultar todas", on_click=visibilidad, args=(False,), width="stretch")
            c5.button("Vaciar", on_click=vaciar, width="stretch")

with zona_descarga.container():
    st.download_button("Descargar configuraciones (CSV)", esc.exportar_config(editada, modo, base),
                       "configuraciones.csv", "text/csv", width="stretch", disabled=len(editada) == 0)

versiones, errores = esc.versiones_desde_tabla(editada, modo, base)
for e in errores:
    st.warning(e)
if len(versiones) > esc.MAX_VERSIONES:
    st.warning(f"Se muestran las primeras {esc.MAX_VERSIONES} configuraciones visibles.")
    versiones = versiones[: esc.MAX_VERSIONES]
if not versiones:
    if len(editada):
        st.info("No hay configuraciones visibles o completas. Marque «Ver» o revise la tabla.")
    else:
        st.markdown(
            '<div class="vacio"><h3>Aún no hay configuraciones</h3>'
            "<p>Defina α, EC50, s y max_lag en <b>«Añadir configuración»</b> (barra lateral). Cada envío añade "
            "exactamente una curva; aquí solo se dibuja lo que usted especifique.</p>"
            "<p>También puede cargar un CSV guardado antes o cargar curvas estimadas desde un series.csv.</p></div>",
            unsafe_allow_html=True)
    st.stop()

try:
    ctx = esc.contexto(modo, base, tipo, versiones, calentamiento_csv=warm_csv, **kw)
except ValueError as exc:
    st.error(str(exc))
    st.stop()
resueltas = [motor.resolver(v, ctx) for v in versiones]
versiones = [r.v for r in resueltas]          # con el max_lag efectivo
metricas = exportar.tabla_metricas(resueltas, ctx)
nombres = [v.nombre for v in versiones]
if tipo == "csv" and any((v.max_lag or 0) > warm_csv for v in versiones):
    st.warning(f"Alguna configuración tiene max_lag mayor que los {warm_csv} días de calentamiento: sus primeros días "
               "se calculan con historia incompleta.")

# ---------------------------------------------------------------------------
# Controles de lectura
# ---------------------------------------------------------------------------
c1, c2, c3, c4, c5, c6 = st.columns([1.5, 1.35, 1.2, 1.05, 1.15, 1.15])
ss.lectura, ss.relativo = ss.get("lectura", "vuelo"), ss.get("relativo", True)
lectura = c1.selectbox("Lectura de la curva", list(motor.LECTURAS), format_func=motor.LECTURAS.get, key="lectura")
metrica = c2.selectbox("Eje vertical", list(motor.METRICAS_Y), format_func=motor.METRICAS_Y.get, key="metrica")
retornos = ["marginal"] if lectura == "adstock" else list(motor.METRICAS_RETORNO)
if ss.get("retorno") not in retornos:
    ss.retorno = "marginal"
retorno = c3.selectbox("Gráfico de retorno", retornos, format_func=motor.METRICAS_RETORNO.get, key="retorno")
relativo = c4.selectbox("Eje horizontal", [True, False], key="relativo",
                        format_func=lambda r: "× típico" if r else ("Unidades" if lectura == "adstock" else "USD"))
x_max = c5.slider("Alcance del eje (× típico)", 1.0, 8.0, 3.0, 0.5, key="x_max")
colores_por = ["auto", "alpha", "ec", "s"] + ([] if motor.MODOS[modo]["lag"] is None else ["max_lag"])
if ss.get("color_por") not in colores_por:
    ss.color_por = "auto"
modo_color = c6.selectbox("Color por", colores_por, key="color_por",
                          format_func=lambda k: "Automático" if k == "auto" else estilo.NOMBRE_PARAM[k])
vista = Vista(lectura=lectura, metrica=metrica, retorno=retorno, relativo=relativo, x_max=x_max)

curvas = graficos.calcular(resueltas, ctx, vista)
estilos, param_color = estilo.asignar_colores(versiones, modo_color)


def rango(col: str, dec: int = 1, sufijo: str = "", factor: float = 1.0) -> str:
    v = metricas[col].to_numpy(dtype=float) * factor
    if np.isnan(v).all():
        return "∞"
    a, b = estilo.num(np.nanmin(v), dec), estilo.num(np.nanmax(v), dec)
    return f"{a}{sufijo}" if a == b else f"{a} – {b}{sufijo}"


def rango_dinero(col: str) -> str:
    v = metricas[col].to_numpy(dtype=float)
    a, b = estilo.compacto(np.nanmin(v)), estilo.compacto(np.nanmax(v))
    return a if a == b else f"{a} – {b}"


distintos = {p: len({getattr(v, p) for v in versiones}) for p in ("alpha", "ec", "s", "max_lag")}
with contenedor_kpi:
    detalle = f"{distintos['alpha']} α · {distintos['ec']} EC50 · {distintos['s']} s"
    if motor.MODOS[modo]["lag"] is not None:
        detalle += f" · {distintos['max_lag']} max_lag"
    st.markdown(
        '<div class="kpis">'
        + estilo.kpi("Configuraciones visibles", str(len(versiones)), detalle)
        + estilo.kpi("Saturación en el día típico", rango("saturacion_tipica", 0, " %", 100), motor.MODOS[modo]["corto"])
        + estilo.kpi("Saturación media del vuelo", rango("vuelo_saturacion_media", 0, " %", 100), ctx.patron)
        + estilo.kpi("Inversión/día al 50 %", rango_dinero("u50_dia"), "USD sostenidos")
        + estilo.kpi("Vida media del adstock", rango("vida_media_dias", 1, " d"), "G(α) " + rango("G_alpha", 2))
        + "</div>", unsafe_allow_html=True)

for a in sorted({r.aviso for r in resueltas if r.aviso}):
    st.warning(a)
ocultas = graficos.curvas_coincidentes(curvas)
if ocultas:
    explicacion = f"<b>{ocultas} curva(s) coinciden exactamente con otra.</b> "
    adstock_varia = distintos["alpha"] > 1 or distintos["max_lag"] > 1
    if adstock_varia and base == "mediana_adstock" and lectura != "vuelo" and relativo:
        explicacion += ("Con EC50 = k × mediana del adstock, en múltiplos del nivel típico la saturación es Hill(m; k, s): "
                        "<b>α y max_lag no mueven la curva</b>. Use «Escalado del vuelo», el eje en USD con un patrón no "
                        "constante, la pestaña «Adstock en el tiempo» o un EC50 absoluto.")
    elif adstock_varia and ctx.normalizado and lectura == "sostenida":
        explicacion += ("Con pesos normalizados y gasto sostenido, el adstock es igual a la inversión: <b>α y max_lag solo "
                        "actúan cuando el gasto varía</b>. Use «Escalado del vuelo» o «Adstock en el tiempo».")
    else:
        explicacion += "Revise si hay configuraciones con los mismos parámetros."
    nota(explicacion)
if (retorno in ("roas", "mroas") or metrica == "ingreso") and any(v.valor <= 0 for v in versiones):
    nota("Hay configuraciones sin <b>ingreso por venta</b>: su ingreso y ROAS aparecen en cero. Complete la columna "
         "«Ingreso/venta».")

tabs = st.tabs(["Superpuesto", "Rejilla", "Adstock en el tiempo", "Comparador", "Exportar"])

# --- Superpuesto -------------------------------------------------------------
with tabs[0]:
    if len(versiones) > 8 and param_color:
        nota(f"<b>{len(versiones)} configuraciones superpuestas:</b> el color agrupa por "
             f"{estilo.NOMBRE_PARAM[param_color]} (más oscuro = valor mayor). «Rejilla» las separa en paneles.")
    grafico(graficos.superpuesto(resueltas, curvas, estilos, vista, param_color), "sup_resp")
    grafico(graficos.superpuesto(resueltas, curvas, estilos, vista, param_color, "retorno"), "sup_ret")
    st.caption("◆ nivel típico de cada configuración (ω = 1 en el vuelo). Doble clic en la leyenda aísla una serie.")

# --- Rejilla -----------------------------------------------------------------
with tabs[1]:
    c1, c2 = st.columns([3, 1])
    ver_ret = c1.toggle("Mostrar retorno en lugar de respuesta", key="rejilla_ret")
    trozos = exportar.paginas(list(zip(resueltas, curvas, estilos)), PANELES_APP)
    pagina = 0
    if len(trozos) > 1:
        pagina = c2.selectbox("Página", range(len(trozos)), format_func=lambda i: f"{i + 1} de {len(trozos)}")
    en_pagina = [list(t) for t in zip(*trozos[min(pagina, len(trozos) - 1)])]
    grafico(graficos.rejilla(*en_pagina, vista, es_ret=ver_ret), "rejilla")

# --- Adstock en el tiempo ----------------------------------------------------
with tabs[2]:
    sel = st.multiselect("Configuraciones a seguir en el tiempo (máximo 8)", list(range(len(versiones))),
                         default=list(range(min(4, len(versiones)))), max_selections=8,
                         format_func=lambda i: nombres[i] if i < len(nombres) else "",
                         key="tiempo_" + hashlib.md5("|".join(nombres).encode()).hexdigest()[:10])
    elegidas = [resueltas[i] for i in sel]
    if not elegidas:
        st.info("Elija al menos una configuración.")
    else:
        est, _ = estilo.asignar_colores([r.v for r in elegidas])
        grafico(graficos.pesos_adstock(elegidas, est, ctx), "pesos")
        grafico(graficos.dinamica(elegidas, est, ctx), "dinamica")
        v_vuelo = Vista(lectura="vuelo", metrica="ventas",
                        retorno="mroas" if all(r.v.valor > 0 for r in elegidas) else "marginal", relativo=True, x_max=x_max)
        c_vuelo = graficos.calcular(elegidas, ctx, v_vuelo)
        grafico(graficos.superpuesto(elegidas, c_vuelo, est, v_vuelo, None), "vuelo_resp")
        grafico(graficos.superpuesto(elegidas, c_vuelo, est, v_vuelo, None, "retorno"), "vuelo_ret")

# --- Comparador --------------------------------------------------------------
with tabs[3]:
    vista_tabla = metricas.copy()
    for c in ("saturacion_tipica", "vuelo_saturacion_media"):
        vista_tabla[c] = 100 * vista_tabla[c]
    vista_tabla = vista_tabla.replace(np.inf, np.nan)
    formatos = {"alpha": "%.2f", "ec": "%.4g", "s": "%.2f", "max_lag": "%.0f", "beta": "%.4g", "vida_media_dias": "%.1f",
                "G_alpha": "%.2f", "ventas_dia": "%.1f", "ventas_por_1000_marginal": "%.2f", "roas_tipico": "%.2f",
                "mroas_tipico": "%.2f", "vuelo_roas": "%.2f", "cpa_vuelo": "%.1f"}
    config = {}
    for c in vista_tabla.columns:
        titulo = exportar.ENCABEZADOS[c]
        if c in ("version", "zona"):
            config[c] = st.column_config.TextColumn(titulo, pinned=c == "version")
        elif c in ("saturacion_tipica", "vuelo_saturacion_media"):
            config[c] = st.column_config.ProgressColumn(titulo, min_value=0, max_value=100, format="%.1f %%")
        else:
            config[c] = st.column_config.NumberColumn(titulo, format=formatos.get(c, "%.0f"))
    st.dataframe(vista_tabla, column_config=config, width="stretch", hide_index=True,
                 height=min(38 + 35 * len(vista_tabla), 620))
    st.caption("Clic en un encabezado para ordenar. Inversión en USD/día sostenidos. Zonas: ≥ 80 % cerca del techo, "
               "≥ 60 % intermedia. Equilibrio vacío: mROAS nunca llega a 1 o sigue ≥ 1 a 20 × la inversión típica.")
    st.download_button("Descargar tabla (CSV)", metricas.to_csv(index=False).encode("utf-8-sig"),
                       "metricas.csv", "text/csv")

# --- Exportar ----------------------------------------------------------------
with tabs[4]:
    firma = hashlib.md5((repr(versiones) + repr(vista) + exportar.descripcion(ctx) + modo_color
                         + str(ctx.x.sum()) + str(len(ctx.x))).encode()).hexdigest()
    st.markdown("Paquete con PNG, informe PDF, CSV de métricas, curvas y configuraciones, informe HTML interactivo y "
                "los parámetros. Incluye solo las configuraciones visibles.")
    if st.button("Preparar paquete de resultados", type="primary"):
        with st.spinner("Dibujando figuras…"):
            ss.paquete = (firma, exportar.zip_completo(resueltas, ctx, vista, modo_color,
                                                       esc.exportar_config(editada, modo, base)))
    if "paquete" in ss:
        if ss.paquete[0] == firma:
            st.download_button("Descargar ZIP", ss.paquete[1], "curvas_saturacion.zip", "application/zip")
        else:
            st.info("Los parámetros cambiaron: vuelva a preparar el paquete.")
    st.markdown("##### Parámetros actuales")
    st.code(exportar.snippet(resueltas, ctx), language="python")
