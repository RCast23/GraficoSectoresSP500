"""Panel de sectores del S&P 500 (Streamlit).

Precios: yfinance (ETFs sectoriales SPDR + SPY + VIX).
Macro: FRED (tipos, curva, inflación). Es opcional: sin clave, solo se muestra el VIX.
Herramienta de seguimiento y aprendizaje, no asesoramiento financiero.
"""
import base64
import html as html_lib
import os
import re
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Sectores S&P 500", page_icon="📊", layout="wide")

# ---------------------------------------------------------------- configuración
# ticker, nombre, qué incluye, grupo del ciclo
SECTORS = [
    ("XLK", "Tecnología", "Software, chips", "ciclico"),
    ("XLC", "Comunicaciones", "Telecom, redes, medios", "otro"),
    ("XLY", "Consumo discrecional", "Coches, ropa, ocio", "ciclico"),
    ("XLF", "Finanzas", "Bancos, seguros", "ciclico"),
    ("XLI", "Industria", "Maquinaria, transporte", "ciclico"),
    ("XLB", "Materiales", "Química, minería", "ciclico"),
    ("XLRE", "Inmobiliario", "Alquiler, oficinas", "otro"),
    ("XLV", "Salud", "Farma, hospitales", "defensivo"),
    ("XLP", "Consumo básico", "Alimentación, higiene", "defensivo"),
    ("XLU", "Servicios públicos", "Luz, agua, gas", "defensivo"),
    ("XLE", "Energía", "Petróleo, gas", "ciclico"),
]
TICKERS = [s[0] for s in SECTORS]
NAME = {s[0]: s[1] for s in SECTORS}
EN = {  # nombres en inglés (clasificación GICS), para reconocerlos en otras webs y apps
    "XLK": "Information Technology", "XLC": "Communication Services", "XLY": "Consumer Discretionary",
    "XLF": "Financials", "XLI": "Industrials", "XLB": "Materials", "XLRE": "Real Estate",
    "XLV": "Health Care", "XLP": "Consumer Staples", "XLU": "Utilities", "XLE": "Energy",
}
GROUP_SHORT = {"ciclico": "Cíclico", "defensivo": "Defensivo", "otro": "Otro"}
BENCH = "SPY"
PERIODS = ["1S", "1M", "3M", "6M", "YTD", "1A"]
# A partir de este % (en valor absoluto) el color del mapa de calor llega al máximo
SATURATION = {"1S": 4, "1M": 8, "3M": 15, "6M": 20, "YTD": 25, "1A": 35}

GREEN, RED, GREY = (99, 153, 34), (226, 75, 74), (128, 128, 128)
GREEN_HEX, RED_HEX = "#639922", "#E24B4A"

CSS = """
<style>
.block-container{max-width:1180px;padding-top:4.5rem}
@media (max-width:640px){.block-container{padding-left:.8rem;padding-right:.8rem}}

/* rejillas: 2 columnas en móvil, más en pantallas grandes */
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.tile{border-radius:10px;padding:8px 10px}
.tile .n{font-size:.85rem;font-weight:600;line-height:1.25}
.tile .en{font-size:.7rem;opacity:.75;font-style:italic;line-height:1.2;margin-top:1px}
.tile .d{font-size:.7rem;opacity:.7;margin:1px 0 6px;line-height:1.25}
.tile .v{font-size:1rem;font-weight:600;text-align:right}
.bt{display:flex;justify-content:space-between;align-items:center;gap:6px}
.gp{font-size:.66rem;padding:1px 7px;border-radius:999px;border:1px solid rgba(128,128,128,.45);opacity:.85;white-space:nowrap}
.spark{width:100%;height:64px;display:block;margin:6px 0 4px}
a.tile{display:block;text-decoration:none!important;color:inherit!important}
a.tile:hover{filter:brightness(1.1)}
.card{background:rgba(128,128,128,.12);border-radius:10px;padding:10px 12px}
.card .l{font-size:.75rem;opacity:.7}
.card .v{font-size:1.25rem;font-weight:600}
.card .c{font-size:.72rem;opacity:.7;margin-top:2px;line-height:1.25}
.card .a{font-size:.72rem;margin-top:6px;padding-top:6px;border-top:1px solid rgba(128,128,128,.25);line-height:1.3}
.card .lv{font-size:.78rem;font-weight:600;margin-top:2px;line-height:1.25}
.row{display:flex;align-items:center;gap:8px;font-size:.78rem;margin:6px 0}
.row .n{width:108px;opacity:.8;line-height:1.25}
.row .val{width:58px;text-align:right;font-weight:600}
.track{flex:1;display:flex;height:12px}
.half{width:50%;display:flex}
.half.l{justify-content:flex-end;border-right:1px solid rgba(128,128,128,.5)}
.bar{height:12px}
.sec{font-size:.85rem;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.sec .t{opacity:.7}
.sec .r{font-size:.72rem;opacity:.6}
.chip{font-size:.78rem;padding:2px 8px;border-radius:6px;font-weight:600}
.legend{display:flex;flex-wrap:wrap;align-items:center;gap:5px;font-size:.7rem;opacity:.7;margin-top:8px}
.legend i{display:block;width:20px;height:10px;border-radius:2px}
.lg2{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.75rem;margin:2px 0 4px;opacity:.9}
.lg2 i{display:inline-block;width:14px;height:3px;margin-right:5px;vertical-align:middle;border-radius:2px}
.banner{margin-top:8px;font-size:.85rem;padding:8px 10px;border-radius:10px}
.ph{border:1px solid rgba(128,128,128,.3);border-radius:10px;padding:10px}
.ph .t{font-size:.85rem;font-weight:600}
.ph .s{font-size:.7rem;opacity:.7;margin:1px 0 6px}
.ph p{font-size:.78rem;margin:2px 0;line-height:1.3}
.note{font-size:.72rem;opacity:.6;margin-top:6px}
.af{font-size:.72rem;opacity:.85;text-align:right;margin-top:2px}
.chg{width:100%;border-collapse:collapse;font-size:.78rem;margin-top:6px}
.chg th{font-weight:600;text-align:left;opacity:.7;padding:4px 6px}
.chg td{padding:4px 6px;border-top:1px solid rgba(128,128,128,.2)}
.tile a.tl{display:block;text-decoration:none!important;color:inherit!important}
.emp summary{cursor:pointer;font-size:.72rem;opacity:.85;margin-top:6px}
.emp table{width:100%;font-size:.72rem;border-collapse:collapse;margin-top:4px}
.emp td{padding:3px 6px;border-top:1px solid rgba(128,128,128,.3)}
.emp td.rn{text-align:right;font-weight:600;white-space:nowrap;padding:3px 8px;background:#1f2937;border-radius:5px}
.emp td.r{text-align:right;font-weight:600;white-space:nowrap;padding-left:6px}

@media (min-width:700px){
  .grid.tiles{grid-template-columns:repeat(3,minmax(0,1fr))}
  .grid.cards{grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
  .grid.macro{grid-template-columns:repeat(3,minmax(0,1fr))}
  .spark{height:84px}
  .tile{padding:12px 14px}
  .tile .n{font-size:.95rem}
  .tile .d{font-size:.75rem}
  .tile .v{font-size:1.15rem}
  .card .v{font-size:1.4rem}
  .card .l,.card .c,.card .a{font-size:.8rem}
  .row{font-size:.85rem}
  .row .n{width:150px}
}
@media (min-width:1000px){.grid.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}}

/* selector de fecha + botón Hoy en la misma fila (también en móvil) */
[class*="st-key-daterow_"] [data-testid="stHorizontalBlock"]{flex-direction:row!important;flex-wrap:nowrap!important;align-items:flex-end;gap:.5rem}
[class*="st-key-daterow_"] :is([data-testid="stColumn"],[data-testid="column"]){min-width:0!important;width:auto!important}
[class*="st-key-daterow_"] :is([data-testid="stColumn"],[data-testid="column"]):first-child{flex:1 1 0!important}
[class*="st-key-daterow_"] :is([data-testid="stColumn"],[data-testid="column"]):last-child{flex:0 0 auto!important}

/* título de bloque + botón ⓘ en la misma línea (también en móvil) */
[class*="st-key-hdr_"]{margin:1.3rem 0 .4rem}
[class*="st-key-hdr_"] [data-testid="stHorizontalBlock"]{flex-direction:row!important;flex-wrap:nowrap!important;align-items:center;justify-content:flex-start;gap:.5rem}
[class*="st-key-hdr_"] :is([data-testid="stColumn"],[data-testid="column"]){min-width:0!important;width:auto!important}
[class*="st-key-hdr_"] :is([data-testid="stColumn"],[data-testid="column"]):first-child{flex:0 1 auto!important}
[class*="st-key-hdr_"] :is([data-testid="stColumn"],[data-testid="column"]):last-child{flex:0 0 auto!important}
[class*="st-key-hdr_"] button{padding:0 .6rem;min-height:1.8rem}

/* ventana de ayuda: fórmulas y tablas no se salen de la pantalla (scroll horizontal si hace falta) */
[data-testid="stPopoverBody"]{max-width:calc(100vw - 1.5rem)!important}
.katex{font-size:1.05em}
.katex-display{overflow-x:auto;overflow-y:hidden;max-width:100%;padding:.2rem 0;margin:.5em 0}
[data-testid="stPopoverBody"] table{display:block;overflow-x:auto;max-width:100%}
@media (max-width:640px){.katex{font-size:.9em}}
</style>
"""


# ---------------------------------------------------------------- datos
@st.cache_data(ttl=1500, show_spinner="Descargando precios…")
def load_prices() -> pd.DataFrame:
    tickers = TICKERS + [BENCH, "^VIX", "CL=F", "HG=F", "GC=F"]  # + petróleo, cobre y oro (opcionales)
    df = yf.download(tickers, period="6y", auto_adjust=True, progress=False)["Close"]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df.dropna(axis=1, how="all").dropna(how="all").ffill()
    missing = [t for t in TICKERS + [BENCH] if t not in df.columns]
    if missing:  # al lanzar un error, esta respuesta no se guarda en caché
        raise ValueError(
            "Yahoo Finance no devolvió datos de: " + ", ".join(missing)
            + ". Inténtalo de nuevo en unos minutos."
        )
    return df


@st.cache_data(ttl=3600)
def fred(series_id: str, key: str) -> pd.Series:
    start = (datetime.today() - timedelta(days=7 * 365)).strftime("%Y-%m-%d")
    r = requests.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={"series_id": series_id, "api_key": key, "file_type": "json",
                "observation_start": start},
        timeout=15,
    )
    r.raise_for_status()
    s = pd.Series(
        {pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce")
         for o in r.json()["observations"]}
    )
    return s.dropna().sort_index()


def fred_key():
    try:
        key = st.secrets.get("FRED_API_KEY")
    except Exception:
        key = None
    return key or os.environ.get("FRED_API_KEY")


def is_mobile() -> bool:
    """Detección aproximada por el User-Agent; solo ajusta valores por defecto del gráfico."""
    try:
        ua = st.context.headers.get("User-Agent", "") or ""
    except Exception:
        return False
    return any(k in ua for k in ("Mobi", "Android", "iPhone", "iPad"))


def ref_date(last: pd.Timestamp, period: str) -> pd.Timestamp:
    return {
        "1S": last - pd.Timedelta(days=7),
        "1M": last - pd.DateOffset(months=1),
        "3M": last - pd.DateOffset(months=3),
        "6M": last - pd.DateOffset(months=6),
        "1A": last - pd.DateOffset(years=1),
        "YTD": pd.Timestamp(year=last.year - 1, month=12, day=31),
    }[period]


def value_at(df: pd.DataFrame, ref: pd.Timestamp) -> pd.Series:
    """Último valor de cada columna en la fecha ref o antes (por columna)."""
    sub = df.loc[:ref]
    return sub.iloc[-1] if len(sub) else df.iloc[0]


HORIZONS = {
    "+1M": pd.DateOffset(months=1),
    "+3M": pd.DateOffset(months=3),
    "+6M": pd.DateOffset(months=6),
    "+1A": pd.DateOffset(years=1),
}


def after_end(base, choice, last_avail):
    """Fecha hasta la que se muestra lo ocurrido después de `base` (None si está oculto)."""
    if choice == "Oculto":
        return None
    if choice == "Hasta hoy":
        return last_avail
    return min(base + HORIZONS[choice], last_avail)


def horizon_picker(base, last_avail, key: str) -> str:
    """Selector de horizonte: solo ofrece los que ya han ocurrido a partir de `base`."""
    opts = ["Oculto"] + [h for h, off in HORIZONS.items() if base + off <= last_avail] + ["Hasta hoy"]
    if st.session_state.get(key) not in opts:  # la selección anterior ya no es válida con esta fecha
        st.session_state[key] = "Oculto"
    return st.segmented_control("Ver qué pasó después de esa fecha", opts, key=key) or "Oculto"


def _go_today(key: str):
    st.session_state[key] = datetime.now(ZoneInfo("Europe/Madrid")).date()
    if "d" in st.query_params:
        del st.query_params["d"]


def parse_date(txt):
    try:
        return datetime.strptime(txt, "%Y-%m-%d").date()
    except Exception:
        return None


def pick_date(label: str, min_d: date, max_d: date, key: str) -> date:
    """Selector de fecha; por defecto, hoy (o la fecha que venga en la URL)."""
    qd = parse_date(st.query_params.get("d") or "")
    default = min(max(qd, min_d), max_d) if qd else max_d
    with st.container(key=f"daterow_{key}"):
        col_d, col_b = st.columns([3, 1])
        with col_d:
            picked = st.date_input(label, value=default, min_value=min_d, max_value=max_d,
                                   key=key, format="DD/MM/YYYY")
        if isinstance(picked, (list, tuple)):
            picked = picked[0] if picked else default
        picked = picked or default
        with col_b:
            st.button("Hoy", key=f"hoy_{key}", on_click=_go_today, args=(key,), disabled=picked >= max_d)
    return picked


# ---------------------------------------------------------------- formato
def fmt(x: float, d: int = 1, sign: bool = True) -> str:
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace(".", ",")


def tile_color(x: float, sat: float) -> str:
    """Gris neutro en 0; se intensifica hasta el color máximo en ±sat."""
    p = min(abs(x) / sat, 1)
    target = GREEN if x >= 0 else RED
    r, g, b = (round(c0 + (c1 - c0) * p) for c0, c1 in zip(GREY, target))
    return f"rgba({r},{g},{b},{0.18 + 0.62 * p:.2f})"


def num_color(x: float, sat: float) -> str:
    """Color de texto para cifras sobre fondo oscuro: gris claro en 0 y verde o rojo cada vez más vivo hasta ±sat
    (la misma escala que el mapa de calor)."""
    p = min(abs(x) / sat, 1)
    target = (74, 222, 128) if x >= 0 else (248, 113, 113)
    r, g, b = (round(c0 + (c1 - c0) * p) for c0, c1 in zip((190, 196, 206), target))
    return f"rgb({r},{g},{b})"


BLUE, AMBER = (55, 138, 221), (239, 159, 39)

# Escalas de color y franjas de cada dato macro (orientativas; se explican en el botón ⓘ del bloque).
# stops: (valor, color) entre los que se interpola; cuts/labels: límites y nombre de cada franja.
MACRO_SCALES = {
    "vix": dict(stops=[(12, GREEN), (20, GREY), (27, AMBER), (35, RED)],
                cuts=[15, 20, 30], labels=["Calma total", "Calma", "Nerviosismo", "Tensión fuerte"]),
    "bono": dict(stops=[(1.0, BLUE), (3.0, GREY), (3.75, GREEN), (4.5, AMBER), (5.5, RED)],
                 cuts=[2, 3, 4, 5], labels=["Muy baja", "Baja", "Media", "Alta", "Muy alta"]),
    "real": dict(stops=[(-1.5, BLUE), (1.0, GREY), (1.75, GREEN), (2.5, AMBER), (3.5, RED)],
                 cuts=[0, 1, 2], labels=["Muy baja", "Baja", "Media", "Alta"]),
    "curva": dict(stops=[(-1.0, RED), (0.0, AMBER), (0.5, GREEN), (1.5, GREEN)],
                  cuts=[0, 1], labels=["Invertida", "Normal o plana", "Pronunciada"]),
    "infl": dict(stops=[(0.0, BLUE), (1.5, GREEN), (2.5, GREEN), (4.0, AMBER), (6.0, RED)],
                 cuts=[1, 3, 5], labels=["Muy baja", "Normal", "Alta", "Muy alta"]),
}
# El ratio discrecional / básico se colora por su cambio (como el mapa de calor); % a partir del cual el color es máximo
RATIO_SAT = {"1S": 2, "1M": 4, "3M": 7, "6M": 10, "YTD": 12, "1A": 17}


def macro_level(metric: str, x: float):
    """Devuelve (nombre de la franja, color de fondo) de un dato macro."""
    sc = MACRO_SCALES[metric]
    stops = sc["stops"]
    if x <= stops[0][0]:
        rgb = stops[0][1]
    elif x >= stops[-1][0]:
        rgb = stops[-1][1]
    else:
        rgb = stops[-1][1]
        for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
            if x0 <= x <= x1:
                f = (x - x0) / (x1 - x0)
                rgb = tuple(round(a + (b - a) * f) for a, b in zip(c0, c1))
                break
    label = sc["labels"][-1]
    for cut, lab in zip(sc["cuts"], sc["labels"]):
        if x < cut:
            label = lab
            break
    return label, f"rgba({rgb[0]},{rgb[1]},{rgb[2]},0.4)"


