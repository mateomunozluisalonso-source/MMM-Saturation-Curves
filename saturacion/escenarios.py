"""Configuraciones definidas por el usuario, patrones de inversión y lectura de curvas desde series.csv."""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from . import motor
from .motor import Contexto, Version

COLUMNAS = ["visible", "nombre", "alpha", "ec", "s", "max_lag", "beta", "valor", "tipico", "color"]
NUMERICAS = ["alpha", "ec", "s", "max_lag", "beta", "valor", "tipico"]
MAX_VERSIONES = 240
CALENTAMIENTO_CSV = 14
COLORES_VALIDOS = ("Auto", "Azul", "Naranja", "Aguamarina", "Ámbar", "Magenta", "Verde", "Violeta", "Rojo")


# ---------------------------------------------------------------------------
# Lectura de CSV
# ---------------------------------------------------------------------------
def leer_csv(origen) -> pd.DataFrame:
    """Lee un CSV con separador coma y punto decimal; rechaza los separados por punto y coma."""
    if hasattr(origen, "read"):
        crudo = origen.read()
    else:
        with open(origen, "rb") as f:
            crudo = f.read()
    texto = crudo.decode("utf-8-sig")
    cabecera = texto.splitlines()[0] if texto.strip() else ""
    if cabecera.count(";") > cabecera.count(","):
        raise ValueError("El CSV usa punto y coma; guárdelo con separador coma y punto decimal.")
    return pd.read_csv(io.StringIO(texto), sep=",", decimal=".")


# ---------------------------------------------------------------------------
# Tabla de configuraciones
# ---------------------------------------------------------------------------
def _ordenar(df: pd.DataFrame) -> pd.DataFrame:
    """Columnas y tipos estables (también con la tabla vacía)."""
    out = pd.DataFrame(index=range(len(df)))
    df = df.reset_index(drop=True)
    out["visible"] = (df["visible"] if "visible" in df else pd.Series(True, index=out.index)).astype(bool)
    for c in ("nombre", "color"):
        col = df[c] if c in df else pd.Series("", index=out.index)
        out[c] = col.fillna("").astype(str)
    out["color"] = out["color"].where(out["color"].isin(COLORES_VALIDOS), "Auto")
    for c in NUMERICAS:
        out[c] = pd.to_numeric(df[c], errors="coerce").astype(float) if c in df else np.nan
    return out[COLUMNAS]


def tabla_vacia() -> pd.DataFrame:
    return _ordenar(pd.DataFrame(columns=COLUMNAS))


def fila(alpha: float, ec: float, s: float, max_lag: int | None = None, nombre: str = "", beta: float = 100.0,
         valor: float = 0.0, color: str = "Auto") -> pd.DataFrame:
    """Una configuración especificada por el usuario."""
    return _ordenar(pd.DataFrame([{
        "visible": True, "nombre": nombre.strip(), "alpha": alpha, "ec": ec, "s": s,
        "max_lag": np.nan if max_lag is None else max_lag, "beta": beta, "valor": valor, "tipico": np.nan, "color": color,
    }]))


def unir(*tablas: pd.DataFrame) -> pd.DataFrame:
    con_filas = [t for t in tablas if len(t)]
    out = _ordenar(pd.concat(con_filas, ignore_index=True)) if con_filas else tabla_vacia()
    if len(out) > MAX_VERSIONES:
        raise ValueError(f"Se superan las {MAX_VERSIONES} configuraciones.")
    return out


def nombre_version(alpha: float, ec: float, s: float, base: str, max_lag: int | None = None) -> str:
    simb = motor.BASES_EC50[base]["simbolo"]
    txt = f"α{alpha:.4g} · {simb}{ec:g} · s{s:.4g}"
    return txt if max_lag is None else f"{txt} · L{max_lag}"


