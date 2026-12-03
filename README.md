# Laboratorio de curvas de saturación

App (Streamlit + Plotly) para comparar curvas de saturación según **α de adstock**, **EC50**, **pendiente Hill s** y **max_lag**. Solo se dibujan las configuraciones que usted define.

## Uso de la app

1. La app arranca vacía.
2. En **Añadir configuración** (barra lateral), defina α, EC50, s y max_lag. Nombre, β, ingreso por venta y color son opcionales. Cada envío añade una curva.
3. En **Mis configuraciones** puede editar, duplicar, ocultar o borrar filas.
4. **Guarde la lista en CSV** (Guardar y cargar configuraciones): la sesión se pierde al recargar la página.
5. Para cargar varias configuraciones a la vez, use **Descargar plantilla (CSV)** (tres filas de ejemplo según el modo y la interpretación del EC50 elegidos), edítela y súbala; reemplaza la lista. El desplegable **Formato del CSV** describe cada columna.

Pestañas:

- **Superpuesto:** respuesta y retorno (marginal, ROAS o mROAS).
- **Rejilla:** un panel por configuración.
- **Adstock en el tiempo:** pesos por rezago, inversión → adstock → saturación y escalado del vuelo.
- **Comparador:** tabla ordenable (vida media, G(α), saturación típica, inversión al 50/80/90 %, ROAS, mROAS, equilibrio, vuelo).
- **Exportar:** ZIP con PNG, PDF, CSV, HTML interactivo y parámetros.

## Despliegue en Streamlit Community Cloud

1. Cree un repositorio en GitHub (se recomienda **privado**) y suba el contenido de esta carpeta, incluida `.streamlit/config.toml`. Desde la web: *Add file → Upload files*. Compruebe que la carpeta `.streamlit` quedó en el repositorio.
2. En [share.streamlit.io](https://share.streamlit.io), elija *Create app* y seleccione el repositorio y la rama.
3. Archivo principal: `app.py`.
4. En *Advanced settings*, elija Python 3.11 o superior.
5. *Deploy*.

No hacen falta secretos. El repositorio no contiene datos: las curvas de MediaPulse y los CSV de inversión se suben desde la app y se usan solo en la sesión.

## Uso local

En Windows, doble clic en `ejecutar_app.bat`. La primera vez crea un entorno en `%LOCALAPPDATA%\venvs\mmm-saturation` e instala `requirements.txt`.

En cualquier sistema:

```bash
pip install -r requirements.txt
streamlit run app.py
python generar_resultados.py                               # ejemplos ilustrativos en resultados/
python generar_resultados.py --config configuraciones.csv  # sus configuraciones, exportadas desde la app
python -B validar.py                                       # pruebas del motor y de la app
```

Para que `validar.py` compare contra el código de MediaPulse, defina la variable de entorno `MEDIAPULSE_DIR` con la ruta de ese proyecto e instale sus dependencias.

## Modos de adstock

| Modo | Adstock | max_lag inicial |
|---|---|---|
| **MediaPulse** (predeterminado) | `A_t = Σ α^l · X_{t−l}` (sin normalizar) | 14 |
| Meridian | `A_t = Σ α^l · X_{t−l} / Σ α^l` | 8 |
| Acumulativo ∞ (tipo Robyn) | `A_t = X_t + α · A_{t−1}`; sostenido `u/(1−α)` | no aplica |

`max_lag` es propio de cada configuración (0 a 90 días).

Saturación: `H = A^s / (A^s + EC50^s)`.

El EC50 se puede interpretar de tres formas, y cada una guarda su propia lista:

| Interpretación | EC50 en unidades de adstock |
|---|---|
| k × mediana del adstock (MediaPulse) | `k · mediana(A)` |
| × mediana de la inversión no nula (escala Meridian) | `ec · mediana(X > 0)` |
| Valor absoluto | el propio valor |

## Cómo leer el efecto de α y max_lag

| Situación | ¿Mueven la curva? |
|---|---|
| k relativo, gasto sostenido, eje en × típico | **No**: es `Hill(m; k, s)` |
| k relativo, escalado del vuelo con gasto no constante | Sí |
| k relativo, eje en USD con gasto no constante | Sí (cambia la inversión típica `mediana(A)/G(α)`) |
| EC50 absoluto con adstock sin normalizar | Sí: a mayor α o max_lag, satura con menos inversión |
| Meridian (normalizado), gasto sostenido, EC50 absoluto o en escala de inversión | **No**: `A = u` |

La app avisa cuando varias curvas coinciden exactamente.

## Lecturas

- **Inversión diaria sostenida:** la curva de negocio de MediaPulse.
- **Respuesta vs adstock:** la Hill pura.
- **Escalado del vuelo:** `β · Σ H(ω · A_t)` sobre el patrón de inversión.

## Patrón de inversión

Los patrones sintéticos (flights, constante, pulso, rampa, aleatorio) usan como calentamiento el mayor `max_lag` de la lista. Con un CSV propio, los días de calentamiento se indican en la app.

## Curvas publicadas de MediaPulse

En la barra lateral se sube `outputs/dashboard/series.csv`, se eligen las curvas y se añaden con el `max_lag` con que se estimaron (14). Cada una conserva su inversión típica, β y valor por venta. El escalado del vuelo y las vistas en el tiempo usan el patrón elegido en la app, no el calendario real de cada serie.

## Resultados locales (`resultados/`, no se suben al repositorio)

| Carpeta | Contenido |
|---|---|
| `ejemplo_mediapulse` | 6 configuraciones en modo MediaPulse |
| `ejemplo_meridian` | 4 configuraciones en modo Meridian (Digital frente a TV) |

Son escenarios **paramétricos** (flights de 14 días encendidos y 7 apagados, 1.000 USD/día, 90 días), no estimaciones sobre datos reales. β = 100 ventas/día e ingreso por venta de 50 USD son valores ilustrativos.

## Estructura

```
app.py                    interfaz
saturacion/motor.py       adstock, Hill, lecturas y métricas
saturacion/escenarios.py  configuraciones, patrones y lector de MediaPulse
saturacion/graficos.py    figuras Plotly
saturacion/exportar.py    PNG/PDF/CSV/HTML/ZIP
saturacion/estilo.py      tema y paleta
.streamlit/config.toml    tema claro
requirements.txt          versiones probadas
```