# Explicaciones de cada bloque: ("md", texto) o ("tex", fórmula)
INFO = {
    "fecha": [
        ("md", "Por defecto el panel muestra la situación actual. Si eliges una **fecha pasada**, todo se calcula como si estuvieras en ese día: solo se usan datos de esa fecha y anteriores, y los periodos (1S, 1M, 3M…) se miden hacia atrás desde ella. Sirve para estudiar cómo estaba el mercado en un momento concreto.\n\n- Si la fecha cae en fin de semana o festivo, se usa el último cierre anterior.\n- **Ver qué pasó después** te deja elegir el horizonte (+1M, +3M, +6M, +1A o hasta hoy; empieza en Oculto). En el mapa de calor añade el rendimiento posterior de cada sector hasta ese punto; en el contexto macro, el valor de cada dato al final del horizonte y cuánto ha cambiado desde la fecha de análisis; en el gráfico de velas, las velas posteriores más tenues y una línea en la fecha elegida. Solo se ofrecen los horizontes que ya han ocurrido: con una fecha de hace dos semanas, por ejemplo, no hay +1M.\n- El botón **Hoy** vuelve a la situación actual.\n- La inflación solo usa datos publicados al menos unos 45 días antes de la fecha, que es aproximadamente lo que tarda en publicarse el IPC.\n- Es una herramienta de estudio, no una simulación de operaciones, y el pasado no garantiza el futuro."),
    ],
    "macro": [
        ("md", "Datos de la economía que influyen en cómo se comportan los sectores. Bajo cada cifra aparece su **cambio en el periodo** elegido. Las escalas de abajo son orientativas y simplificadas: no existe un umbral oficial de alto o bajo.\n\n**Colores:** cada tarjeta se tiñe según su nivel (y el nivel aparece también en palabras bajo la cifra): verde = normal o tranquilo, ámbar = elevado, rojo = alto o tensión, azul = muy bajo y gris = punto medio. El color indica el nivel, no si es bueno o malo para ti: por ejemplo, una rentabilidad alta es mala para quien pide un préstamo y buena para quien ahorra. El ratio discrecional / básico se colorea según su cambio en el periodo, como el mapa de calor (verde si sube, rojo si baja)."),
        ("tex", r"\text{Cambio} = \text{valor actual} - \text{valor inicial}"),
        ("md", "**Dónde:** *valor actual* es el dato en la fecha de análisis (o el último disponible) y *valor inicial*, el dato al comenzar el periodo elegido (por ejemplo, hace 3 meses). El resultado se da en puntos (VIX), en puntos porcentuales (bono, curva, inflación) o en % (ratio discrecional / básico)."),
        ("md", "**VIX (miedo):** mide la volatilidad que el mercado espera para el S&P 500 en los próximos 30 días. Lo calcula la CBOE a partir de los precios de sus opciones; aquí es un dato ya calculado. Su cambio se mide en puntos.\n\n| VIX | Lectura |\n|---|---|\n| Menos de 15 | Calma total |\n| 15 – 20 | Calma |\n| 20 – 30 | Nerviosismo |\n| Más de 30 | Tensión fuerte |"),
        ("md", "**Bono 10 años:** rentabilidad anual que paga el bono del Tesoro de EE. UU. a 10 años (dato directo de FRED). Su cambio se mide en puntos porcentuales (pp). ¿Está alto o bajo? Depende de con qué lo compares.\n\n**1. Frente a su historia reciente:**\n\n| Rentabilidad | Lectura |\n|---|---|\n| Menos de 2% | Muy baja (típica de 2020–2021) |\n| 2% – 3% | Baja |\n| 3% – 4% | Media |\n| 4% – 5% | Alta |\n| Más de 5% | Muy alta (máximos desde 2007) |\n\nReferencias: el máximo histórico semanal fue 15,68% (octubre de 1981) y el mínimo, 0,55% (agosto de 2020). La media anual fue 0,89% en 2020, 1,45% en 2021, 2,95% en 2022, 3,96% en 2023 y 4,19% en 2024. A finales de octubre de 2026 rondaba el 5% (dato fechado: puede haber cambiado)."),
        ("md", "**2. Frente a la inflación** (rentabilidad real aproximada): un bono que rinde un 4% con una inflación del 3,5% da muy poco en términos reales. Es la tarjeta **Bono real (aprox.)**."),
        ("tex", r"\text{Rentab. real} \approx \text{bono 10 años} - \text{inflación anual}"),
        ("md", "**Dónde:** *bono 10 años* es la rentabilidad actual de ese bono (en %) e *inflación anual* es la subida de precios de los últimos 12 meses (en %). Ejemplo: 4,2% − 3,0% = 1,2% de rentabilidad real."),
        ("md", "| Rentabilidad real | Lectura |\n|---|---|\n| Negativa | Muy baja: no compensa la inflación |\n| 0% – 1% | Baja |\n| 1% – 2% | Media |\n| Más de 2% | Alta |"),
        ("md", "**Qué implica que el bono a 10 años suba o baje**\n\nIdea clave: el precio de un bono y su rentabilidad van en sentido contrario. Si los inversores venden bonos, su precio baja y su rentabilidad sube; si los compran, ocurre lo contrario. Esa rentabilidad es la referencia de lo que cuesta el dinero a largo plazo: hipotecas, créditos a empresas y la valoración de casi cualquier activo se miden contra ella.\n\n**Si está alta o sube:**\n- El crédito es más caro (hipotecas, deuda de empresas).\n- Los bonos compiten mejor con las acciones, y los beneficios futuros valen menos hoy.\n- Suelen sufrir más: inmobiliario, servicios públicos, empresas muy endeudadas y de crecimiento, como buena parte de tecnología.\n- Suelen aguantar mejor: bancos y aseguradoras, hasta cierto punto.\n\n**Si está baja o baja:**\n- El crédito es más barato y las acciones resultan más atractivas frente a los bonos.\n- Suelen beneficiarse: inmobiliario, servicios públicos y crecimiento.\n- Suelen notarlo los bancos, por un margen de intereses más estrecho."),
        ("md", "**Por qué se mueve:** sube cuando el mercado espera más crecimiento, más inflación o tipos más altos de los bancos centrales; baja cuando espera una economía más débil, menos inflación o recortes de tipos, y también cuando los inversores buscan refugio. Por eso **el mismo nivel puede significar cosas distintas**: una subida porque la economía va fuerte suele sentar bien a la bolsa; una subida por miedo a la inflación, mal. Los movimientos bruscos suelen importar más que el nivel. Conviene mirarlo junto con la inflación (rentabilidad real) y con la curva 10a-2a. Son tendencias generales, no reglas."),
        ("md", "**Curva 10a-2a:** diferencia entre la rentabilidad del bono a 10 años y la del bono a 2 años."),
        ("tex", r"\begin{aligned}\text{Curva} &= \text{rentab. bono 10 años}\\ &\quad - \text{rentab. bono 2 años}\end{aligned}"),
        ("md", "**Dónde:** *rentab. bono 10 años* y *rentab. bono 2 años* son las rentabilidades actuales de esos dos bonos (en %). El resultado se da en puntos porcentuales (pp). Ejemplo: 4,1% − 3,7% = +0,4 pp."),
        ("md", "| Curva (pp) | Lectura |\n|---|---|\n| Más de +1 | Pronunciada |\n| 0 a +1 | Normal o plana |\n| Negativa | Invertida: históricamente ha precedido a recesiones, aunque a veces da falsas alarmas |"),
        ("md", "**Inflación anual:** cuánto han subido los precios (IPC de EE. UU.) respecto al mismo mes del año anterior. Se publica una vez al mes y con retraso. El objetivo de la Reserva Federal es un 2%; por encima de un 3% se considera alta."),
        ("tex", r"\text{Inflación} = \left(\frac{IPC_t}{IPC_{t-12}} - 1\right) \times 100"),
        ("md", "**Dónde:** *IPC* es el índice de precios al consumo, un número que mide el nivel de precios en cada mes. *IPC t* es el del mes actual (el último publicado) e *IPC t−12*, el del mismo mes del año anterior. El × 100 lo expresa en %. Ejemplo: si el IPC pasa de 300 a 309, la inflación es (309 / 300 − 1) × 100 = 3%."),
        ("md", "| Inflación anual | Lectura |\n|---|---|\n| Menos de 1% | Muy baja |\n| 1% – 3% | Normal (el objetivo es 2%) |\n| 3% – 5% | Alta |\n| Más de 5% | Muy alta |"),
        ("md", "**Discrecional / básico:** compara el precio del ETF de consumo discrecional (coches, ropa, ocio) con el de consumo básico (alimentación, higiene). Si sube, los inversores prefieren lo que depende de que la gente gaste con confianza; si baja, prefieren lo que se consume siempre. Es una pista del apetito por el riesgo del mercado, no una señal."),
        ("tex", r"\text{Ratio} = \frac{P_{\text{discrecional}}}{P_{\text{básico}}}"),
        ("md", "**Dónde:** *P discrecional* es el precio de cierre del ETF de consumo discrecional y *P básico*, el del ETF de consumo básico. El valor del ratio en sí no importa (depende de los precios de los dos ETFs); lo que importa es su **cambio en el periodo**, que aparece bajo la cifra. A veces gira antes que el mercado, pero no siempre acierta.\n\nSe colorea con el método del mapa de calor: gris si no cambia y verde o rojo más intenso cuanto mayor es el cambio, hasta ±2% (1S), ±4% (1M), ±7% (3M), ±10% (6M), ±12% (YTD) y ±17% (1A). Si el cambio supera un cuarto de ese umbral, el nivel dice *Más apetito por riesgo* (sube) o *Más cautela* (baja)."),
    ],
    "mapa": [
        ("md", "Cada casilla es un sector del S&P 500 con lo que ha subido o bajado en el periodo elegido. Cada sector se sigue con un ETF de SPDR, un fondo que replica ese sector. **Toca una casilla para abrir el gráfico de velas de ese sector.**\n\n**Cíclico / Defensivo / Otro:** etiqueta de cada casilla según la clasificación simplificada del panel, la misma de la vista de ciclo. Comunicaciones e inmobiliario aparecen como *Otro* porque la fuente del modelo no los asigna a ninguna fase del ciclo y no entran en ninguno de los dos grupos.\n\n**Ver tendencias:** el interruptor cambia las casillas por gráficas pequeñas. Cada línea muestra lo que ha subido o bajado el sector desde el inicio del periodo, empezando en 0 % (línea discontinua), con el S&P 500 en gris como referencia. Por defecto cada gráfica tiene su propia escala vertical, para ver bien la forma de la tendencia: la altura no es comparable entre sectores y el porcentaje da la magnitud. Con *Misma escala para todos* sí se pueden comparar en altura, pero las de los sectores que casi no se mueven quedan casi planas. Con *Ver qué pasó después*, la línea continúa más tenue tras la fecha de análisis."),
        ("tex", r"\text{Rendimiento} = \left(\frac{P_{\text{final}}}{P_{\text{inicio}}} - 1\right) \times 100"),
        ("md", "**Dónde:**\n- **P final:** último precio disponible en la fecha de análisis.\n- **P inicio:** último cierre en la fecha de inicio del periodo (hace 7 días, 1, 3, 6 o 12 meses; en YTD, el último cierre del año anterior).\n- El × 100 convierte el resultado en %.\n- Los precios están ajustados por dividendos, así que el resultado incluye lo que reparten.\n\n**Color:** el gris es 0%. Cuanto más se aleja de 0, más intenso es el verde (sube) o el rojo (baja), hasta llegar al color máximo en un umbral que depende del periodo."),
        ("tex", r"\text{intensidad} = \min\left(\frac{|\text{rendimiento}|}{\text{umbral}}, 1\right)"),
        ("md", "**Dónde:** *rendimiento* es el % de la casilla, sin signo, y *umbral* es el % a partir del cual el color llega al máximo. *min(…, 1)* limita el resultado a 1: con 0 la casilla es gris y con 1 tiene el verde o el rojo más intenso.\n\nUmbrales: 1S ±4%, 1M ±8%, 3M ±15%, 6M ±20%, YTD ±25%, 1A ±35%.\n\n**Nombre de cada sector en español, en inglés y su ETF:**\n\n| Español | English | ETF |\n|---|---|---|\n| Tecnología | Information Technology | XLK |\n| Comunicaciones | Communication Services | XLC |\n| Consumo discrecional | Consumer Discretionary | XLY |\n| Finanzas | Financials | XLF |\n| Industria | Industrials | XLI |\n| Materiales | Materials | XLB |\n| Inmobiliario | Real Estate | XLRE |\n| Salud | Health Care | XLV |\n| Consumo básico | Consumer Staples | XLP |\n| Servicios públicos | Utilities | XLU |\n| Energía | Energy | XLE |"),
    ],
    "fuerza": [
        ("md", "Compara cada sector con el mercado (el S&P 500, que se sigue con el ETF SPY). Responde a: ¿va mejor o peor que el conjunto? El porcentaje del S&P 500 junto al título se colorea con la misma escala que el mapa de calor."),
        ("tex", r"\begin{aligned}\text{Fuerza relativa} &= \text{rendim. del sector}\\ &\quad - \text{rendim. del S\&P 500}\end{aligned}"),
        ("md", "**Dónde:** *rendim. del sector* y *rendim. del S&P 500* son lo que ha subido o bajado cada uno en el mismo periodo (en %), calculado como en el mapa de calor.\n\nSe expresa en **puntos porcentuales (pp)**, no en %. Ejemplo: si el sector sube un 5% y el S&P 500 un 3%, su fuerza relativa es +2 pp.\n\nPositivo (verde): va mejor que el mercado. Negativo (rojo): va peor. Un sector puede subir y aun así salir en rojo si sube menos que el mercado. La longitud de las barras se escala respecto al valor más grande."),
    ],
    "ciclo": [
        ("md", "Agrupa sectores según su sensibilidad al ciclo económico y compara el rendimiento medio de cada grupo.\n\n- **Cíclicos** (dependen de que la economía vaya bien): tecnología, consumo discrecional, finanzas, industria, materiales y energía.\n- **Defensivos** (aguantan mejor en las crisis): consumo básico, salud y servicios públicos.\n- **Otro:** comunicaciones e inmobiliario, que la fuente no asigna a ninguna fase del ciclo.\n\n**Por qué esta agrupación (y sus límites):** la página de StockCharts no habla de «cíclicos» ni de «defensivos»: describe qué sectores lideran en cada momento. Tecnología y consumo discrecional lideran el inicio de una subida; materiales y energía, cerca del techo; el giro llega cuando el liderazgo pasa de energía a consumo básico; y en la contracción, con los tipos a la baja, se benefician las empresas de servicios públicos y los bancos. La agrupación es **una interpretación mía** a partir de eso: en cíclicos están los sectores que lideran el inicio o el final de la subida, y en defensivos consumo básico, salud y servicios públicos por convención habitual. Dos matices: la fuente asocia a los bancos con la contracción, no con la expansión, así que finanzas es discutible como cíclico; y no menciona salud, industria, comunicaciones ni inmobiliario. Es una simplificación basada en un modelo teórico, no una ley."),
        ("tex", r"\overline{r}_{\text{cíclicos}} = \frac{r_{XLK} + r_{XLY} + r_{XLF} + r_{XLI} + r_{XLB} + r_{XLE}}{6}"),
        ("tex", r"\overline{r}_{\text{defensivos}} = \frac{r_{XLP} + r_{XLV} + r_{XLU}}{3}"),
        ("md", "**Dónde:** *r* es el rendimiento en el periodo (en %) del ETF de cada sector, y el nombre de abajo indica cuál: XLK es tecnología, XLY consumo discrecional, XLF finanzas, XLI industria, XLB materiales, XLE energía, XLP consumo básico, XLV salud y XLU servicios públicos. La barra sobre la *r* indica que es una media, y se divide entre 6 y entre 3 porque ese es el número de sectores de cada grupo.\n\nEs una media simple: todos los sectores pesan lo mismo. Si la de los cíclicos es mayor o igual, aparece **modo confianza**; si es menor, **modo cautela**. Orienta, no predice.\n\n**Para qué sirve:** es un termómetro de apetito por el riesgo. Cuando mandan los cíclicos, el mercado suele estar confiado; cuando mandan los defensivos, cauteloso.\n\n**Fuente:** [StockCharts: Sector Rotation Analysis](https://chartschool.stockcharts.com/table-of-contents/market-analysis/sector-rotation-analysis)."),
    ],
    "grafico": [
        ("md", "Cada **vela** resume un periodo (un día o una semana) con cuatro precios: apertura, máximo, mínimo y cierre. Si cierra por encima de donde abrió, es verde; si cierra por debajo, es roja. El cuerpo va de la apertura al cierre y las mechas llegan hasta el máximo y el mínimo."),
        ("md", "Las **medias móviles** suavizan el precio para ver la tendencia. Son medias simples de los últimos *n* cierres diarios, con n = 50 y n = 200 sesiones:"),
        ("tex", r"\text{MM}_n(t) = \frac{1}{n}\sum_{i=0}^{n-1} P_{t-i}"),
        ("md", "**Dónde:** *MM* es la media móvil de *n* sesiones en el día *t*; *n* es cuántas sesiones promedia (50 o 200); *P t−i* es el precio de cierre de hace *i* sesiones (con *i* = 0 es el día *t*, con *i* = 1 el día anterior, y así hasta *n* − 1); y el símbolo Σ indica sumar esos *n* cierres antes de dividir entre *n*."),
        ("md", "Con velas semanales las medias se siguen calculando sobre cierres diarios y se muestra su valor al final de cada semana. La de 200 necesita 200 sesiones de histórico, por eso se descarga más historia de la que se ve.\n\n**Cruces:** cuando la media de 50 cruza por encima de la de 200 se llama *cruce dorado* (triángulo verde); cuando cruza por debajo, *cruce de la muerte* (triángulo rojo). Como las medias usan datos pasados, los cruces llegan **tarde**: confirman una tendencia que ya ha empezado, no la anticipan, y a menudo dan falsas alarmas.\n\n**Distancia a la media:** cuánto se aleja el precio de cada media."),
        ("tex", r"\text{Distancia} = \left(\frac{P}{\text{MM}_n} - 1\right) \times 100"),
        ("md", "**Dónde:** *P* es el último precio de cierre y *MM n* es el valor de la media móvil (50 o 200) ese mismo día. El × 100 lo expresa en %.\n\nPositivo: el precio está por encima de la media. Es una referencia descriptiva, no una señal de compra o venta."),
    ],
    "estado": [
        ("md", "Clasifica cada sector con dos preguntas:\n\n1. **¿Va mejor que el S&P 500 en el periodo?** (fuerza relativa mayor o igual que 0)\n2. **¿Gana fuerza?** Es su *momentum*: si ha ido mejor que el S&P 500 en el último cuarto del periodo (mínimo 5 sesiones)."),
        ("tex", r"k = \max\left(5, \frac{n}{4}\right)"),
        ("tex", r"\begin{aligned}\text{Momentum} &= r^{k}_{\text{sector}} - r^{k}_{\text{S\&P 500}}\\ r^{k} &= \frac{P_t}{P_{t-k}} - 1\end{aligned}"),
        ("md", "**Dónde:** *n* es el número de sesiones (días de mercado) del periodo elegido y *k*, cuántas sesiones tiene el tramo reciente (mínimo 5). *r k* es lo que ha subido o bajado en ese tramo (en %): *P t* es el cierre del último día (la fecha de análisis) y *P t−k*, el cierre de *k* sesiones antes. El momentum es la diferencia entre el *r k* del sector y el del S&P 500.\n\n- **Liderando:** fuerza relativa ≥ 0 y momentum ≥ 0.\n- **Debilitándose:** fuerza relativa ≥ 0 y momentum < 0.\n- **Mejorando:** fuerza relativa < 0 y momentum ≥ 0.\n- **Rezagados:** fuerza relativa < 0 y momentum < 0.\n\nEs una versión sencilla de los gráficos de rotación sectorial. Describe lo que ha pasado, no predice lo que pasará.\n\nCon **Ver qué pasó después** se añade una tabla que compara el estado de cada sector en la fecha de análisis con su estado al final del horizonte elegido, calculado igual y con el mismo periodo. ▲ indica que ha mejorado (por ejemplo, de Rezagados a Mejorando), ▼ que ha empeorado y = que no ha cambiado."),
    ],
}