def versiones_desde_tabla(df: pd.DataFrame, modo: str, base: str) -> tuple[list[Version], list[str]]:
    """Convierte las filas visibles y válidas en objetos Version; devuelve también los motivos de descarte."""
    versiones, errores, vistos = [], [], {}
    defecto_lag = motor.MODOS[modo]["lag"]
    for i, f in enumerate(df.to_dict("records"), start=1):
        visible = f.get("visible")
        if pd.isna(visible) or not bool(visible):
            continue

        def num(clave, defecto=np.nan):
            try:
                v = float(f.get(clave))
            except (TypeError, ValueError):
                return defecto
            return v if np.isfinite(v) else defecto

        alpha, ec, s = num("alpha"), num("ec"), num("s")
        if not np.isfinite([alpha, ec, s]).all():
            errores.append(f"Fila {i}: complete α, EC50 y s.")
            continue
        if not (0 <= alpha <= motor.ALPHA_MAX):
            errores.append(f"Fila {i}: α debe estar entre 0 y {motor.ALPHA_MAX}.")
            continue
        if ec <= 0 or s <= 0:
            errores.append(f"Fila {i}: EC50 y s deben ser mayores que 0.")
            continue
        lag = num("max_lag", defecto_lag)
        if defecto_lag is None:
            lag = None
        elif not (0 <= lag <= motor.LAG_MAX) or lag != int(lag):
            errores.append(f"Fila {i}: max_lag debe ser un entero entre 0 y {motor.LAG_MAX}.")
            continue
        else:
            lag = int(lag)

        nombre = f.get("nombre")
        nombre = nombre.strip() if isinstance(nombre, str) else ""
        nombre = nombre or nombre_version(alpha, ec, s, base, lag)
        vistos[nombre] = vistos.get(nombre, 0) + 1
        if vistos[nombre] > 1:
            nombre = f"{nombre} #{vistos[nombre]}"
        color = f.get("color")
        versiones.append(Version(nombre=nombre, alpha=alpha, ec=ec, s=s, beta=max(num("beta", 100.0), 0.0),
                                 valor=max(num("valor", 0.0), 0.0), tipico=num("tipico"),
                                 color=color if isinstance(color, str) and color else "Auto", max_lag=lag))
    return versiones, errores


def exportar_config(df: pd.DataFrame, modo: str, base: str) -> bytes:
    out = _ordenar(df)
    out["modo"], out["base"] = modo, base
    return out.to_csv(index=False).encode("utf-8-sig")


def plantilla_config(modo: str, base: str) -> bytes:
    """CSV de ejemplo para cargar varias configuraciones (separador coma y punto decimal)."""
    lag = motor.MODOS[modo]["lag"]
    if base != "absoluto":
        ec = 1.0
    else:                       # unidades de adstock para una inversión de unos 1.000 USD/día
        ec = 1000.0 if motor.MODOS[modo]["normalizado"] else 3000.0
    df = unir(fila(0.3, ec, 1.0, lag, "Carryover corto", color="Azul"),
              fila(0.7, ec, 2.0, lag, "Carryover medio, curva en S", color="Naranja"),
              fila(0.9, 1.5 * ec, 1.0, lag, "Carryover largo", color="Violeta"))
    df["modo"], df["base"] = modo, base
    return df.to_csv(index=False).encode("utf-8-sig")


def importar_config(origen) -> tuple[pd.DataFrame, str, str]:
    """Lee un CSV de configuraciones (el descargado desde la app o uno propio con alpha, ec y s)."""
    df = leer_csv(origen)
    df.columns = [str(c).strip().lower() for c in df.columns]
    faltan = {"alpha", "ec", "s"} - set(df.columns)
    if faltan:
        raise ValueError(f"Al CSV le faltan las columnas: {', '.join(sorted(faltan))}.")
    if len(df) == 0:
        raise ValueError("El CSV no tiene configuraciones.")
    if len(df) > MAX_VERSIONES:
        raise ValueError(f"El máximo es {MAX_VERSIONES} configuraciones.")
    if "visible" in df:
        df["visible"] = [str(v).strip().lower() not in ("false", "0", "falso", "no") for v in df["visible"]]
    modo = str(df["modo"].iloc[0]) if "modo" in df else "geometrico"
    modo = {"mediapulse": "geometrico"}.get(modo, modo)    # nombre usado en archivos guardados antes
    base = str(df["base"].iloc[0]) if "base" in df else "mediana_adstock"
    if modo not in motor.MODOS or base not in motor.BASES_EC50:
        raise ValueError("El CSV indica un modo o una interpretación de EC50 desconocidos.")
    return _ordenar(df), modo, base


# ---------------------------------------------------------------------------
# Patrones de inversión
# ---------------------------------------------------------------------------
PATRONES = {
    "flights": "Flights (encendido / apagado)",
    "constante": "Constante",
    "pulso": "Pulso aislado",
    "rampa": "Rampa creciente",
    "aleatorio": "Variable (ruido diario)",
    "csv": "CSV propio",
}