INFO["es_mapa"] = [
    ("md", "Cada casilla es un **sector de la Bolsa española** (clasificación de BME) con lo que ha subido o bajado en el periodo elegido. El sector es una **cesta de sus empresas ponderada por capitalización, con ajuste por capital flotante**, como los índices oficiales. Pulsa **▾ Empresas** para ver sus acciones, con su peso dentro del sector y su rendimiento. **Toca el nombre o el porcentaje de un sector para abrir su gráfico.**"),
    ("tex", r"\text{Rendimiento} = \left(\frac{\sum_i S_i P_i^{\text{final}}}{\sum_i S_i P_i^{\text{inicio}}} - 1\right) \times 100"),
    ("md", "**Dónde:** *i* recorre las empresas del sector; *P final* y *P inicio* son sus precios de cierre al final y al inicio del periodo (sin dividendos, igual que el IBEX 35 oficial); *S* es el número efectivo de acciones de cada empresa (ajustado por capital flotante), que fija su peso; y Σ indica sumar todas las empresas del sector. El × 100 lo expresa en %.\n\n**De dónde salen los pesos (aproximados):**\n- **10 mayores:** pesos oficiales de la ficha mensual de Amundi (30/11/2026).\n- **Bancos y energía:** proporciones oficiales de los índices sectoriales de BME (19/12/2025), ajustadas por la evolución de los precios.\n- **El resto (unas 16 empresas, alrededor del 12 % del índice):** estimadas con datos de Yahoo Finance y con un tope: ninguna puede pesar más que la décima mayor (2,49 %).\n\n**Límites:** se usa la composición actual del IBEX también para fechas pasadas, y las empresas marcadas con * tienen el sector por verificar con la clasificación de BME."),
]
INFO["es_fuerza"] = [
    ("md", "Compara cada sector con el mercado español (el IBEX 35). Responde a: ¿va mejor o peor que el conjunto? El porcentaje del IBEX 35 junto al título se colorea con la misma escala que el mapa de calor."),
    ("tex", r"\begin{aligned}\text{Fuerza relativa} &= \text{rendim. del sector}\\ &\quad - \text{rendim. del IBEX 35}\end{aligned}"),
    ("md", "**Dónde:** *rendim. del sector* es lo que ha subido o bajado la cesta de empresas del sector en el periodo (en %) y *rendim. del IBEX 35*, lo que ha hecho el índice, sin dividendos (en %). Se expresa en **puntos porcentuales (pp)**.\n\nPositivo (verde): va mejor que el mercado. Negativo (rojo): va peor."),
]
INFO["es_grafico"] = [
    ("md", "El gráfico muestra la **cesta del sector**: todas sus empresas, ponderadas por capitalización, con **base 100** al inicio de la ventana. No hay velas porque un sector no tiene máximo ni mínimo propios: se calcula con precios de cierre. Si una empresa aún no cotizaba al inicio de la ventana, no entra en la cesta.\n\n**Cruces:** cuando la media de 50 cruza por encima de la de 200 se llama *cruce dorado* (triángulo verde); cuando cruza por debajo, *cruce de la muerte* (triángulo rojo). Como las medias usan datos pasados, los cruces llegan **tarde**: confirman una tendencia que ya ha empezado, no la anticipan, y a menudo dan falsas alarmas."),
] + [
    (k, t.replace("último precio de cierre", "último valor de la cesta"))
    for k, t in INFO["grafico"]
    if k == "tex" or t.startswith("**Dónde:**") or t.startswith("Las **medias")
]
INFO["es_empresas"] = [
    ("md", "Un gráfico de velas por cada empresa del sector, ordenadas por peso, con las medias de 50 y 200 sesiones (calculadas sobre cierres diarios, sin ajustar por dividendos) y sus cruces. Sobre cada gráfico aparece el peso aproximado de la empresa en el sector y en el IBEX 35 en la fecha de análisis, y lo que ha subido o bajado en la ventana. Si no recuerdas cómo se lee una vela o una media móvil, mira el botón ⓘ del gráfico de la cesta."),
]
INFO["es_estado"] = [
    (k, t.replace(r"S\&P 500", "IBEX 35").replace("S&P 500", "IBEX 35").split("\n\nCon **Ver")[0])
    for k, t in INFO["estado"]
]


INFO["macro"] = INFO["macro"] + [
    ("md", "**Materias primas (petróleo, cobre y oro):** en el ciclo económico ideal de StockCharts (basado en el trabajo de Martin Pring), las materias primas giran al alza cuando la economía se recupera, siguen fuertes en plena expansión, tocan techo *después* que la bolsa y caen cuando la economía se deteriora. Por eso se miran junto a las acciones y los bonos: ayudan a situar el momento del ciclo. El **petróleo** (WTI, el de referencia en EE. UU.) y el **cobre** se usan a menudo como termómetros de la demanda industrial, y el **oro** como refugio. Aquí se muestra su precio y cuánto ha cambiado en el periodo, coloreado como el mapa de calor (verde si sube, rojo si baja). El color solo indica la dirección: que suban o bajen no es bueno ni malo por sí mismo, depende de si eres productor o consumidor."),
    ("tex", r"\text{Cambio} = \left(\frac{P_{\text{final}}}{P_{\text{inicio}}} - 1\right) \times 100"),
    ("md", "**Dónde:** *P final* es el último precio disponible y *P inicio*, el precio al comenzar el periodo elegido. El × 100 lo expresa en %. El nivel *Sube* o *Baja* aparece si el cambio supera un cuarto del umbral de color del periodo; si no, *Sin cambio claro*.\n\n**Fuentes:** [StockCharts: Sector Rotation Analysis](https://chartschool.stockcharts.com/table-of-contents/market-analysis/sector-rotation-analysis) (el ciclo y el papel de las materias primas) y, para profundizar, el libro *Trading with Intermarket Analysis* de John Murphy, que la propia página recomienda. Datos: Yahoo Finance (futuros CL=F, HG=F y GC=F)."),
]
INFO["perf"] = [
    ("md", "**Qué es:** una línea por sector, todas empezando en 0 % el primer día del periodo, que muestra cuánto ha subido o bajado cada una desde entonces. El mapa de calor es una foto del resultado final; este gráfico enseña el recorrido.\n\n**Para qué sirve:** en la rotación sectorial lo importante es *cuándo* un sector empieza a liderar o a quedarse atrás. En las líneas se ve el momento en que una adelanta a otra y si el mercado se apoya en unos sectores u otros (por ejemplo, tecnología y consumo discrecional al inicio de una subida, o materiales y energía cerca de un techo, según el modelo de StockCharts).\n\n**Destacados / Todos:** *Destacados* pinta los 3 mejores en verde y los 3 peores en rojo y deja el resto en gris, para que se lea bien en el móvil; *Todos* dibuja todos los sectores con colores distintos. La línea discontinua gris es el índice de referencia. Bajo el título, la leyenda ordena los sectores de mejor a peor."),
    ("tex", r"r_i(t) = \left(\frac{P_i(t)}{P_i(\text{inicio})} - 1\right) \times 100"),
    ("md", "**Dónde:** *r i (t)* es el rendimiento acumulado del sector *i* el día *t* (en %); *P i (t)* es el precio de cierre de su ETF ese día; y *P i (inicio)* es el cierre en la fecha de inicio del periodo, el mismo que usa el mapa de calor. Por eso todas las líneas empiezan en 0 %. Con «ver qué pasó después», el tramo posterior a la fecha de análisis va con línea de puntos y más tenue.\n\n**Fuente de la idea:** el *PerfChart* de StockCharts, que se usa para comparar el rendimiento relativo de los sectores en techos y suelos del mercado ([StockCharts: Sector Rotation Analysis](https://chartschool.stockcharts.com/table-of-contents/market-analysis/sector-rotation-analysis)). Datos: ETFs sectoriales SPDR vía Yahoo Finance."),
]
INFO["es_perf"] = [
    (k, t.replace("su ETF", "la cesta del sector").replace("ETFs sectoriales SPDR vía Yahoo Finance", "precios de las empresas del IBEX 35 vía Yahoo Finance, ponderadas como se explica en el mapa de calor")
     .replace("de cada sector", "de cada sector"))
    for k, t in INFO["perf"]
]


def sec(title: str, right: str = "", info_key: str = "plain", chip: str = ""):
    """Título de bloque con un botón ⓘ que abre la explicación."""
    with st.container(key=f"hdr_{info_key}"):
        left, btn = st.columns([6, 1])
        left.markdown(f"<div class='sec'><span class='t'>{title}</span><span class='r'>{right}</span>{chip}</div>",
                      unsafe_allow_html=True)
        if info_key in INFO:
            with btn.popover("ⓘ"):
                for kind, text in INFO[info_key]:
                    (st.latex if kind == "tex" else st.markdown)(text)


def card(label: str, value: str, change: str, after: str = "", bg: str = "", lvl: str = "") -> str:
    extra = f"<div class='a'>{after}</div>" if after else ""
    lv = f"<div class='lv'>{lvl}</div>" if lvl else ""
    style = f" style='background:{bg}'" if bg else ""
    return (f"<div class='card'{style}><div class='l'>{label}</div>"
            f"<div class='v'>{value}</div>{lv}<div class='c'>{change}</div>{extra}</div>")


def grid(items: list[str], cls: str = "") -> str:
    return f"<div class='grid {cls}'>" + "".join(items) + "</div>"


def sparkline_uri(vals, ref_vals, lo, hi, color, cut=None) -> str:
    """Minigráfica de línea como imagen SVG (data URI).

    vals / ref_vals: rendimiento acumulado (%) por sesión, empezando en 0 (sector y S&P 500).
    lo, hi: límites verticales comunes a todas las gráficas. cut: índice donde empieza lo posterior
    a la fecha de análisis (se dibuja más tenue, con una línea vertical).
    """
    n = len(vals)
    W, H = 100.0, 40.0
    span = (hi - lo) or 1.0
    den = max(n - 1, 1)

    def pt(i, v):
        return f"{i / den * W:.1f},{H - (v - lo) / span * H:.1f}"

    def line(seq, idxs, stroke, width, opacity=1.0):
        pts = " ".join(pt(i, seq[i]) for i in idxs)
        return (f"<polyline points='{pts}' fill='none' stroke='{stroke}' stroke-width='{width}' "
                f"stroke-opacity='{opacity}' stroke-linejoin='round' stroke-linecap='round' "
                "vector-effect='non-scaling-stroke'/>")

    y0 = H - (0 - lo) / span * H
    body = (f"<line x1='0' y1='{y0:.1f}' x2='{W:.0f}' y2='{y0:.1f}' stroke='#808080' stroke-opacity='.55' "
            "stroke-width='1' stroke-dasharray='3 3' vector-effect='non-scaling-stroke'/>")
    body += line(ref_vals, range(n), "#808080", 1, 0.8)  # S&P 500 como referencia
    end = n if cut is None else cut + 1
    body += line(vals, range(end), color, 1.8)
    if cut is not None and cut + 1 < n:
        body += line(vals, range(cut, n), color, 1.8, 0.45)
        xc = cut / den * W
        body += (f"<line x1='{xc:.1f}' y1='0' x2='{xc:.1f}' y2='{H:.0f}' stroke='#808080' stroke-opacity='.6' "
                 "stroke-width='1' stroke-dasharray='2 2' vector-effect='non-scaling-stroke'/>")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W:.0f} {H:.0f}' "
           f"preserveAspectRatio='none'>{body}</svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()


PERF_PALETTE = ["#378ADD", "#EF9F27", "#8E6BD8", "#17A2A2", "#D4537E", "#7A8B2F",
                "#C77D2E", "#4F6FA3", "#B04A8F", "#2E9E6A", "#B8860B"]
TOP_SHADES, BOTTOM_SHADES = ["#2E7D1E", "#639922", "#8BC34A"], ["#8E1B1B", "#C23B3A", "#E57373"]


def perf_fig(cum, names, bench, mode, mobile, cut=None):
    """Rendimiento acumulado (%) de varias series desde 0.

    cum: DataFrame (índice = fechas, columnas = claves, valores = % acumulado). names: clave -> nombre.
    mode: 'Destacados' (3 mejores en verde, 3 peores en rojo, el resto en gris) o 'Todos'.
    cut: posición donde empieza lo posterior a la fecha de análisis (más tenue y de puntos).
    Devuelve (figura, leyenda HTML ordenada de mejor a peor).
    """
    keys = [c for c in cum.columns if c != bench]
    at = cum.iloc[cut] if cut is not None else cum.iloc[-1]
    ranked = sorted(keys, key=lambda k: at[k], reverse=True)
    colors = {}
    if mode == "Todos":
        for i, k in enumerate(ranked):
            colors[k] = PERF_PALETTE[i % len(PERF_PALETTE)]
    else:
        top = ranked[:3]
        bottom = [k for k in ranked[::-1][:3] if k not in top]
        for i, k in enumerate(top):
            colors[k] = TOP_SHADES[i]
        for i, k in enumerate(bottom):
            colors[k] = BOTTOM_SHADES[i]
        for k in ranked:
            colors.setdefault(k, "#9AA0A6")
    fig = go.Figure()

    def add_line(k, color, width, dash=None):
        before = cum[k] if cut is None else cum[k].iloc[:cut + 1]
        fig.add_trace(go.Scatter(x=before.index, y=before, mode="lines", name=names.get(k, k),
                                 line=dict(color=color, width=width, dash=dash), hovertemplate="%{y:.1f}%"))
        if cut is not None:
            post = cum[k].iloc[cut:]
            fig.add_trace(go.Scatter(x=post.index, y=post, mode="lines", showlegend=False, hoverinfo="skip",
                                     opacity=0.45, line=dict(color=color, width=width, dash="dot")))

    for k in ranked:  # primero los grises, para que los destacados queden por encima
        if colors[k] == "#9AA0A6":
            add_line(k, colors[k], 1.2)
    for k in ranked:
        if colors[k] != "#9AA0A6":
            add_line(k, colors[k], 2.2)
    if bench in cum.columns:
        add_line(bench, "#808080", 2.0, "dash")
    fig.add_shape(type="line", xref="paper", x0=0, x1=1, y0=0, y1=0,
                  line=dict(color="rgba(128,128,128,.5)", width=1, dash="dash"))
    if cut is not None:
        xc = cum.index[cut]
        fig.add_shape(type="line", x0=xc, x1=xc, xref="x", y0=0, y1=1, yref="paper",
                      line=dict(color="rgba(128,128,128,.8)", width=1, dash="dash"))
    fig.update_layout(height=440 if mobile else 520, margin=dict(l=6, r=6, t=8, b=6), showlegend=False,
                      hovermode="x unified", xaxis_rangeslider_visible=False, dragmode=False if mobile else "pan")
    fig.update_xaxes(automargin=True, fixedrange=mobile)
    fig.update_yaxes(automargin=True, side="right", fixedrange=True, ticksuffix="%", tickformat=".0f")
    items = "".join(
        f"<span><i style='background:{colors[k]}'></i>{names.get(k, k)} {fmt(at[k])}%</span>" for k in ranked
    )
    if bench in cum.columns:
        items += f"<span><i style='background:#808080'></i>{names.get(bench, bench)} {fmt(at[bench])}%</span>"
    return fig, f"<div class='lg2'>{items}</div>"


STATE_RANK = {"Rezagados": 0, "Mejorando": 1, "Debilitándose": 2, "Liderando": 3}


def sector_states(px: pd.DataFrame, period: str, keys=None, bench=None) -> dict:
    """Estado de cada sector como si se mirara el panel en el último día de `px`.

    Fuerza relativa del periodo (>= 0: mejor que el S&P 500) y momentum: si el sector ha ido
    mejor que el S&P 500 en el último cuarto del periodo (mín. 5 sesiones).
    """
    last = px.index[-1]
    ref = ref_date(last, period)
    r = (px.iloc[-1] / value_at(px, ref) - 1) * 100
    k = max(5, len(px.loc[ref:]) // 4)
    keys, bench = keys or TICKERS, bench or BENCH
    w = px[list(keys) + [bench]].iloc[-(k + 1):]
    rec = (w.iloc[-1] / w.iloc[0] - 1) * 100
    out = {}
    for t in keys:
        gaining = rec[t] - rec[bench] >= 0
        if r[t] - r[bench] >= 0:
            out[t] = "Liderando" if gaining else "Debilitándose"
        else:
            out[t] = "Mejorando" if gaining else "Rezagados"
    return out


# ---------------------------------------------------------------- panel
@st.fragment(run_every=1800)  # se refresca solo cada 30 minutos
def dashboard():
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    today = now.date()
    try:
        full = load_prices()
    except Exception as e:
        st.error(f"No se pudieron descargar los precios: {e}")
        return

    qp_period = st.query_params.get("p")
    sec("Periodo y fecha de análisis", "por defecto, hoy", "fecha")
    c1, c2 = st.columns([3, 2])
    with c1:
        period = st.segmented_control(
            "Periodo", PERIODS, default=qp_period if qp_period in PERIODS else "3M", key="periodo"
        ) or "3M"
    with c2:
        asof = pick_date("Fecha de análisis", full.index[0].date() + timedelta(days=366), today, "fecha")
    # todo el panel se calcula solo con datos hasta la fecha elegida
    prices = full.loc[:pd.Timestamp(asof)]
    live = prices.index[-1] == full.index[-1]
    last = prices.index[-1]
    horizon = "Oculto"
    if not live:
        horizon = horizon_picker(last, full.index[-1], "horizonte")
    fut_end = after_end(last, horizon, full.index[-1])
    after = fut_end is not None
    after_lbl = "hasta hoy" if horizon == "Hasta hoy" else horizon
    ref = ref_date(last, period)
    ret = (prices.iloc[-1] / value_at(prices, ref) - 1) * 100
    if ret[TICKERS + [BENCH]].isna().any():
        st.error("Faltan datos de precios para este periodo. Inténtalo de nuevo en unos minutos.")
        return
    spy = ret[BENCH]
    sat = SATURATION[period]
    if live:
        st.caption(
            f"Último dato de mercado: {last:%d/%m/%Y} · consultado a las {now:%H:%M}. "
            "Precios con posible retraso de unos 15 min."
        )
    else:
        extra = ""
        if after:
            fut_spy = (value_at(full, fut_end)[BENCH] / prices[BENCH].iloc[-1] - 1) * 100
            extra = f" Hasta el {fut_end:%d/%m/%Y}, el S&P 500 ha hecho {fmt(fut_spy)}%."
        st.info(f"Estás viendo el panel tal como estaba el {last:%d/%m/%Y} "
                f"(último cierre disponible hasta la fecha elegida), no la situación actual.{extra}")

    # --- contexto macro
    sec("Contexto macro", "cambio en el periodo", "macro")
    cards = []

    def aft(value_txt: str, delta_txt: str) -> str:
        """Línea 'Después' de cada tarjeta (solo con un horizonte elegido)."""
        return f"Después ({after_lbl}): {value_txt} ({delta_txt} desde la fecha)" if after else ""

    if "^VIX" in prices:
        vix = prices["^VIX"].dropna()
        vix_f = full["^VIX"].dropna().loc[:fut_end].iloc[-1] if after else None
        lvl, bg = macro_level("vix", vix.iloc[-1])
        cards.append(card("VIX (miedo)", fmt(vix.iloc[-1], 1, False),
                          f"{fmt(vix.iloc[-1] - vix.asof(ref))} pts",
                          aft(fmt(vix_f, 1, False), f"{fmt(vix_f - vix.iloc[-1])} pts") if after else "",
                          bg, lvl))
    key = fred_key()
    if key:
        try:
            y10_all, curve_all = fred("DGS10", key), fred("T10Y2Y", key)
            cpi_all = fred("CPIAUCSL", key)
            y10, curve = y10_all.loc[:last], curve_all.loc[:last]
            cpi = cpi_all.loc[:last - pd.Timedelta(days=45)]  # retraso de publicación del IPC
            yoy = ((cpi / cpi.shift(12) - 1) * 100).dropna()
            real = y10.iloc[-1] - yoy.iloc[-1]  # rentabilidad real aproximada
            real_ref = y10.asof(ref) - yoy.asof(ref)
            y10_f = curve_f = yoy_f = real_f = None
            if after:
                y10_f = y10_all.loc[:fut_end].iloc[-1]
                curve_f = curve_all.loc[:fut_end].iloc[-1]
                cpi_f = cpi_all.loc[:fut_end - pd.Timedelta(days=45)]
                yoy_f = ((cpi_f / cpi_f.shift(12) - 1) * 100).dropna().iloc[-1]
                real_f = y10_f - yoy_f
            lb, bb = macro_level("bono", y10.iloc[-1])
            lr, br = macro_level("real", real)
            lc, bc = macro_level("curva", curve.iloc[-1])
            li, bi = macro_level("infl", yoy.iloc[-1])
            cards += [
                card("Bono 10 años", f"{fmt(y10.iloc[-1], 2, False)}%",
                     f"{fmt(y10.iloc[-1] - y10.asof(ref), 2)} pp",
                     aft(f"{fmt(y10_f, 2, False)}%", f"{fmt(y10_f - y10.iloc[-1], 2)} pp") if after else "",
                     bb, lb),
                card("Bono real (aprox.)", f"{fmt(real, 2, False)}%",
                     f"{fmt(real - real_ref, 2)} pp",
                     aft(f"{fmt(real_f, 2, False)}%", f"{fmt(real_f - real, 2)} pp") if after else "",
                     br, lr),
                card("Curva 10a-2a", fmt(curve.iloc[-1], 2),
                     f"{fmt(curve.iloc[-1] - curve.asof(ref), 2)} pp",
                     aft(fmt(curve_f, 2), f"{fmt(curve_f - curve.iloc[-1], 2)} pp") if after else "",
                     bc, lc),
                card("Inflación anual", f"{fmt(yoy.iloc[-1], 1, False)}%",
                     f"{fmt(yoy.iloc[-1] - yoy.asof(ref), 1)} pp",
                     aft(f"{fmt(yoy_f, 1, False)}%", f"{fmt(yoy_f - yoy.iloc[-1], 1)} pp") if after else "",
                     bi, li),
            ]
        except Exception as e:
            st.warning(f"No se pudieron cargar los datos de FRED: {e}")
    else:
        st.info("Añade tu clave FRED_API_KEY para ver tipos, curva e inflación.")
    if "XLY" in prices and "XLP" in prices:
        px_ref = value_at(prices, ref)
        r_now = prices["XLY"].iloc[-1] / prices["XLP"].iloc[-1]
        r_ref = px_ref["XLY"] / px_ref["XLP"]
        r_f = full["XLY"].loc[:fut_end].iloc[-1] / full["XLP"].loc[:fut_end].iloc[-1] if after else None
        r_chg = (r_now / r_ref - 1) * 100
        r_sat = RATIO_SAT[period]
        r_lvl = ("Más apetito por riesgo" if r_chg >= r_sat / 4
                 else "Más cautela" if r_chg <= -r_sat / 4 else "Sin cambio claro")
        cards.append(card("Discrecional / básico", fmt(r_now, 2, False), f"{fmt(r_chg)}%",
                          aft(fmt(r_f, 2, False), f"{fmt((r_f / r_now - 1) * 100)}%") if after else "",
                          tile_color(r_chg, r_sat), r_lvl))
    for tk, lbl in (("CL=F", "Petróleo (WTI, USD/barril)"), ("HG=F", "Cobre (USD/libra)"), ("GC=F", "Oro (USD/onza)")):
        if tk not in prices or prices[tk].dropna().empty:
            continue
        c_now = float(prices[tk].dropna().iloc[-1])
        c_ref = value_at(prices, ref)[tk]
        if pd.isna(c_ref) or not c_ref:
            continue
        c_chg = (c_now / c_ref - 1) * 100
        c_f = float(full[tk].dropna().loc[:fut_end].iloc[-1]) if after else None
        c_lvl = "Sube" if c_chg >= sat / 4 else "Baja" if c_chg <= -sat / 4 else "Sin cambio claro"
        cards.append(card(lbl, fmt(c_now, 2, False), f"{fmt(c_chg)}% en el periodo",
                          aft(fmt(c_f, 2, False), f"{fmt((c_f / c_now - 1) * 100)}%") if after else "",
                          tile_color(c_chg, sat), c_lvl))
    st.markdown(grid(cards, "cards macro"), unsafe_allow_html=True)
    st.markdown(
        "<div class='note'>Color según el nivel: verde normal o tranquilo, ámbar elevado, rojo alto o tensión, "
        "azul muy bajo. Indica el nivel, no si es bueno o malo para ti. Las escalas están en el botón ⓘ.</div>",
        unsafe_allow_html=True,
    )

    # --- mapa de calor (cada casilla enlaza al gráfico del sector)
    sec("Mapa de calor por sector", "toca un sector para ver su gráfico", "mapa")
    order = sorted(TICKERS, key=lambda t: ret[t], reverse=True)
    info = {s[0]: s for s in SECTORS}
    dpar = "" if live else f"&amp;d={asof.isoformat()}"
    fut = (value_at(full, fut_end) / prices.iloc[-1] - 1) * 100 if after else None
    after_lbl = "hasta hoy" if horizon == "Hasta hoy" else horizon
    trends = st.toggle("Ver tendencias (gráficas pequeñas)", value=False, key="tendencias")

    def href(t: str) -> str:
        return f"?sector={t}&amp;p={period}{dpar}"

    def after_txt(t: str) -> str:
        return f"<div class='af'>Después ({after_lbl}): {fmt(fut[t])}%</div>" if after else ""

    if not trends:
        tiles = [
            f"<a class='tile' href='{href(t)}' target='_self' "
            f"style='background:{tile_color(ret[t], sat)}'>"
            f"<div class='n'>{info[t][1]}</div><div class='en'>{EN[t]}</div><div class='d'>{info[t][2]}</div>"
            f"<div class='bt'><span class='gp'>{GROUP_SHORT[info[t][3]]}</span><span class='v'>{fmt(ret[t])}%</span></div>"
            + after_txt(t)
            + "</a>"
            for t in order
        ]
        st.markdown(grid(tiles, "tiles"), unsafe_allow_html=True)
        swatches = "".join(
            f"<i style='background:{tile_color(v, sat)}'></i>"
            for v in (-sat, -sat / 2, 0, sat / 2, sat)
        )
        st.markdown(
            f"<div class='legend'><span>-{sat}%</span>{swatches}<span>+{sat}%</span>"
            f"<span style='width:100%'>Color máximo a partir de ±{sat}% en este periodo</span></div>",
            unsafe_allow_html=True,
        )
    else:
        # rendimiento acumulado desde el inicio del periodo (empieza en 0 %), por sesión
        cols = TICKERS + [BENCH]
        base = value_at(prices, ref)
        hist = (prices[cols].loc[ref:] / base - 1) * 100
        series = {c: hist[c].tolist() for c in cols}
        if hist.index[0] > ref:  # el periodo empieza en un día sin mercado: la línea parte de 0
            series = {c: [0.0] + v for c, v in series.items()}
        n_hist = len(series[BENCH])
        cut = None
        if after:
            post = (full[cols].loc[last + pd.Timedelta(days=1):fut_end] / base - 1) * 100
            if len(post):
                series = {c: v + post[c].tolist() for c, v in series.items()}
                cut = n_hist - 1
        same_scale = st.toggle("Misma escala para todos", value=False, key="misma_escala")
        flat = [x for v in series.values() for x in v]
        g_lo, g_hi = min(0.0, min(flat)), max(0.0, max(flat))

        def limits(t: str):
            if same_scale:
                lo_, hi_ = g_lo, g_hi
            else:  # escala propia: sector + S&P 500 (la línea parte de 0, así que el 0 siempre entra)
                vs = series[t] + series[BENCH]
                lo_, hi_ = min(vs), max(vs)
            pad = (hi_ - lo_) * 0.1 or 1.0
            return lo_ - pad, hi_ + pad

        tiles = []
        for t in order:
            col = GREEN_HEX if ret[t] >= 0 else RED_HEX
            lo, hi = limits(t)
            uri = sparkline_uri(series[t], series[BENCH], lo, hi, col, cut)
            tiles.append(
                f"<a class='tile' href='{href(t)}' target='_self' style='background:rgba(128,128,128,.12)'>"
                f"<div class='n'>{info[t][1]}</div><div class='en'>{EN[t]}</div>"
                f"<img class='spark' src='{uri}' alt='Tendencia de {info[t][1]}'/>"
                f"<div class='bt'><span class='gp'>{GROUP_SHORT[info[t][3]]}</span>"
                f"<span class='v' style='color:{col}'>{fmt(ret[t])}%</span></div>{after_txt(t)}</a>"
            )
        st.markdown(grid(tiles, "tiles"), unsafe_allow_html=True)
        tenue = " Tramo tenue: lo ocurrido después de la fecha de análisis." if cut is not None else ""
        escala = ("Todas comparten la misma escala vertical." if same_scale else
                  "Cada gráfica tiene su propia escala vertical: compara la forma y mira el porcentaje para la magnitud.")
        st.markdown(
            "<div class='legend'><span style='width:100%'>Cada línea muestra lo que ha subido o bajado el sector "
            "desde el inicio del periodo (empieza en 0 %, línea discontinua). Línea gris: S&amp;P 500. "
            f"{escala}{tenue}</span></div>",
            unsafe_allow_html=True,
        )

    # --- rendimiento acumulado de todos los sectores (PerfChart de StockCharts)
    sec("Rendimiento acumulado por sector", "todos desde 0 % al inicio del periodo", "perf")
    perf_mode = st.segmented_control("Líneas", ["Destacados", "Todos"], default="Destacados",
                                     key="perf_modo", label_visibility="collapsed") or "Destacados"
    cols_p = TICKERS + [BENCH]
    p_base = value_at(prices, ref)
    p_hist = (prices[cols_p].loc[ref:] / p_base - 1) * 100
    if p_hist.index[0] > ref:
        p_hist = pd.concat([pd.DataFrame([[0.0] * len(cols_p)], index=[ref], columns=cols_p), p_hist])
    p_cut = None
    if after:
        p_post = (full[cols_p].loc[last + pd.Timedelta(days=1):fut_end] / p_base - 1) * 100
        if len(p_post):
            p_cut = len(p_hist) - 1
            p_hist = pd.concat([p_hist, p_post])
    fig_p, legend_p = perf_fig(p_hist, {**NAME, BENCH: "S&P 500"}, BENCH, perf_mode, is_mobile(), p_cut)
    st.markdown(legend_p, unsafe_allow_html=True)
    st.plotly_chart(fig_p, config=es_plot_config(is_mobile(), False), key="perf_us")

    rel = {t: ret[t] - spy for t in TICKERS}
    # en pantallas grandes: fuerza relativa a la izquierda, ciclo y estados a la derecha;
    # en el móvil Streamlit apila las dos columnas
    left, right = st.columns([3, 2], gap="large")

    with left:
        sec("Fuerza relativa frente al S&amp;P 500", "", "fuerza",
            chip=f"<span class='chip' style='background:{tile_color(spy, sat)}'>S&amp;P 500: {fmt(spy)}%</span>")
        mx = max(abs(v) for v in rel.values()) or 1
        rows = ""
        for t in sorted(TICKERS, key=rel.get, reverse=True):
            v = rel[t]
            c = GREEN_HEX if v >= 0 else RED_HEX
            bar = f"<div class='bar' style='width:{abs(v) / mx * 100:.0f}%;background:{c}'></div>"
            rows += (
                f"<div class='row'><div class='n'>{NAME[t]}</div><div class='track'>"
                f"<div class='half l'>{bar if v < 0 else ''}</div>"
                f"<div class='half'>{bar if v >= 0 else ''}</div></div>"
                f"<div class='val' style='color:{c}'>{fmt(v)} pp</div></div>"
            )
        st.markdown(rows + "<div class='note'>Diferencia con el S&amp;P 500 en puntos porcentuales (pp)</div>",
                    unsafe_allow_html=True)

    with right:
        sec("Vista de ciclo", "", "ciclo")
        ci = ret[[s[0] for s in SECTORS if s[3] == "ciclico"]].mean()
        de = ret[[s[0] for s in SECTORS if s[3] == "defensivo"]].mean()
        col = lambda v: GREEN_HEX if v >= 0 else RED_HEX  # noqa: E731
        st.markdown(grid([
            f"<div class='card'><div class='l'>Cíclicos</div><div class='v' style='color:{col(ci)}'>{fmt(ci)}%</div>"
            "<div class='c'>Tecnología, discrecional, finanzas, industria, materiales, energía</div></div>",
            f"<div class='card'><div class='l'>Defensivos</div><div class='v' style='color:{col(de)}'>{fmt(de)}%</div>"
            "<div class='c'>Básico, salud, servicios públicos</div></div>",
        ]), unsafe_allow_html=True)
        if ci >= de:
            bg, fg, txt = "rgba(99,153,34,.2)", GREEN_HEX, "Modo confianza: los cíclicos van por delante"
        else:
            bg, fg, txt = "rgba(226,75,74,.2)", RED_HEX, "Modo cautela: los defensivos van por delante"
        st.markdown(f"<div class='banner' style='background:{bg};color:{fg}'>{txt}</div>",
                    unsafe_allow_html=True)

        # Fuerza relativa del periodo (>= 0: mejor que el S&P 500) y momentum: si el sector
        # ha ido mejor que el S&P 500 en el último cuarto del periodo (mín. 5 sesiones).
        sec("Estado de cada sector en el ciclo", "", "estado")
        st_now = sector_states(prices, period)
        states = {"Liderando": [], "Debilitándose": [], "Mejorando": [], "Rezagados": []}
        for t in sorted(TICKERS, key=rel.get, reverse=True):
            states[st_now[t]].append(NAME[t])
        desc = {"Liderando": "Fuertes y acelerando", "Debilitándose": "Fuertes, pero frenan",
                "Mejorando": "Flojos, pero recuperan", "Rezagados": "Débiles y sin impulso"}
        boxes = [
            f"<div class='ph'><div class='t'>{s}</div><div class='s'>{desc[s]}</div>"
            + ("".join(f"<p>{x}</p>" for x in names) or "<p style='opacity:.5'>Ninguno</p>")
            + "</div>"
            for s, names in states.items()
        ]
        st.markdown(grid(boxes), unsafe_allow_html=True)
        if after:
            # mismo cálculo, pero como si se mirara el panel al final del horizonte elegido
            st_after = sector_states(full.loc[:fut_end], period)
            body = ""
            for t in sorted(TICKERS, key=rel.get, reverse=True):
                a, b = STATE_RANK[st_now[t]], STATE_RANK[st_after[t]]
                if b > a:
                    mark = f"<span style='color:{GREEN_HEX}'>▲</span>"
                elif b < a:
                    mark = f"<span style='color:{RED_HEX}'>▼</span>"
                else:
                    mark = "<span style='opacity:.5'>=</span>"
                body += f"<tr><td>{NAME[t]}</td><td>{st_now[t]}</td><td>{st_after[t]} {mark}</td></tr>"
            st.markdown(
                "<div class='note' style='font-size:.8rem;opacity:.85;margin-top:10px'>Cómo cambió el estado: "
                f"en la fecha de análisis y el {fut_end:%d/%m/%Y} ({after_lbl}), con el mismo periodo.</div>"
                f"<table class='chg'><tr><th>Sector</th><th>En la fecha</th><th>Después ({after_lbl})</th></tr>"
                f"{body}</table>",
                unsafe_allow_html=True,
            )
        lectura = ("los cíclicos van por delante de los defensivos, algo típico de una fase de expansión."
                   if ci >= de else
                   "los defensivos van por delante de los cíclicos, algo típico de una fase de cautela.")
        st.markdown(f"<div class='note' style='font-size:.8rem;opacity:.8'>Lectura: {lectura}</div>",
                    unsafe_allow_html=True)

    st.markdown(
        "<div class='note' style='text-align:center;margin-top:18px'>"
        "Herramienta de seguimiento y aprendizaje. No es asesoramiento financiero.</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- detalle de un sector
WINDOWS = {
    "6M": pd.DateOffset(months=6),
    "1A": pd.DateOffset(years=1),
    "2A": pd.DateOffset(years=2),
    "3A": pd.DateOffset(years=3),
}
GROUP_TXT = {"ciclico": "Cíclico", "defensivo": "Defensivo", "otro": "Fuera de cíclicos y defensivos"}

# Fichas de cada ETF en Investing.com (en el móvil abren la app si está instalada)
INVESTING = {
    "XLK": "https://es.investing.com/etfs/spdr-select-sector---technology",
    "XLC": "https://es.investing.com/etfs/communication-services-select-spdr",
    "XLY": "https://es.investing.com/etfs/spdr-consumer-discr.-select-sector",
    "XLF": "https://es.investing.com/etfs/financial-select-sector-spdr-fund",
    "XLI": "https://es.investing.com/etfs/industrial-sector-spdr-trust",
    "XLB": "https://es.investing.com/etfs/spdr-materials-select-sector-etf",
    "XLRE": "https://es.investing.com/etfs/real-estate-select-sector-spdr",
    "XLV": "https://es.investing.com/etfs/spdr---health-care",
    "XLP": "https://es.investing.com/etfs/spdr---consumer-staples",
    "XLU": "https://es.investing.com/etfs/spdr-select-sector---utilities",
    "XLE": "https://es.investing.com/etfs/spdr-energy-select-sector-fund",
}


@st.cache_data(ttl=1800, show_spinner="Descargando el histórico…")
def load_ohlc(ticker: str) -> pd.DataFrame:
    # 10 años: permite estudiar fechas pasadas y calentar la media de 200 sesiones
    df = yf.download(ticker, period="10y", auto_adjust=True, progress=False)
    if df is None or df.empty:
        raise ValueError(f"Yahoo Finance no devolvió datos de {ticker}. Inténtalo de nuevo en unos minutos.")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def detail(ticker: str):
    _, name, desc, group = next(s for s in SECTORS if s[0] == ticker)
    mobile = is_mobile()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    if st.button("← Volver al panel"):
        back_period = st.query_params.get("p")
        chosen = st.session_state.get("fecha_g")
        st.query_params.clear()
        if back_period in PERIODS:
            st.query_params["p"] = back_period
        if isinstance(chosen, date) and chosen < today:
            st.query_params["d"] = chosen.isoformat()
        st.rerun()

    st.markdown(f"### {name}")
    st.caption(f"{EN[ticker]} · ETF {ticker} · {desc} · {GROUP_TXT[group]}")
    try:
        full = load_ohlc(ticker)
    except Exception as e:
        st.error(f"No se pudo descargar el gráfico: {e}")
        return

    default_candles = "Semanales" if mobile else "Diarias"  # menos velas = más legible en pantalla estrecha
    c1, c2 = st.columns(2)
    window = c1.segmented_control("Ventana de tiempo", list(WINDOWS), default="1A", key="ventana") or "1A"
    candles = c2.segmented_control("Tipo de vela", ["Diarias", "Semanales"], default=default_candles,
                                   key="velas") or default_candles
    sec("Fecha de análisis", "por defecto, hoy", "fecha")
    c3, c4 = st.columns(2)
    with c3:
        asof = pick_date("Fecha de análisis", full.index[0].date() + timedelta(days=366), today, "fecha_g")
    end = full.loc[:pd.Timestamp(asof)].index[-1]  # último cierre disponible hasta esa fecha
    live = end == full.index[-1]
    horizon = "Oculto"
    with c4:
        if not live:
            horizon = horizon_picker(end, full.index[-1], "horizonte_g")
    fut_end = after_end(end, horizon, full.index[-1])
    after = fut_end is not None
    if not live:
        st.info(f"Estás viendo el gráfico hasta el {end:%d/%m/%Y}, no la situación actual.")
    touch = True
    if mobile:
        touch = st.toggle(
            "Ver precios al tocar el gráfico", value=False, key="tocar",
            help="Desactivado, el gráfico no bloquea el scroll de la página. Si lo activas, tocar una vela "
                 "muestra sus precios, pero en algunos móviles puede impedir hacer scroll sobre el gráfico.",
        )

    # las medias solo usan datos anteriores a cada punto, así que calcularlas sobre todo el histórico
    # da el mismo valor que tendrían en esa fecha
    close = full["Close"]
    ma50, ma200 = close.rolling(50).mean(), close.rolling(200).mean()
    start = end - WINDOWS[window]
    last_vis = fut_end if after else end

    before = full.loc[start:end]
    post = full.iloc[0:0]
    if after:
        boundary = end
        if candles == "Semanales" and end.weekday() != 4:
            boundary = end + pd.offsets.Week(weekday=4)  # las velas semanales se cierran el viernes
        post = full.loc[boundary + pd.Timedelta(days=1):fut_end]
    ma50v, ma200v = ma50.loc[start:last_vis], ma200.loc[start:last_vis]
    if candles == "Semanales":
        agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
        before = before.resample("W-FRI").agg(agg).dropna()
        if len(post):
            post = post.resample("W-FRI").agg(agg).dropna()
        ma50v, ma200v = ma50v.resample("W-FRI").last(), ma200v.resample("W-FRI").last()
    idx = before.index.append(post.index)
    ma50v, ma200v = ma50v.reindex(idx), ma200v.reindex(idx)

    # cruces de medias (en datos diarios)
    diff = ma50 - ma200
    prev = diff.shift()
    up = diff[(diff > 0) & (prev <= 0)].loc[start:last_vis].index
    down = diff[(diff < 0) & (prev >= 0)].loc[start:last_vis].index

    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=before.index, open=before["Open"], high=before["High"], low=before["Low"], close=before["Close"],
        name="Precio", increasing_line_color=GREEN_HEX, increasing_fillcolor=GREEN_HEX,
        decreasing_line_color=RED_HEX, decreasing_fillcolor=RED_HEX,
    ))
    if len(post):
        fig.add_trace(go.Candlestick(
            x=post.index, open=post["Open"], high=post["High"], low=post["Low"], close=post["Close"],
            name="Después", opacity=0.45, increasing_line_color=GREEN_HEX, increasing_fillcolor=GREEN_HEX,
            decreasing_line_color=RED_HEX, decreasing_fillcolor=RED_HEX,
        ))
        x_cut = before.index[-1]
        fig.add_shape(type="line", x0=x_cut, x1=x_cut, xref="x", y0=0, y1=1, yref="paper",
                      line=dict(color="rgba(128,128,128,.8)", width=1, dash="dash"))
    fig.add_trace(go.Scatter(x=idx, y=ma50v, mode="lines", name="Media 50",
                             line=dict(color="#EF9F27", width=1.6)))
    fig.add_trace(go.Scatter(x=idx, y=ma200v, mode="lines", name="Media 200",
                             line=dict(color="#378ADD", width=1.6)))
    for xs, label, symbol, color in ((up, "Cruce dorado", "triangle-up", GREEN_HEX),
                                     (down, "Cruce de la muerte", "triangle-down", RED_HEX)):
        if len(xs):
            fig.add_trace(go.Scatter(
                x=xs, y=ma50.loc[xs], mode="markers", name=label,
                marker=dict(symbol=symbol, size=11, color=color, line=dict(width=1, color="white")),
            ))
    # leyenda propia en HTML (la de Plotly ocupa 2-3 filas en pantallas estrechas)
    fig.update_layout(
        height=560 if mobile else 640, margin=dict(l=6, r=6, t=8, b=6), showlegend=False,
        hovermode="x unified", xaxis_rangeslider_visible=False,
        dragmode=False if mobile else "pan",
    )
    fig.update_xaxes(automargin=True, fixedrange=mobile)
    fig.update_yaxes(automargin=True, side="right", fixedrange=True)  # eje de precios a la derecha
    if candles == "Diarias":
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])  # sin huecos de fin de semana

    if mobile and not touch:
        config = {"staticPlot": True}  # sin interacción: el dedo siempre hace scroll de la página
    elif mobile:
        config = {"displayModeBar": False, "scrollZoom": False}
    else:
        config = {"displayModeBar": "hover", "scrollZoom": False,
                  "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toImage"]}

    sec("Gráfico de velas", "", "grafico")
    extra_lg = ("<span>┆ Fecha de análisis</span><span style='opacity:.7'>Velas tenues: lo que pasó después</span>"
                if len(post) else "")
    st.markdown(
        "<div class='lg2'>"
        "<span><i style='background:#EF9F27'></i>Media 50</span>"
        "<span><i style='background:#378ADD'></i>Media 200</span>"
        f"<span style='color:{GREEN_HEX}'>▲ Cruce dorado</span>"
        f"<span style='color:{RED_HEX}'>▼ Cruce de la muerte</span>{extra_lg}</div>",
        unsafe_allow_html=True,
    )
    st.plotly_chart(fig, config=config)

    # datos bajo el gráfico (en la fecha de análisis)
    price, m50, m200 = close.loc[end], ma50.loc[end], ma200.loc[end]
    ok = pd.notna(m50) and pd.notna(m200)
    usd = lambda v: f"{fmt(v, 2, False)} USD" if pd.notna(v) else "—"  # noqa: E731
    dist = lambda m: f"{fmt((price / m - 1) * 100)}%" if pd.notna(m) else "—"  # noqa: E731
    sec("Dónde está el precio")
    st.markdown(grid([
        card("Cierre", usd(price), f"{end:%d/%m/%Y}"),
        card("Media 50", usd(m50), f"Precio {dist(m50)} respecto a ella"),
        card("Media 200", usd(m200), f"Precio {dist(m200)} respecto a ella"),
        card("Media 50 vs 200", f"{fmt((m50 / m200 - 1) * 100)}%" if ok else "—",
             "Diferencia entre las dos medias"),
    ], "cards"), unsafe_allow_html=True)
    if ok:
        if price > m50 > m200:
            lectura = "el precio está sobre ambas medias y la de 50 sobre la de 200: tendencia alcista."
        elif price < m50 < m200:
            lectura = "el precio está bajo ambas medias y la de 50 bajo la de 200: tendencia bajista."
        else:
            lectura = "señales mixtas: el precio y las medias no están alineados."
        st.markdown(f"<div class='note' style='font-size:.8rem;opacity:.8'>Lectura: {lectura}</div>",
                    unsafe_allow_html=True)
    if after:
        fut = (close.loc[:fut_end].iloc[-1] / price - 1) * 100
        st.markdown(
            f"<div class='note' style='font-size:.8rem;opacity:.85'>Después: desde el {end:%d/%m/%Y} "
            f"hasta el {fut_end:%d/%m/%Y}, {name} ha hecho {fmt(fut)}%.</div>",
            unsafe_allow_html=True,
        )

    st.link_button(f"Ver {ticker} en Investing.com ↗",
                   INVESTING.get(ticker, f"https://es.investing.com/search/?q={ticker}"))
    st.caption("Abre la ficha del ETF de EE. UU. en Investing.com; en el móvil, en su app si la tienes instalada. "
               "Para el ETF europeo que compres, busca su nombre o su ISIN.")
    st.markdown(
        "<div class='note' style='text-align:center;margin-top:18px'>"
        "Herramienta de seguimiento y aprendizaje. No es asesoramiento financiero.</div>",
        unsafe_allow_html=True,
    )