def patron(tipo: str, nivel: float = 1000.0, dias: int = 90, calentamiento: int = 14, on: int = 14, off: int = 7,
           pulso: int = 3, cv: float = 0.45, semilla: int = 42, datos: np.ndarray | None = None):
    """Devuelve (x, mask, u0). Los días de calentamiento solo inicializan el adstock.

    Los días previos se definen hacia atrás desde el día 1, así que alargar el calentamiento no cambia
    ningún día ya existente: añadir una versión con más rezagos no altera las demás.
    """
    dias, calentamiento = int(dias), int(calentamiento)
    n = dias + calentamiento
    t = np.arange(n) - calentamiento
    if tipo == "constante":
        x = np.full(n, float(nivel))
    elif tipo == "flights":
        x = np.where(np.mod(t, on + off) < on, float(nivel), 0.0)
    elif tipo == "pulso":
        x = np.where((t >= 0) & (t < pulso), float(nivel), 0.0)
    elif tipo == "rampa":
        x = nivel * np.clip(0.2 + 1.6 * np.clip(t, 0, None) / max(dias - 1, 1), 0.2, 1.8)
    elif tipo == "aleatorio":
        sigma = np.sqrt(np.log1p(cv ** 2))
        previo = np.random.default_rng(semilla + 1).lognormal(0, sigma, calentamiento)[::-1]
        actual = np.random.default_rng(semilla).lognormal(0, sigma, dias)
        x = nivel * np.concatenate([previo, actual])
    elif tipo == "csv":
        if datos is None or len(datos) < 2:
            raise ValueError("El CSV necesita al menos 2 días de inversión.")
        x = np.clip(np.nan_to_num(np.asarray(datos, dtype=float)), 0, None)
        if calentamiento >= len(x):
            raise ValueError("Los días de calentamiento deben ser menos que los días del CSV.")
        mask = np.arange(len(x)) >= calentamiento
        positivos = x[mask][x[mask] > 0]
        if positivos.size == 0:
            raise ValueError("La columna elegida no tiene inversión positiva.")
        return x, mask, float(np.median(positivos))
    else:
        raise ValueError(f"Patrón desconocido: {tipo}")
    mask = t >= 0
    positivos = x[mask][x[mask] > 0]
    return x, mask, float(np.median(positivos)) if positivos.size else float(nivel)


def contexto(modo: str, base: str, tipo: str, versiones, calentamiento_csv: int = CALENTAMIENTO_CSV, **kw) -> Contexto:
    """Patrón de inversión compartido por todas las versiones."""
    defecto = motor.MODOS[modo]["lag"]
    if tipo == "csv":
        warm = int(calentamiento_csv)
    elif defecto is None:
        warm = motor.LAG_INFINITO_MAX      # fijo: el resultado no depende de qué otras versiones haya
    else:
        warm = max((int(v.max_lag) if v.max_lag is not None else defecto for v in versiones), default=defecto)
    x, mask, u0 = patron(tipo, calentamiento=warm, **kw)
    return Contexto(modo=modo, base=base, x=x, mask=mask, u0=u0, patron=PATRONES[tipo])


# ---------------------------------------------------------------------------
# Curvas estimadas (series.csv que sube el usuario)
# ---------------------------------------------------------------------------
def leer_series(origen) -> pd.DataFrame:
    """Lee un series.csv y devuelve las curvas con efecto medible."""
    df = leer_csv(origen)
    faltan = {"configuracion", "modelo", "serie", "alpha", "k", "s", "beta", "inversion_tipica_dia"} - set(df.columns)
    if faltan:
        raise ValueError(f"Al series.csv le faltan las columnas: {', '.join(sorted(faltan))}.")
    return df.loc[df["inversion_tipica_dia"].notna() & (df["beta"] > 0)].reset_index(drop=True)


def plantilla_series() -> bytes:
    """series.csv de ejemplo, con las columnas que lee leer_series."""
    columnas = ["configuracion", "modelo", "serie", "alpha", "k", "s", "beta", "inversion_tipica_dia",
                "revenue_por_venta"]
    filas = [["Ejemplo", "Modelo A", "Búsqueda", 0.3, 1.0, 1.0, 120.0, 1000.0, 50.0],
             ["Ejemplo", "Modelo A", "Redes sociales", 0.5, 1.2, 1.5, 90.0, 800.0, 50.0],
             ["Ejemplo", "Modelo A", "Televisión", 0.8, 1.0, 2.0, 200.0, 3000.0, 50.0]]
    return pd.DataFrame(filas, columns=columnas).to_csv(index=False).encode("utf-8-sig")


def versiones_series(df: pd.DataFrame, max_lag: int = 14) -> pd.DataFrame:
    valor = df.get("revenue_por_venta", pd.Series(0.0, index=df.index)).fillna(0.0)
    return _ordenar(pd.DataFrame({
        "visible": True,
        "nombre": df["serie"].astype(str),
        "alpha": df["alpha"].astype(float),
        "ec": df["k"].astype(float),
        "s": df["s"].astype(float),
        "max_lag": float(max_lag),
        "beta": df["beta"].astype(float),
        "valor": valor.astype(float),
        "tipico": df["inversion_tipica_dia"].astype(float),
        "color": "Auto",
    }))