def resources():
    with st.expander("Recursos, fuentes y para qué sirve cada bloque"):
        st.markdown("**Para qué sirve cada bloque**")
        st.markdown(
            "- **Mapa de calor y tendencias:** una foto de cuánto ha subido o bajado cada sector en el periodo, y cómo se "
            "ha ido formando. Sirve para ver de un vistazo qué sectores tiran del mercado y cuáles se quedan atrás.\n"
            "- **Rendimiento acumulado:** el recorrido de todos los sectores desde 0 %. Sirve para ver *cuándo* uno "
            "adelanta a otro, que es la esencia de la rotación sectorial. Inspirado en el PerfChart de StockCharts.\n"
            "- **Fuerza relativa y estado:** compara cada sector con el índice y mira si gana o pierde impulso "
            "(Liderando, Debilitándose, Mejorando, Rezagados). Sirve para separar lo que sube porque sube todo de lo que "
            "lo hace mejor que el mercado.\n"
            "- **Vista de ciclo:** cíclicos frente a defensivos. Sirve de termómetro de confianza del mercado.\n"
            "- **Contexto macro:** bonos, curva, inflación, VIX, ratio discrecional/básico y materias primas. Son las "
            "piezas del ciclo económico que el modelo de StockCharts relaciona con la bolsa, y dan el entorno en el que "
            "se mueven los sectores.\n"
            "- **Gráfico de velas y medias:** el detalle de un sector o una empresa y su tendencia: sirve para ver si el "
            "precio está por encima o por debajo de su media de 50 y de 200 sesiones.\n"
            "- **Fecha de análisis y «ver qué pasó después»:** para estudiar el pasado: miras cómo estaba todo en una "
            "fecha y después qué ocurrió.\n"
            "- **Modo España:** lo mismo para los sectores del IBEX 35, con las empresas de cada uno. Con límites: pocas "
            "empresas por sector, mucha concentración y la mayor parte de los ingresos fuera de España."
        )
        st.markdown("**Lecturas y fuentes de las ideas**")
        st.markdown(
            "- [StockCharts: Sector Rotation Analysis](https://chartschool.stockcharts.com/table-of-contents/market-analysis/sector-rotation-analysis) "
            "(inglés): base del ciclo, la rotación, el ratio discrecional/básico, el PerfChart y las materias primas. Se apoya "
            "en el trabajo de Martin Pring y recomienda *Trading with Intermarket Analysis*, de John Murphy.\n"
            "- Alexiou y Tyagi (2020), [«Gauging the effectiveness of sector rotation strategies: evidence from the USA and Europe»](https://doi.org/10.1057/s41260-020-00161-6), "
            "*Journal of Asset Management* ([copia abierta](https://dspace.lib.cranfield.ac.uk/handle/1826/15495)): "
            "evidencia a favor de la rotación sectorial también en Europa.\n"
            "- Stangl y Jacobsen, [«Sector Rotation over Business-Cycles»](https://es.scribd.com/document/54155014/Sector-Rotation-Over-Business-Cycles) "
            "(Massey University): estudio crítico con datos de 1948 a 2006. Conviene leerlo como contrapunto.\n"
            "- [Clasificación sectorial de la Bolsa española (BME)](https://www.bolsasymercados.es/dam/descargas/exchange/renta-variable/clasificacion-sectorial-bme-renta-variable-es.pdf): los siete sectores de la bolsa española.\n"
            "- [STOXX: clasificación ICB](https://stoxx.com/stoxx-indices-incorporate-new-icb-framework/) (inglés): los supersectores del STOXX Europe 600.\n"
            "- FRED, fuente de los datos macro: [bono 10 años](https://fred.stlouisfed.org/series/DGS10), "
            "[curva 10a-2a](https://fred.stlouisfed.org/series/T10Y2Y), [IPC](https://fred.stlouisfed.org/series/CPIAUCSL). "
            "Precios de ETFs, VIX y materias primas: Yahoo Finance."
        )
        st.markdown("**Fuentes del modo España**")
        st.markdown(
            "- Pesos de las 10 mayores: [ficha mensual del Amundi IBEX 35 UCITS ETF](https://www.amundietf.it/pdfDocuments/monthly-factsheet/FR0010655746/ITA/ITA/RETAIL/ETF).\n"
            "- Pesos dentro de bancos y energía: fichas de BME de [IBEX 35 Bancos](https://www.bolsasymercados.es/dam/descargas/indices/factsheet-ibex-35-bancos-es.pdf) "
            "y [IBEX 35 Energía](https://www.bolsasymercados.es/dam/descargas/indices/factsheet-ibex-35-energia-es.pdf).\n"
            "- [Histórico de la composición del IBEX 35 (BME)](https://www.bolsasymercados.es/dam/descargas/indices/composicion-ibex-35-es-en.pdf) "
            "y el contraste con [Wikipedia](https://en.wikipedia.org/wiki/IBEX_35).\n"
            "- Negocio fuera de España: [Estrategias de Inversión](https://www.estrategiasdeinversion.com/actualidad/noticias/bolsa-espana/impuestos-e-ingresos-fuera-de-espana-que-empresas-n-602909) "
            "y [EFE vía Valencia Plaza](https://valenciaplaza.com/valenciaplaza/cerca-de-la-mitad-de-las-empresas-del-ibex-35-paga-mas-impuestos-fuera-de-espana-que-dentro)."
        )
        st.markdown("**Fichas de cada sector en Investing.com**")
        st.markdown("\n".join(f"- [{NAME[t]} ({EN[t]})]({INVESTING[t]})" for t in TICKERS))
        st.markdown("**Herramientas de prueba**")
        st.markdown("- [Diagnóstico de datos del IBEX 35](?diag=ibex): comprueba que Yahoo Finance devuelve bien "
                    "precios, acciones y capital flotante de las 35 empresas.")
        st.markdown("**Ideas para más adelante**")
        st.markdown(
            "- Tabla de sectores y fases del ciclo, con la fase que mejor encaja con el liderazgo actual (la idea más "
            "especulativa: el modelo es teórico y solo nombra 7 de los 11 sectores).\n"
            "- Contexto macro de España: tipo del BCE, inflación, bono español (mensual) y euro frente a dólar.\n"
            "- «Ver qué pasó después» en el modo España.\n"
            "- Versión europea del panel (STOXX 600 o MSCI Europe)."
        )


# ---------------------------------------------------------------- diagnóstico IBEX 35
# ticker de Yahoo, nombre, sector de la clasificación de la Bolsa española, ¿sector por verificar?
# Lista verificada con dos webs el 20 de noviembre de 2026; la revisión de diciembre puede cambiarla.
IBEX35 = [
    ("SAN.MC", "Santander", "Servicios financieros", False),
    ("BBVA.MC", "BBVA", "Servicios financieros", False),
    ("CABK.MC", "CaixaBank", "Servicios financieros", False),
    ("SAB.MC", "Banco Sabadell", "Servicios financieros", False),
    ("BKT.MC", "Bankinter", "Servicios financieros", False),
    ("UNI.MC", "Unicaja", "Servicios financieros", False),
    ("MAP.MC", "Mapfre", "Servicios financieros", False),
    ("IBE.MC", "Iberdrola", "Petróleo y energía", False),
    ("REP.MC", "Repsol", "Petróleo y energía", False),
    ("ELE.MC", "Endesa", "Petróleo y energía", False),
    ("NTGY.MC", "Naturgy", "Petróleo y energía", False),
    ("ENG.MC", "Enagás", "Petróleo y energía", False),
    ("RED.MC", "Redeia", "Petróleo y energía", True),
    ("ANE.MC", "Acciona Energía", "Petróleo y energía", True),
    ("SLR.MC", "Solaria", "Petróleo y energía", True),
    ("ACS.MC", "ACS", "Materiales básicos, industria y construcción", False),
    ("ANA.MC", "Acciona", "Materiales básicos, industria y construcción", False),
    ("FER.MC", "Ferrovial", "Materiales básicos, industria y construcción", False),
    ("SCYR.MC", "Sacyr", "Materiales básicos, industria y construcción", False),
    ("ACX.MC", "Acerinox", "Materiales básicos, industria y construcción", False),
    ("MTS.MC", "ArcelorMittal", "Materiales básicos, industria y construcción", False),
    ("FDR.MC", "Fluidra", "Materiales básicos, industria y construcción", True),
    ("ITX.MC", "Inditex", "Bienes de consumo", False),
    ("PUIG.MC", "Puig Brands", "Bienes de consumo", True),
    ("ROVI.MC", "Rovi", "Bienes de consumo", True),
    ("GRF.MC", "Grifols", "Bienes de consumo", True),
    ("AENA.MC", "Aena", "Servicios de consumo", True),
    ("IAG.MC", "IAG", "Servicios de consumo", True),
    ("LOG.MC", "Logista", "Servicios de consumo", True),
    ("TEF.MC", "Telefónica", "Tecnología y telecomunicaciones", False),
    ("CLNX.MC", "Cellnex", "Tecnología y telecomunicaciones", True),
    ("AMS.MC", "Amadeus", "Tecnología y telecomunicaciones", False),
    ("IDR.MC", "Indra", "Tecnología y telecomunicaciones", False),
    ("COL.MC", "Colonial", "Servicios inmobiliarios", False),
    ("MRL.MC", "Merlin Properties", "Servicios inmobiliarios", False),
]
ALT = {"RED.MC": "REE.MC"}  # ticker alternativo si Yahoo no devuelve el principal
# Pesos oficiales (%) de las 10 mayores: ficha mensual de Amundi del 30/11/2026 (ETF IBEX 35, ISIN FR0010655746)
AMUNDI_DATE = pd.Timestamp("2026-11-30")
AMUNDI_TOP10 = {"SAN.MC": 16.12, "IBE.MC": 15.74, "BBVA.MC": 12.62, "ITX.MC": 11.14, "CABK.MC": 6.53,
                "FER.MC": 4.07, "AENA.MC": 3.47, "REP.MC": 3.08, "AMS.MC": 2.75, "IAG.MC": 2.49}
OFFICIAL_TOP10 = AMUNDI_TOP10
# Índices sectoriales de BME (fichas públicas, datos del 19/12/2025): peso de cada empresa dentro de su índice y
# empresas "ancla" sin tope (los índices limitan a un 40 % el peso de una empresa, lo que distorsiona las topadas)
BME_DATE = pd.Timestamp("2025-12-19")
BME_GROUPS = [
    ({"BBVA.MC": 33.00, "BKT.MC": 3.71, "CABK.MC": 16.94, "SAB.MC": 4.97, "SAN.MC": 39.72, "UNI.MC": 1.65},
     ["BBVA.MC", "CABK.MC"]),
    ({"ANE.MC": 0.85, "ELE.MC": 15.85, "ENG.MC": 4.18, "IBE.MC": 40.17, "NTGY.MC": 5.80, "RED.MC": 9.83,
      "REP.MC": 21.24, "SLR.MC": 2.07}, ["REP.MC"]),
]
ES_SECTORS = ["Petróleo y energía", "Materiales básicos, industria y construcción", "Bienes de consumo",
              "Servicios de consumo", "Servicios financieros", "Tecnología y telecomunicaciones",
              "Servicios inmobiliarios"]
# Peso de cada sector en el IBEX 35 según BME (19/12/2025)
BME_SECTOR_TOTALS = dict(zip(ES_SECTORS, [21.77, 9.38, 12.99, 6.88, 35.94, 11.96, 1.08]))
# Desde el 27/12/2022 solo hubo un cambio en el IBEX 35: el 22/07/2024 entró Puig y salió Meliá (histórico de BME)
ES_MIN_DATE = date(2022, 12, 28)
ES_PUIG_DATE = date(2024, 7, 22)
ES_SHORT = {"Petróleo y energía": "Petróleo y energía", "Materiales básicos, industria y construcción":
            "Materiales e industria", "Bienes de consumo": "Bienes de consumo",
            "Servicios de consumo": "Servicios de consumo", "Servicios financieros": "Servicios financieros",
            "Tecnología y telecomunicaciones": "Tecnología y telecom.", "Servicios inmobiliarios": "Inmobiliarios"}
ES_DESC = {"Petróleo y energía": "Petróleo, electricidad, gas, renovables",
           "Materiales básicos, industria y construcción": "Construcción, acero, infraestructuras",
           "Bienes de consumo": "Moda, farma, cosmética",
           "Servicios de consumo": "Aeropuertos, aerolíneas, distribución",
           "Servicios financieros": "Bancos y seguros",
           "Tecnología y telecomunicaciones": "Telecom, software, torres",
           "Servicios inmobiliarios": "Oficinas, centros comerciales"}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def diag_prices() -> pd.DataFrame:
    tickers = [t for t, *_ in IBEX35] + list(ALT.values()) + ["^IBEX"]
    # sin ajustar por dividendos, para ser comparable con el IBEX 35 oficial (índice de precios)
    df = yf.download(tickers, period="2y", auto_adjust=False, progress=False)["Close"]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df.dropna(how="all").ffill()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def diag_shares(symbols: tuple) -> dict:
    out = {}
    for sym in symbols:
        try:
            info = yf.Ticker(sym).info or {}
            out[sym] = {"shares": info.get("sharesOutstanding"), "float": info.get("floatShares")}
        except Exception as e:
            out[sym] = {"error": str(e)[:80]}
        time.sleep(0.15)
    return out


def ibex_weights(data: dict) -> None:
    """Añade a cada empresa su peso (%) por capitalización bruta (w_raw) y con capital flotante (w_flt)."""
    for d in data.values():
        d["cap_raw"] = d["price"] * d["shares"] if d["price"] and d["shares"] else None
        d["cap_flt"] = d["price"] * d["flt"] if d["price"] and d["flt"] else None
    for key, out in (("cap_raw", "w_raw"), ("cap_flt", "w_flt")):
        tot = sum(d[key] for d in data.values() if d[key])
        for d in data.values():
            d[out] = d[key] / tot * 100 if d[key] and tot else None


def ibex_basket_tests(px: pd.DataFrame, data: dict, ref_col: str = "^IBEX") -> list:
    """Rentabilidad (%) de la cesta de empresas, ponderada por acciones, frente al índice oficial."""
    rows = []
    end = px.index[-1]
    last_row = px.iloc[-1]
    for months, label in ((1, "1M"), (3, "3M"), (6, "6M"), (12, "1A")):
        sub = px.loc[:end - pd.DateOffset(months=months)]
        if sub.empty:
            continue
        base = sub.iloc[-1]

        def basket(key):
            num = den = 0.0
            for d in data.values():
                c, w = d["col"], d[key]
                if not c or not w or pd.isna(base[c]) or pd.isna(last_row[c]):
                    continue
                num += w * last_row[c]
                den += w * base[c]
            return (num / den - 1) * 100 if den else None

        simple = [(last_row[d["col"]] / base[d["col"]] - 1) * 100 for d in data.values()
                  if d["col"] and pd.notna(base[d["col"]]) and pd.notna(last_row[d["col"]])]
        ref = None
        if ref_col in px.columns and pd.notna(base[ref_col]) and pd.notna(last_row[ref_col]):
            ref = (last_row[ref_col] / base[ref_col] - 1) * 100
        rows.append({"label": label, "ibex": ref, "raw": basket("shares"), "flt": basket("flt"),
                     "simple": sum(simple) / len(simple) if simple else None})
    return rows


def ibex_diag():
    if st.button("← Volver al panel"):
        st.query_params.clear()
        st.rerun()
    st.markdown("### Diagnóstico de datos: IBEX 35")
    st.caption("Comprueba si Yahoo Finance devuelve bien los precios, las acciones y el capital flotante de las 35 "
               "empresas, y si los pesos calculados se parecen a los oficiales. No cambia nada del panel.")
    try:
        with st.spinner("Descargando precios de las 35 empresas…"):
            px = diag_prices()
    except Exception as e:
        st.error(f"No se pudieron descargar los precios: {e}")
        return
    with st.spinner("Consultando acciones y capital flotante (puede tardar un minuto)…"):
        sh = diag_shares(tuple([t for t, *_ in IBEX35] + list(ALT.values())))

    def col_of(t):
        for c in (t, ALT.get(t)):
            if c and c in px.columns and px[c].notna().any():
                return c
        return None

    def info_of(t):
        i = sh.get(t, {})
        if not i.get("shares") and ALT.get(t):
            i = sh.get(ALT[t], i)
        return i

    data, rows = {}, []
    for t, name, sector, dudoso in IBEX35:
        c = col_of(t)
        s_ = px[c].dropna() if c else pd.Series(dtype=float)
        i = info_of(t)
        shares, flt = i.get("shares"), i.get("float")
        data[t] = {"name": name, "col": c, "price": float(s_.iloc[-1]) if len(s_) else None,
                   "shares": shares, "flt": flt}
        rows.append({
            "Empresa": name,
            "Ticker": c or "—",
            "Sector (BME)": sector + (" (revisar)" if dudoso else ""),
            "Precios": "OK" if c and len(s_) > 400 else ("pocos datos" if c else "SIN DATOS"),
            "Último dato": f"{s_.index[-1]:%d/%m/%Y}" if len(s_) else "—",
            "Acciones (M)": f"{shares / 1e6:,.0f}".replace(",", ".") if shares else "—",
            "Flotantes (M)": f"{flt / 1e6:,.0f}".replace(",", ".") if flt else "—",
            "% flotante": f"{flt / shares * 100:.0f}%" if flt and shares else "—",
        })
    ibex_weights(data)

    n_px = sum(1 for d in data.values() if d["col"])
    n_sh = sum(1 for d in data.values() if d["shares"])
    n_fl = sum(1 for d in data.values() if d["flt"])
    miss_px = [d["name"] for d in data.values() if not d["col"]]
    miss_fl = [d["name"] for d in data.values() if not d["flt"]]

    st.markdown("#### 1. Precios, acciones y capital flotante")
    st.markdown(f"Precios: **{n_px}/35** · acciones: **{n_sh}/35** · capital flotante: **{n_fl}/35**")
    st.dataframe(pd.DataFrame(rows), hide_index=True)

    st.markdown("#### 2. Pesos calculados frente a los oficiales (top 10)")
    st.caption("Peso = precio × acciones. 'Bruta' usa todas las acciones; 'flotante' solo las de capital flotante. "
               "Los pesos oficiales son de la ficha mensual de Amundi del 30/11/2026.")
    wrows = []
    for t, off in OFFICIAL_TOP10.items():
        d = data.get(t, {})
        wf, wr = d.get("w_flt"), d.get("w_raw")
        wrows.append({"Empresa": d.get("name", t), "Oficial BME": f"{off:.1f}%".replace(".", ","),
                      "Calculado (flotante)": f"{wf:.1f}%".replace(".", ",") if wf else "—",
                      "Calculado (bruta)": f"{wr:.1f}%".replace(".", ",") if wr else "—"})
    st.dataframe(pd.DataFrame(wrows), hide_index=True)

    st.markdown("#### 3. Prueba: ¿la cesta se mueve como el IBEX 35 oficial?")
    st.caption("Rentabilidad sin dividendos de la cesta de las 35 empresas de hoy, con pesos por acciones, frente al "
               "índice oficial. Si los pesos son buenos, las diferencias deberían ser pequeñas (usa la composición "
               "actual también para el pasado, así que en 1 año puede haber más desvío).")
    tests = ibex_basket_tests(px, data)
    f = lambda v: f"{fmt(v)}%" if v is not None else "—"  # noqa: E731
    trows = [{"Periodo": r["label"], "IBEX 35": f(r["ibex"]), "Cesta bruta": f(r["raw"]),
              "Cesta flotante": f(r["flt"]), "Media simple": f(r["simple"]),
              "Dif. flotante (pp)": fmt(r["flt"] - r["ibex"]) if r["flt"] is not None and r["ibex"] is not None else "—"}
             for r in tests]
    st.dataframe(pd.DataFrame(trows), hide_index=True)

    st.markdown("#### 4. Método híbrido de pesos: control con los sectores oficiales de BME")
    st.caption("10 mayores: ficha de Amundi (30/11/2026). Bancos y energía: índices sectoriales de BME (19/12/2025). "
               "Resto: estimado con Yahoo, con tope del 2,49 %. Se compara el peso de cada sector con el oficial de BME "
               "del 19/12/2025 (pesos de entonces, recalculados con los precios).")
    floats = {t: (info_of(t).get("float") or info_of(t).get("shares")) for t, *_ in IBEX35}
    hw, hkind = es_weights(px, floats)
    tot_s = es_sector_totals(px, hw, BME_DATE)
    tot_f = es_sector_totals_from_shares(px, {t: d["flt"] for t, d in data.items() if d["flt"]}, BME_DATE)
    tot_r = es_sector_totals_from_shares(px, {t: d["shares"] for t, d in data.items() if d["shares"]}, BME_DATE)

    def dif(tot_, sector):
        v = tot_.get(sector)
        return v - BME_SECTOR_TOTALS[sector] if v is not None else None

    srows, errs, errs_f, errs_r, dtxt = [], [], [], [], []
    for sector in ES_SECTORS:
        off, calc = BME_SECTOR_TOTALS[sector], tot_s.get(sector)
        dh, df_, dr = dif(tot_s, sector), dif(tot_f, sector), dif(tot_r, sector)
        errs.append(abs(dh) if dh is not None else 0.0)
        errs_f.append(abs(df_) if df_ is not None else 0.0)
        errs_r.append(abs(dr) if dr is not None else 0.0)
        dtxt.append(f"{ES_SHORT[sector]} {fmt(dh, 1) if dh is not None else '—'}")
        srows.append({"Sector": sector, "Oficial BME": f"{off:.2f}%".replace(".", ","),
                      "Calculado (híbrido)": f"{calc:.2f}%".replace(".", ",") if calc is not None else "—",
                      "Dif. híbrido (pp)": fmt(dh, 2) if dh is not None else "—",
                      "Dif. flotante Yahoo (pp)": fmt(df_, 2) if df_ is not None else "—",
                      "Dif. bruta (pp)": fmt(dr, 2) if dr is not None else "—"})
    st.dataframe(pd.DataFrame(srows), hide_index=True)
    n_of = sum(1 for k in hkind.values() if k == "oficial")
    n_bme = sum(1 for k in hkind.values() if k == "BME")
    n_est = sum(1 for k in hkind.values() if k == "estimado")
    est_mass = sum(v for t, v in hw.items() if hkind.get(t) == "estimado")
    mae_s, mae_f, mae_r = sum(errs) / len(errs), sum(errs_f) / len(errs_f), sum(errs_r) / len(errs_r)
    st.markdown(f"Error medio por sector (pp): **híbrido {mae_s:.2f}** · flotante de Yahoo {mae_f:.2f} · "
                f"capitalización bruta {mae_r:.2f}")
    st.markdown(f"Empresas con peso oficial: **{n_of}** · calibradas con BME: **{n_bme}** · estimadas: **{n_est}** "
                f"(≈ {est_mass:.1f}% del índice)")

    st.markdown("#### 5. Comparación con Wikipedia (prueba)")
    st.caption("Lee la tabla de componentes del artículo del IBEX 35 en Wikipedia y la compara con la lista del panel. "
               "No se usa para nada más: sirve para detectar si la composición ha cambiado.")
    try:
        wt, wasof = wiki_ibex()
        ours = {t for t, *_ in IBEX35}
        only_w, only_o = sorted(set(wt) - ours), sorted(ours - set(wt))
        st.markdown(f"Wikipedia lista **{len(wt)}** empresas (tabla fechada: **{wasof or 'sin fecha'}**). "
                    f"Coinciden **{len(ours & set(wt))}** de {len(ours)}.")
        st.markdown("Solo en Wikipedia: " + (", ".join(only_w) or "ninguna")
                    + " · Solo en el panel: " + (", ".join(only_o) or "ninguna"))
        wiki_line = (f"Wikipedia: {len(wt)} empresas, tabla del {wasof or 'sin fecha'}. Coinciden "
                     f"{len(ours & set(wt))}/{len(ours)}. Solo Wikipedia: {', '.join(only_w) or 'ninguna'}; "
                     f"solo panel: {', '.join(only_o) or 'ninguna'}")
    except Exception as e:
        st.warning(f"No se pudo leer Wikipedia: {e}")
        wiki_line = f"Wikipedia: no se pudo leer ({str(e)[:60]})"

    def mad(key):  # diferencia media absoluta con el IBEX en 1, 3 y 6 meses
        v = [abs(r[key] - r["ibex"]) for r in tests if r["label"] in ("1M", "3M", "6M")
             and r[key] is not None and r["ibex"] is not None]
        return sum(v) / len(v) if v else None

    g = lambda v: f"{v:.2f}".replace(".", ",") if v is not None else "—"  # noqa: E731
    last_date = px.index[-1]
    top5 = sorted((d for d in data.values() if d["w_flt"]), key=lambda d: d["w_flt"], reverse=True)[:5]
    resumen = "\n".join([
        f"Último dato de precios: {last_date:%d/%m/%Y}",
        f"Precios OK: {n_px}/35. Sin datos: {', '.join(miss_px) or 'ninguno'}",
        f"Acciones OK: {n_sh}/35. Capital flotante OK: {n_fl}/35. Sin flotante: {', '.join(miss_fl) or 'ninguna'}",
        f"Dif. media con el IBEX en 1/3/6M (pp): bruta {g(mad('raw'))} | flotante {g(mad('flt'))} | simple {g(mad('simple'))}",
        "Top 5 por peso con flotante: " + ", ".join(f"{d['name']} {d['w_flt']:.1f}%".replace(".", ",") for d in top5),
        f"Método híbrido: oficiales {n_of}, BME {n_bme}, estimadas {n_est} (≈{est_mass:.1f}% del índice).",
        f"Error medio por sector frente a BME (pp): híbrido {g(mae_s)} | flotante Yahoo {g(mae_f)} | bruta {g(mae_r)}",
        "Dif. por sector, híbrido (pp): " + " | ".join(dtxt),
        wiki_line,
    ])
    st.markdown("#### Resumen para copiar y pegar en el chat")
    st.code(resumen, language=None)


# ---------------------------------------------------------------- España (IBEX 35)
def es_col(px, t):
    for c in (t, ALT.get(t)):
        if c and c in px.columns and px[c].notna().any():
            return c
    return None


def es_price_at(px, t, date):
    c = es_col(px, t)
    if not c:
        return None
    sr = px[c].loc[:date].dropna()
    return float(sr.iloc[-1]) if len(sr) else None


def es_weights(px, floats):
    """Pesos (%) de las 35 empresas el día de la ficha de Amundi.

    1) 10 mayores: peso oficial de Amundi.
    2) Bancos y energía: proporciones oficiales de BME (19/12/2025) respecto a una empresa ancla, ajustadas
       por lo que se han movido los precios entre las dos fechas.
    3) El resto: se reparte lo que falta en proporción a precio x acciones flotantes (Yahoo), con un tope:
       ninguna puede pesar más que la décima mayor.
    """
    w, kind = {}, {}
    for t, v in AMUNDI_TOP10.items():
        w[t], kind[t] = float(v), "oficial"
    for members, anchors in BME_GROUPS:
        for t, b in members.items():
            if t in w:
                continue
            ests = []
            for a in anchors:
                pa0, pa1 = es_price_at(px, a, BME_DATE), es_price_at(px, a, AMUNDI_DATE)
                pt0, pt1 = es_price_at(px, t, BME_DATE), es_price_at(px, t, AMUNDI_DATE)
                if a in w and pa0 and pa1 and pt0 and pt1:
                    ests.append(w[a] * (b / members[a]) * (pt1 / pt0) / (pa1 / pa0))
            if ests:
                w[t], kind[t] = sum(ests) / len(ests), "BME"
    rest = [t for t, *_ in IBEX35 if t not in w]
    remaining = max(100.0 - sum(w.values()), 0.0)
    caps = {}
    for t in rest:
        p, f = es_price_at(px, t, AMUNDI_DATE), floats.get(t)
        caps[t] = p * f if p and f else None
    known = [v for v in caps.values() if v]
    fallback = sum(known) / len(known) if known else 1.0
    base = {t: (caps[t] or fallback) for t in rest}
    cap_w = min(AMUNDI_TOP10.values())
    free = set(rest)
    while free:
        tot = sum(base[t] for t in free)
        over = [t for t in free if remaining * base[t] / tot > cap_w]
        if not over:
            for t in free:
                w[t], kind[t] = remaining * base[t] / tot, "estimado"
            break
        for t in over:
            w[t], kind[t] = cap_w, "estimado"
            remaining -= cap_w
            free.discard(t)
        remaining = max(remaining, 0.0)
    return w, kind


def es_shares(px, w):
    """Acciones efectivas S = peso / precio el día de la ficha de Amundi (con ellas, el peso en cualquier fecha
    es S x precio / suma de todas)."""
    out = {}
    for t, v in w.items():
        p = es_price_at(px, t, AMUNDI_DATE)
        if p:
            out[t] = v / p
    return out


def es_sector_totals_from_shares(px, S, date):
    """Peso (%) de cada sector en una fecha, dado un número de acciones S por empresa."""
    caps = {}
    for t, _, sector, _ in IBEX35:
        p = es_price_at(px, t, date)
        if p and S.get(t):
            caps[sector] = caps.get(sector, 0.0) + S[t] * p
    tot = sum(caps.values())
    return {k: v / tot * 100 for k, v in caps.items()} if tot else {}


def es_sector_totals(px, w, date):
    return es_sector_totals_from_shares(px, es_shares(px, w), date)


def es_levels(px, S, members, ref):
    """Valor diario de la cesta de cada sector (suma de S x precio) y del IBEX 35 oficial, desde `ref`.
    Solo entran las empresas que ya cotizaban en `ref`."""
    base = value_at(px, ref)
    sub = px.loc[ref - pd.Timedelta(days=10):]
    out = {}
    for sector, ts in members.items():
        parts = []
        for t in ts:
            c = es_col(px, t)
            if c and t in S and pd.notna(base[c]):
                parts.append(S[t] * sub[c])
        if parts:
            out[sector] = sum(parts[1:], parts[0])
    out["^IBEX"] = sub["^IBEX"]
    return pd.DataFrame(out).dropna()


def es_rest_symbols():
    anchored = set(AMUNDI_TOP10) | {m for g, _ in BME_GROUPS for m in g}
    return [t for t, *_ in IBEX35 if t not in anchored]


@st.cache_data(ttl=1500, show_spinner="Descargando precios del IBEX 35…")
def es_prices() -> pd.DataFrame:
    tickers = [t for t, *_ in IBEX35] + list(ALT.values()) + ["^IBEX"]
    # sin ajustar por dividendos: comparable con el IBEX 35 oficial (índice de precios)
    df = yf.download(tickers, period="7y", auto_adjust=False, progress=False)["Close"]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df.dropna(how="all").ffill()
    if "^IBEX" not in df.columns or df["^IBEX"].dropna().empty:
        raise ValueError("Yahoo Finance no devolvió datos del IBEX 35 (^IBEX). Inténtalo de nuevo en unos minutos.")
    missing = [n for t, n, *_ in IBEX35 if es_col(df, t) is None]
    if missing:
        raise ValueError("Yahoo Finance no devolvió datos de: " + ", ".join(missing)
                         + ". Inténtalo de nuevo en unos minutos.")
    return df


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def es_floats(symbols: tuple) -> dict:
    info = diag_shares(symbols)
    return {t: (i.get("float") or i.get("shares")) for t, i in info.items()}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def wiki_ibex():
    """Tickers de la tabla de componentes del IBEX 35 en Wikipedia y la fecha que indica la tabla."""
    r = requests.get(
        "https://en.wikipedia.org/w/api.php",
        params={"action": "parse", "page": "IBEX_35", "prop": "text", "format": "json",
                "formatversion": 2, "redirects": 1},
        headers={"User-Agent": "panel-sectores/1.0 (uso personal; seguimiento de sectores)"},
        timeout=15,
    )
    r.raise_for_status()
    html = r.json()["parse"]["text"]
    i = html.find("make up the index")
    if i < 0:
        raise ValueError("no se encontró la tabla de componentes")
    j = html.find("</table>", i)
    tickers = sorted(set(re.findall(r"\b([A-Z0-9]{2,6}\.MC)\b", html[i:j])))
    seg = re.sub(r"<[^>]+>", " ", html[max(0, i - 600):i + 40])
    seg = html_lib.unescape(seg).replace("\xa0", " ")
    m = re.search(r"As of\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})", seg)
    return tickers, (re.sub(r"\s+", " ", m.group(1)) if m else None)


def third_friday(year: int, month: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=(4 - d.weekday()) % 7) + timedelta(days=14)


def ibex_review_notice(today: date):
    """Aviso cuando se acerca (o acaba de pasar) la revisión ordinaria de junio o diciembre: los cambios
    de composición son efectivos el lunes siguiente al tercer viernes."""
    for y in (today.year - 1, today.year, today.year + 1):
        for m in (6, 12):
            eff = third_friday(y, m) + timedelta(days=3)
            if eff - timedelta(days=14) <= today <= eff + timedelta(days=30):
                return (f"Revisión ordinaria de la composición del IBEX 35, efectiva el {eff:%d/%m/%Y}. "
                        "La lista del panel puede quedar desactualizada; mira el aviso de comparación con Wikipedia "
                        "al pie del mapa de calor.")
    return None


def es_basket(px, S, tickers, start):
    """Valor diario de la cesta (suma de S x precio) con las empresas que ya cotizaban en `start`."""
    base = value_at(px, start)
    parts, used = [], []
    for t in tickers:
        c = es_col(px, t)
        if c and t in S and pd.notna(base[c]):
            parts.append(S[t] * px[c])
            used.append(t)
    if not parts:
        return None, []
    return sum(parts[1:], parts[0]).loc[start:], used


@st.cache_data(ttl=1800, show_spinner="Descargando las velas de las empresas…")
def es_ohlc(tickers: tuple) -> dict:
    """OHLC diario (sin ajustar por dividendos) de varias empresas."""
    df = yf.download(list(tickers), period="10y", auto_adjust=False, progress=False, group_by="ticker")
    out = {}
    for t in tickers:
        try:
            d = df[t] if isinstance(df.columns, pd.MultiIndex) else df
            d = d[["Open", "High", "Low", "Close"]].dropna()
            d.index = pd.to_datetime(d.index).tz_localize(None)
            if len(d):
                out[t] = d
        except Exception:
            pass
    return out


def es_plot_config(mobile: bool, touch: bool) -> dict:
    if mobile and not touch:
        return {"staticPlot": True}  # sin interacción: el dedo siempre hace scroll de la página
    if mobile:
        return {"displayModeBar": False, "scrollZoom": False}
    return {"displayModeBar": "hover", "scrollZoom": False,
            "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toImage"]}


def es_candle_fig(df, end, start, candles, mobile):
    """Velas con medias de 50 y 200 sesiones (sobre cierres diarios) y sus cruces, hasta la fecha `end`."""
    d = df.loc[:end]
    if len(d) < 5:
        return None
    close = d["Close"]
    ma50, ma200 = close.rolling(50).mean(), close.rolling(200).mean()
    view, m50v, m200v = d.loc[start:], ma50.loc[start:], ma200.loc[start:]
    diff = ma50 - ma200
    prev = diff.shift()
    up = diff[(diff > 0) & (prev <= 0)].loc[start:].index
    down = diff[(diff < 0) & (prev >= 0)].loc[start:].index
    if candles == "Semanales":
        agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
        view = view.resample("W-FRI").agg(agg).dropna()
        m50v = m50v.resample("W-FRI").last().reindex(view.index)
        m200v = m200v.resample("W-FRI").last().reindex(view.index)
    if view.empty:
        return None
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=view.index, open=view["Open"], high=view["High"], low=view["Low"], close=view["Close"],
        name="Precio", increasing_line_color=GREEN_HEX, increasing_fillcolor=GREEN_HEX,
        decreasing_line_color=RED_HEX, decreasing_fillcolor=RED_HEX,
    ))
    fig.add_trace(go.Scatter(x=view.index, y=m50v, mode="lines", name="Media 50",
                             line=dict(color="#EF9F27", width=1.6)))
    fig.add_trace(go.Scatter(x=view.index, y=m200v, mode="lines", name="Media 200",
                             line=dict(color="#378ADD", width=1.6)))
    for xs, label, symbol, cl in ((up, "Cruce dorado", "triangle-up", GREEN_HEX),
                                  (down, "Cruce de la muerte", "triangle-down", RED_HEX)):
        if len(xs):
            fig.add_trace(go.Scatter(
                x=xs, y=ma50.loc[xs], mode="markers", name=label,
                marker=dict(symbol=symbol, size=11, color=cl, line=dict(width=1, color="white")),
            ))
    fig.update_layout(
        height=480 if mobile else 560, margin=dict(l=6, r=6, t=8, b=6), showlegend=False,
        hovermode="x unified", xaxis_rangeslider_visible=False, dragmode=False if mobile else "pan",
    )
    fig.update_xaxes(automargin=True, fixedrange=mobile)
    fig.update_yaxes(automargin=True, side="right", fixedrange=True)
    if candles == "Diarias":
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])  # sin huecos de fin de semana
    return fig


def detail_es(idx: int):
    sector = ES_SECTORS[idx]
    mobile = is_mobile()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    if st.button("← Volver al panel"):
        back_period = st.query_params.get("p")
        chosen = st.session_state.get("fecha_es_g")
        st.query_params.clear()
        st.query_params["m"] = "es"
        if back_period in PERIODS:
            st.query_params["p"] = back_period
        if isinstance(chosen, date) and chosen < today:
            st.query_params["d"] = chosen.isoformat()
        st.rerun()

    st.markdown(f"### {sector}")
    st.caption(f"{ES_DESC[sector]} · Bolsa española, clasificación de BME")
    try:
        full = es_prices()
    except Exception as e:
        st.error(f"No se pudieron descargar los precios: {e}")
        return
    default_candles = "Semanales" if mobile else "Diarias"
    c1, c2 = st.columns(2)
    window = c1.segmented_control("Ventana de tiempo", list(WINDOWS), default="1A", key="ventana_es") or "1A"
    candles = c2.segmented_control("Tipo de vela", ["Diarias", "Semanales"], default=default_candles,
                                   key="velas_es") or default_candles
    c3, _c4 = st.columns(2)
    with c3:
        asof = pick_date("Fecha de análisis", max(full.index[0].date() + timedelta(days=366), ES_MIN_DATE),
                         today, "fecha_es_g")
    px = full.loc[:pd.Timestamp(asof)]
    end = px.index[-1]
    if end != full.index[-1]:
        st.info(f"Estás viendo los gráficos hasta el {end:%d/%m/%Y}, no la situación actual.")
    if asof < ES_PUIG_DATE:
        st.warning("Antes del 22/07/2024 el IBEX 35 incluía a Meliá y no a Puig. El panel usa la composición actual, "
                   "así que para esta fecha es aproximado.")
    touch = True
    if mobile:
        touch = st.toggle(
            "Ver valores al tocar los gráficos", value=False, key="tocar_es",
            help="Desactivado, los gráficos no bloquean el scroll de la página. Si lo activas, tocar un gráfico "
                 "muestra los valores, pero en algunos móviles puede impedir hacer scroll sobre él.",
        )

    with st.spinner("Calculando los pesos de las empresas…"):
        floats = es_floats(tuple(es_rest_symbols()))
    w, kind = es_weights(full, floats)
    S = es_shares(full, w)
    tickers = [t for t, _, sct, _ in IBEX35 if sct == sector]
    start = end - WINDOWS[window]
    V, used = es_basket(px, S, tickers, start - pd.Timedelta(days=330))  # margen para la media de 200 sesiones
    if V is None or len(V) < 60:
        st.error("No hay datos suficientes para este sector en esta ventana.")
        return
    v0 = value_at(V, start)
    n = V / v0 * 100
    ma50, ma200 = n.rolling(50).mean(), n.rolling(200).mean()
    view = n.loc[start:]
    ret_w = view.iloc[-1] - 100
    diff = ma50 - ma200
    prev = diff.shift()
    up = diff[(diff > 0) & (prev <= 0)].loc[start:].index
    down = diff[(diff < 0) & (prev >= 0)].loc[start:].index
    colr = GREEN_HEX if ret_w >= 0 else RED_HEX

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=view.index, y=view, mode="lines", name="Sector", line=dict(color=colr, width=2.2)))
    fig.add_trace(go.Scatter(x=ma50.loc[start:].index, y=ma50.loc[start:], mode="lines", name="Media 50",
                             line=dict(color="#EF9F27", width=1.6)))
    fig.add_trace(go.Scatter(x=ma200.loc[start:].index, y=ma200.loc[start:], mode="lines", name="Media 200",
                             line=dict(color="#378ADD", width=1.6)))
    for xs, label, symbol, cl in ((up, "Cruce dorado", "triangle-up", GREEN_HEX),
                                  (down, "Cruce de la muerte", "triangle-down", RED_HEX)):
        if len(xs):
            fig.add_trace(go.Scatter(
                x=xs, y=ma50.loc[xs], mode="markers", name=label,
                marker=dict(symbol=symbol, size=11, color=cl, line=dict(width=1, color="white")),
            ))
    fig.update_layout(
        height=520 if mobile else 600, margin=dict(l=6, r=6, t=8, b=6), showlegend=False,
        hovermode="x unified", xaxis_rangeslider_visible=False, dragmode=False if mobile else "pan",
    )
    fig.update_xaxes(automargin=True, fixedrange=mobile, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(automargin=True, side="right", fixedrange=True)
    config = es_plot_config(mobile, touch)
    legend = ("<div class='lg2'>"
              "<span><i style='background:#EF9F27'></i>Media 50</span>"
              "<span><i style='background:#378ADD'></i>Media 200</span>"
              f"<span style='color:{GREEN_HEX}'>▲ Cruce dorado</span>"
              f"<span style='color:{RED_HEX}'>▼ Cruce de la muerte</span></div>")

    sec("Gráfico de la cesta del sector", "base 100 al inicio de la ventana", "es_grafico")
    st.markdown(f"<div class='lg2'><span><i style='background:{colr}'></i>Sector</span></div>" + legend,
                unsafe_allow_html=True)
    st.plotly_chart(fig, config=config, key="es_cesta")
    if len(used) < len(tickers):
        faltan = [nm for t, nm, _, _ in IBEX35 if t in tickers and t not in used]
        st.caption("No entran en la cesta por no cotizar aún al inicio del periodo de cálculo: " + ", ".join(faltan) + ".")

    last_v, m50, m200 = float(view.iloc[-1]), ma50.iloc[-1], ma200.iloc[-1]
    ok = pd.notna(m50) and pd.notna(m200)
    dist = lambda m: f"{fmt((last_v / m - 1) * 100)}%" if pd.notna(m) else "—"  # noqa: E731
    sec("Dónde está la cesta")
    st.markdown(grid([
        card("Rendimiento en la ventana", f"{fmt(ret_w)}%", f"Desde el {view.index[0]:%d/%m/%Y}"),
        card("Media 50", fmt(m50, 1, False) if pd.notna(m50) else "—", f"Cesta {dist(m50)} respecto a ella"),
        card("Media 200", fmt(m200, 1, False) if pd.notna(m200) else "—", f"Cesta {dist(m200)} respecto a ella"),
        card("Media 50 vs 200", f"{fmt((m50 / m200 - 1) * 100)}%" if ok else "—", "Diferencia entre las dos medias"),
    ], "cards"), unsafe_allow_html=True)

    # ---- una gráfica de velas grande por empresa, ordenadas por peso
    names_by = {t: nm for t, nm, _, _ in IBEX35}
    cols_by = {t: es_col(px, t) for t in used}
    caps = {t: S[t] * float(px[cols_by[t]].iloc[-1]) for t in used}
    all_caps = sum(S[t] * float(px[es_col(px, t)].iloc[-1]) for t, *_ in IBEX35 if t in S and es_col(px, t)) or 1.0
    sec_cap = sum(caps.values()) or 1.0
    order = sorted(used, key=lambda x: caps[x], reverse=True)
    sec("Las empresas del sector", "velas con medias de 50 y 200, ordenadas por peso", "es_empresas")
    st.markdown(legend, unsafe_allow_html=True)
    ohlc = es_ohlc(tuple(order))
    sat_w = {"6M": 20, "1A": 35, "2A": 50, "3A": 60}.get(window, 35)
    for t in order:
        dfc = ohlc.get(t)
        fig_c = es_candle_fig(dfc, end, start, candles, mobile) if dfc is not None else None
        sr = dfc["Close"].loc[:end] if dfc is not None else None
        rr = (float(sr.iloc[-1]) / float(value_at(sr, start)) - 1) * 100 if sr is not None and len(sr) else None
        chip = (f"<span class='chip' style='background:{tile_color(rr, sat_w)}'>{window}: {fmt(rr)}%</span>"
                if rr is not None else "")
        st.markdown(
            f"<div class='sec' style='margin-top:1.2rem'><span class='t' style='opacity:1;font-weight:600;"
            f"font-size:1rem'>{names_by[t]}</span>"
            f"<span class='r'>{caps[t] / sec_cap * 100:.0f}% del sector · {caps[t] / all_caps * 100:.1f}% del IBEX</span>"
            f"{chip}</div>",
            unsafe_allow_html=True,
        )
        if fig_c is None:
            st.caption("No se pudieron cargar las velas de esta empresa.")
        else:
            st.plotly_chart(fig_c, config=config, key=f"es_velas_{t}")
    st.markdown(
        "<div class='note' style='text-align:center;margin-top:18px'>"
        "Pesos aproximados. Herramienta de seguimiento y aprendizaje; no es asesoramiento financiero.</div>",
        unsafe_allow_html=True,
    )


@st.fragment(run_every=1800)
def dashboard_es():
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    today = now.date()
    try:
        full = es_prices()
    except Exception as e:
        st.error(f"No se pudieron descargar los precios: {e}")
        return

    qp_period = st.query_params.get("p")
    c1, c2 = st.columns([3, 2])
    with c1:
        period = st.segmented_control(
            "Periodo", PERIODS, default=qp_period if qp_period in PERIODS else "3M", key="periodo_es"
        ) or "3M"
    with c2:
        asof = pick_date("Fecha de análisis", max(full.index[0].date() + timedelta(days=366), ES_MIN_DATE),
                         today, "fecha_es")
    px = full.loc[:pd.Timestamp(asof)]
    last = px.index[-1]
    live = last == full.index[-1]
    dpar = "" if live else f"&amp;d={asof.isoformat()}"
    if live:
        st.caption(f"Último dato de mercado: {last:%d/%m/%Y} · consultado a las {now:%H:%M}. "
                   "Precios con posible retraso de unos 15 min.")
    else:
        st.info(f"Estás viendo el panel tal como estaba el {last:%d/%m/%Y} "
                "(último cierre disponible hasta la fecha elegida), no la situación actual.")
    if asof < ES_PUIG_DATE:
        st.warning("Antes del 22/07/2024 el IBEX 35 incluía a Meliá y no a Puig. El panel usa la composición actual, "
                   "así que para esta fecha es aproximado.")
    notice = ibex_review_notice(today)
    if notice:
        st.info(notice)

    with st.spinner("Calculando los pesos de las empresas…"):
        floats = es_floats(tuple(es_rest_symbols()))
    w, kind = es_weights(full, floats)
    S = es_shares(full, w)
    members = {sector: [] for sector in ES_SECTORS}
    names, dudoso = {}, {}
    for t, name, sector, dd in IBEX35:
        members[sector].append(t)
        names[t], dudoso[t] = name, dd

    ref = ref_date(last, period)
    lv = es_levels(px, S, members, ref)
    if lv.empty or "^IBEX" not in lv.columns:
        st.error("Faltan datos de precios para este periodo. Inténtalo de nuevo en unos minutos.")
        return
    base = value_at(lv, ref)
    ret = (lv.iloc[-1] / base - 1) * 100
    ibex_ret = ret["^IBEX"]
    sectors = [x for x in ES_SECTORS if x in lv.columns]
    sat = SATURATION[period]

    # empresas: capitalización efectiva y rendimiento en el periodo
    px_ref = value_at(px, ref)
    comp = {}
    for t, name, sector, dd in IBEX35:
        c = es_col(px, t)
        if not c or t not in S:
            continue
        p1, p0 = float(px[c].iloc[-1]), px_ref[c]
        comp[t] = {"cap": S[t] * p1, "ret": (p1 / p0 - 1) * 100 if pd.notna(p0) and p0 else None}
    total_cap = sum(d["cap"] for d in comp.values()) or 1.0
    sec_w = {x: sum(comp[t]["cap"] for t in members[x] if t in comp) / total_cap * 100 for x in sectors}
    n_emp = {x: sum(1 for t in members[x] if t in comp) for x in sectors}

    def comp_rows(sector: str) -> str:
        items = sorted((t for t in members[sector] if t in comp), key=lambda t: comp[t]["cap"], reverse=True)
        sec_cap = sum(comp[t]["cap"] for t in items) or 1.0
        rows = ""
        for t in items:
            d = comp[t]
            colr = GREEN_HEX if (d["ret"] or 0) >= 0 else RED_HEX
            rtxt = f"{fmt(d['ret'])}%" if d["ret"] is not None else "—"
            rows += (f"<tr><td>{names[t]}{'*' if dudoso[t] else ''}</td>"
                     f"<td class='r'>{d['cap'] / sec_cap * 100:.0f}%</td>"
                     f"<td class='rn' style='color:{num_color(d['ret'], sat) if d['ret'] is not None else '#9CA3AF'}'>"
                     f"{rtxt}</td></tr>")
        head = f"<tr><td></td><td class='r' style='opacity:.6'>peso</td><td class='r' style='opacity:.6'>{period}</td></tr>"
        return (f"<details class='emp'><summary>▾ Empresas ({len(items)})</summary>"
                f"<table>{head}{rows}</table></details>")

    # --- mapa de calor
    def href(x: str) -> str:
        return f"?esec={ES_SECTORS.index(x)}&amp;p={period}{dpar}"

    sec("Mapa de calor por sector", "toca un sector para ver su gráfico · ▾ Empresas para ver las acciones", "es_mapa")
    trends = st.toggle("Ver tendencias (gráficas pequeñas)", value=False, key="tendencias_es")
    order = sorted(sectors, key=lambda x: ret[x], reverse=True)
    if not trends:
        tiles = [
            f"<div class='tile' style='background:{tile_color(ret[x], sat)}'>"
            f"<a class='tl' href='{href(x)}' target='_self'>"
            f"<div class='n'>{ES_SHORT[x]}</div><div class='d'>{ES_DESC[x]} · {sec_w[x]:.0f}% del IBEX</div>"
            f"<div class='bt'><span class='gp'>{n_emp[x]} empresas</span><span class='v'>{fmt(ret[x])}%</span></div>"
            f"</a>{comp_rows(x)}</div>"
            for x in order
        ]
        st.markdown(grid(tiles, "tiles"), unsafe_allow_html=True)
        swatches = "".join(f"<i style='background:{tile_color(v, sat)}'></i>"
                           for v in (-sat, -sat / 2, 0, sat / 2, sat))
        st.markdown(
            f"<div class='legend'><span>-{sat}%</span>{swatches}<span>+{sat}%</span>"
            f"<span style='width:100%'>Color máximo a partir de ±{sat}% en este periodo</span></div>",
            unsafe_allow_html=True,
        )
    else:
        hist = (lv.loc[ref:] / base - 1) * 100
        series = {c: hist[c].tolist() for c in hist.columns}
        if hist.index[0] > ref:
            series = {c: [0.0] + v for c, v in series.items()}
        same_scale = st.toggle("Misma escala para todos", value=False, key="misma_escala_es")
        flat = [v for vals in series.values() for v in vals]
        g_lo, g_hi = min(0.0, min(flat)), max(0.0, max(flat))

        def limits(x: str):
            if same_scale:
                lo_, hi_ = g_lo, g_hi
            else:
                vs = series[x] + series["^IBEX"]
                lo_, hi_ = min(vs), max(vs)
            pad = (hi_ - lo_) * 0.1 or 1.0
            return lo_ - pad, hi_ + pad

        tiles = []
        for x in order:
            colr = GREEN_HEX if ret[x] >= 0 else RED_HEX
            lo, hi = limits(x)
            uri = sparkline_uri(series[x], series["^IBEX"], lo, hi, colr)
            tiles.append(
                "<div class='tile' style='background:rgba(128,128,128,.12)'>"
                f"<a class='tl' href='{href(x)}' target='_self'>"
                f"<div class='n'>{ES_SHORT[x]}</div><div class='d'>{ES_DESC[x]} · {sec_w[x]:.0f}% del IBEX</div>"
                f"<img class='spark' src='{uri}' alt='Tendencia de {ES_SHORT[x]}'/>"
                f"<div class='bt'><span class='gp'>{n_emp[x]} empresas</span>"
                f"<span class='v' style='color:{colr}'>{fmt(ret[x])}%</span></div></a>{comp_rows(x)}</div>"
            )
        st.markdown(grid(tiles, "tiles"), unsafe_allow_html=True)
        escala = ("Todas comparten la misma escala vertical." if same_scale else
                  "Cada gráfica tiene su propia escala vertical: compara la forma y mira el porcentaje para la magnitud.")
        st.markdown(
            "<div class='legend'><span style='width:100%'>Cada línea muestra lo que ha subido o bajado el sector "
            "desde el inicio del periodo (empieza en 0 %, línea discontinua). Línea gris: IBEX 35. "
            f"{escala}</span></div>",
            unsafe_allow_html=True,
        )
    est_mass = sum(v for t, v in w.items() if kind.get(t) == "estimado")
    n_cal = sum(1 for k in kind.values() if k in ("oficial", "BME"))
    st.caption(f"Pesos aproximados: {n_cal} de 35 empresas calibradas con datos oficiales (Amundi 30/11/2026 y BME "
               f"19/12/2025); el resto, estimado (≈ {est_mass:.0f} % del índice). Se usa la composición actual del "
               "IBEX también para fechas pasadas. * sector por verificar.")
    try:
        wt, wasof = wiki_ibex()
        ours = {t for t, *_ in IBEX35}
        only_w, only_o = sorted(set(wt) - ours), sorted(ours - set(wt))
        if len(wt) >= 30 and not only_w and not only_o:
            st.caption(f"Composición contrastada: coincide con la lista de Wikipedia (tabla de «{wasof or 'sin fecha'}») "
                       "y con el histórico de BME, que no recoge cambios desde el 22/07/2024 (consultado hasta "
                       "septiembre de 2026).")
        elif len(wt) >= 30:
            st.warning("La lista de Wikipedia difiere de la del panel. Solo en Wikipedia: "
                       + (", ".join(only_w) or "ninguna") + ". Solo en el panel: " + (", ".join(only_o) or "ninguna")
                       + ". Puede ser un cambio reciente del IBEX (o un retraso o error de Wikipedia): conviene revisarlo.")
    except Exception:
        pass

    sec("Rendimiento acumulado por sector", "todos desde 0 % al inicio del periodo", "es_perf")
    perf_mode_es = st.segmented_control("Líneas", ["Destacados", "Todos"], default="Destacados",
                                        key="perf_modo_es", label_visibility="collapsed") or "Destacados"
    p_es = (lv.loc[ref:] / base - 1) * 100
    if p_es.index[0] > ref:
        p_es = pd.concat([pd.DataFrame([[0.0] * len(p_es.columns)], index=[ref], columns=p_es.columns), p_es])
    fig_pe, legend_pe = perf_fig(p_es, {**ES_SHORT, "^IBEX": "IBEX 35"}, "^IBEX", perf_mode_es, is_mobile(), None)
    st.markdown(legend_pe, unsafe_allow_html=True)
    st.plotly_chart(fig_pe, config=es_plot_config(is_mobile(), False), key="perf_es")

    rel = {x: ret[x] - ibex_ret for x in sectors}
    left, right = st.columns([3, 2], gap="large")
    with left:
        sec("Fuerza relativa frente al IBEX 35", "", "es_fuerza",
            chip=f"<span class='chip' style='background:{tile_color(ibex_ret, sat)}'>IBEX 35: {fmt(ibex_ret)}%</span>")
        mx = max(abs(v) for v in rel.values()) or 1
        rows = ""
        for x in sorted(sectors, key=rel.get, reverse=True):
            v = rel[x]
            colr = GREEN_HEX if v >= 0 else RED_HEX
            bar = f"<div class='bar' style='width:{abs(v) / mx * 100:.0f}%;background:{colr}'></div>"
            rows += (f"<div class='row'><div class='n'>{ES_SHORT[x]}</div><div class='track'>"
                     f"<div class='half l'>{bar if v < 0 else ''}</div>"
                     f"<div class='half'>{bar if v >= 0 else ''}</div></div>"
                     f"<div class='val' style='color:{colr}'>{fmt(v)} pp</div></div>")
        st.markdown(rows + "<div class='note'>Diferencia con el IBEX 35 en puntos porcentuales (pp)</div>",
                    unsafe_allow_html=True)
    with right:
        sec("Estado de cada sector", "", "es_estado")
        st_now = sector_states(lv, period, keys=sectors, bench="^IBEX")
        states = {"Liderando": [], "Debilitándose": [], "Mejorando": [], "Rezagados": []}
        for x in sorted(sectors, key=rel.get, reverse=True):
            states[st_now[x]].append(ES_SHORT[x])
        desc = {"Liderando": "Fuertes y acelerando", "Debilitándose": "Fuertes, pero frenan",
                "Mejorando": "Flojos, pero recuperan", "Rezagados": "Débiles y sin impulso"}
        boxes = [
            f"<div class='ph'><div class='t'>{k}</div><div class='s'>{desc[k]}</div>"
            + ("".join(f"<p>{x}</p>" for x in names_) or "<p style='opacity:.5'>Ninguno</p>") + "</div>"
            for k, names_ in states.items()
        ]
        st.markdown(grid(boxes), unsafe_allow_html=True)

    st.markdown(
        "<div class='note' style='text-align:center;margin-top:18px'>"
        "Modo España en construcción: faltan el contexto macro, la vista de ciclo, la página de cada empresa y "
        "«ver qué pasó después». Herramienta de seguimiento y aprendizaje; no es asesoramiento financiero.</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- enrutado
st.markdown(CSS, unsafe_allow_html=True)
_sector = st.query_params.get("sector")
if st.query_params.get("diag") == "ibex":
    ibex_diag()
elif st.query_params.get("esec") in [str(i) for i in range(len(ES_SECTORS))]:
    detail_es(int(st.query_params.get("esec")))
elif _sector in TICKERS:
    detail(_sector)
else:
    _m_default = "España (IBEX 35)" if st.query_params.get("m") == "es" else "EE. UU. (S&P 500)"
    market = st.segmented_control(
        "Mercado", ["EE. UU. (S&P 500)", "España (IBEX 35)"], default=_m_default,
        label_visibility="collapsed", key="mercado"
    ) or _m_default
    if market.startswith("España"):
        st.markdown("### Sectores del IBEX 35")
        dashboard_es()
    else:
        st.markdown("### Sectores del S&P 500")
        dashboard()
    resources()
