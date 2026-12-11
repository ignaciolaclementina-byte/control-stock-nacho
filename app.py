"""
Control de Depósito Inteligente — La Clementina S.A.
Versión PRO: auth, transferencias, valorización, rotación,
             reportes, email, importación incremental, PDF.

Dependencias adicionales (instalar si no están):
    pip install streamlit pandas plotly numpy opencv-python pillow openpyxl
    pip install reportlab          # PDF reports (opcional)
    # Para PostgreSQL (opcional):
    # pip install psycopg2-binary
    # Setear variable de entorno DATABASE_URL=postgresql://...
"""

import streamlit as st
import pandas as pd
import sqlite3
import os
import re as _re
from datetime import datetime, timedelta, timezone

# Zona horaria Argentina (UTC-3) — el servidor corre en UTC
_ART = timezone(timedelta(hours=-3))
def now_ar() -> datetime:
    """now_ar() en hora Argentina (UTC-3)."""
    return datetime.now(_ART).replace(tzinfo=None)
import plotly.express as px
import plotly.graph_objects as go
import numpy as np
import io
from PIL import Image
import urllib.parse
import hashlib
import time as _time
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import difflib

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors as rl_colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

# ─────────────────────────────────────────────────────────────────────────────
# 1. CONFIGURACIÓN DE PÁGINA Y CSS
# ─────────────────────────────────────────────────────────────────────────────

# Escribir config.toml con dark mode LC si no existe o está desactualizado
_cfg_dir  = os.path.join(os.path.dirname(__file__), ".streamlit")
_cfg_file = os.path.join(_cfg_dir, "config.toml")
_cfg_content = """[theme]
base = "dark"
primaryColor = "#F5A800"
backgroundColor = "#0E1117"
secondaryBackgroundColor = "#1C2333"
textColor = "#FAFAFA"
font = "sans serif"
"""
try:
    os.makedirs(_cfg_dir, exist_ok=True)
    _write_cfg = True
    if os.path.exists(_cfg_file):
        with open(_cfg_file, "r", encoding="utf-8") as _f:
            _write_cfg = _f.read().strip() != _cfg_content.strip()
    if _write_cfg:
        with open(_cfg_file, "w", encoding="utf-8") as _f:
            _f.write(_cfg_content)
except Exception:
    pass

st.set_page_config(
    page_title="La Clementina — Control de Depósito",
    page_icon="🌿",
    layout="wide"
)

# Colores corporativos LC
_LC_YELLOW = "#F5A800"
_LC_NAVY   = "#3D4E6B"
_LC_LIGHT  = "#FFF8E7"

st.markdown(f"""
<style>
/* ── Forzar dark mode en toda la app ── */
html, body, [data-testid="stAppViewContainer"],
[data-testid="stHeader"], .main, .block-container {{
    background-color: #0E1117 !important;
    color: #FAFAFA !important;
}}
[data-testid="stToolbar"]  {{ background-color: #0E1117 !important; }}
[data-testid="stDecoration"] {{ display: none; }}
section[data-testid="stSidebar"] {{ background-color: #1C2333 !important; }}

/* Expanders */
details, [data-testid="stExpander"] > div:first-child {{
    background-color: #1C2333 !important;
    border: 1px solid #2D3748 !important;
    border-radius: 8px !important;
}}

/* Métricas */
[data-testid="metric-container"] {{
    background-color: #1C2333 !important;
    border: 1px solid #2D3748 !important;
    border-radius: 8px !important;
    padding: 12px !important;
}}

/* ── Solo elementos HTML custom — */

/* Botones LC */
.stButton>button{{
    width:100%;border-radius:8px;font-weight:bold;height:3em;
    background:{_LC_NAVY};color:white;border:none;
}}
.stButton>button:hover{{background:{_LC_YELLOW};color:{_LC_NAVY}}}

/* Tabs acento LC */
.stTabs [data-baseweb="tab-list"] {{border-bottom:3px solid {_LC_YELLOW}!important}}
.stTabs [aria-selected="true"]    {{color:{_LC_YELLOW}!important;font-weight:700!important}}

/* Header LC */
.lc-header {{
    background:linear-gradient(135deg,{_LC_NAVY} 0%,#1a2540 100%);
    padding:14px 24px;border-radius:12px;margin-bottom:16px;
    display:flex;align-items:center;gap:18px;
    box-shadow:0 4px 20px rgba(0,0,0,.4);border:1px solid #2D3748;
}}
.lc-header-title {{color:white;font-size:1.35rem;font-weight:800;margin:0}}
.lc-header-sub   {{color:{_LC_YELLOW};font-size:.82rem;font-weight:600;margin:2px 0 0}}
.lc-badge        {{background:{_LC_YELLOW};color:{_LC_NAVY};font-weight:800;
                   padding:4px 10px;border-radius:6px;font-size:.75rem}}

/* Cards de stock */
.stock-card   {{
    padding:18px;border-radius:14px;margin-bottom:12px;
    border:1px solid #2D3748;position:relative;
    box-shadow:0 6px 20px rgba(0,0,0,.4);
}}
.card-normal  {{
    background:linear-gradient(145deg,#1a2a1a 0%,#1C2333 60%);
    border-left:6px solid #38a169;
}}
.card-low     {{
    background:linear-gradient(145deg,#2a2010 0%,#1C2333 60%);
    border-left:6px solid {_LC_YELLOW};
}}
.card-warning {{
    background:linear-gradient(145deg,#2a1010 0%,#1C2333 60%);
    border-left:6px solid #e53e3e;
}}
.stock-title  {{font-size:.95rem;color:#E2E8F0;font-weight:700;margin-bottom:8px;
                line-height:1.2;min-height:2.4em}}
.stock-value  {{font-size:1.75rem;color:#FAFAFA;font-weight:900;display:block;letter-spacing:-.5px}}
.stock-unit   {{font-size:.8rem;color:#A0AEC0;font-weight:400}}
.stock-info   {{margin-top:10px;padding-top:8px;border-top:1px solid #2D3748;
                font-size:.8rem;color:#A0AEC0}}
.label-blue   {{background:#1a365d;color:#90cdf4;padding:2px 6px;border-radius:4px;font-weight:bold}}
.label-orange {{background:#2d1e0a;color:{_LC_YELLOW};padding:2px 6px;border-radius:4px;font-weight:bold}}

/* Barra de progreso en cards */
.stock-progress-wrap {{
    background:#2D3748;border-radius:99px;height:7px;margin:8px 0 4px;overflow:hidden;
}}
.stock-progress-bar {{
    height:7px;border-radius:99px;
}}

/* Zebra en tablas nativas */
[data-testid="stDataFrame"] tr:nth-child(even) td {{
    background:rgba(255,255,255,.03) !important;
}}

/* KPI bar fija superior */
.kpi-topbar {{
    display:flex;gap:12px;padding:10px 18px;
    background:linear-gradient(90deg,{_LC_NAVY} 0%,#1a2540 100%);
    border-radius:10px;margin-bottom:14px;border:1px solid #2D3748;
    flex-wrap:wrap;align-items:center;
}}
.kpi-topbar-item {{
    display:flex;flex-direction:column;align-items:center;
    padding:0 14px;border-right:1px solid #2D3748;
}}
.kpi-topbar-item:last-child {{border-right:none}}
.kpi-topbar-val  {{font-size:1.4rem;font-weight:900;color:#FAFAFA}}
.kpi-topbar-lbl  {{font-size:.65rem;color:#A0AEC0;text-transform:uppercase;letter-spacing:.5px}}
.kpi-topbar-val.kpi-red   {{color:#fc8181}}
.kpi-topbar-val.kpi-yellow{{color:{_LC_YELLOW}}}
.kpi-topbar-val.kpi-green {{color:#68d391}}

/* Badges */
.neg-badge  {{display:inline-block;background:#e53e3e;color:white;font-size:.65rem;
              padding:1px 6px;border-radius:8px;font-weight:bold;margin-left:4px;vertical-align:middle}}
.comp-badge {{display:inline-block;background:{_LC_YELLOW};color:{_LC_NAVY};font-size:.65rem;
              padding:1px 6px;border-radius:8px;font-weight:bold;margin-left:4px;vertical-align:middle}}
.venc-badge {{display:inline-block;background:#6b46c1;color:white;font-size:.65rem;
              padding:1px 6px;border-radius:8px;font-weight:bold;margin-left:4px;vertical-align:middle}}

/* Login */
.login-box {{max-width:400px;margin:80px auto;padding:30px;background:#1C2333;
             border-radius:16px;box-shadow:0 8px 30px rgba(0,0,0,.4);border:1px solid #2D3748}}

/* Semáforos */
.semaforo-verde    {{background:#1a2e1a;border-left:6px solid #38a169;padding:8px 14px;border-radius:6px;margin:3px 0}}
.semaforo-amarillo {{background:#2d2010;border-left:6px solid {_LC_YELLOW};padding:8px 14px;border-radius:6px;margin:3px 0}}
.semaforo-rojo     {{background:#2d1212;border-left:6px solid #e53e3e;padding:8px 14px;border-radius:6px;margin:3px 0}}
.semaforo-label    {{font-weight:700;font-size:.85rem;color:#FAFAFA}}

/* Otros */
.projeccion-card {{background:#1C2333;border:1px solid #2D3748;border-radius:8px;padding:12px;margin:4px 0}}
.remito-box      {{background:#1C2333;border:2px solid {_LC_NAVY};border-radius:10px;padding:20px}}
.seccion-titulo  {{color:{_LC_YELLOW};font-weight:800;border-bottom:3px solid {_LC_YELLOW};
                   padding-bottom:4px;margin-bottom:12px}}
.presupuesto-item {{background:#1C2333;border-left:4px solid {_LC_YELLOW};
                    padding:8px 12px;margin:4px 0;border-radius:4px;font-size:.9rem;color:#FAFAFA}}

/* ── MOBILE ── */
@media (max-width:768px) {{
    /* Contenedor sin márgenes en mobile */
    .block-container {{
        padding-left: 0.4rem !important;
        padding-right: 0.4rem !important;
        padding-top: 0.4rem !important;
    }}
    /* Header compacto */
    .lc-header {{ padding:8px 12px; gap:10px; }}
    .lc-header-title {{ font-size:1rem; }}
    .lc-header-sub {{ font-size:.72rem; }}
    /* Cards texto */
    .stock-card {{ padding:10px; margin-bottom:8px; }}
    .stock-title {{ font-size:.82rem; min-height:auto; }}
    .stock-value {{ font-size:1.25rem; }}
    /* KPI bar en mobile: items más pequeños */
    .kpi-topbar {{ gap:6px; padding:8px 10px; }}
    .kpi-topbar-item {{ padding:0 8px; }}
    .kpi-topbar-val {{ font-size:1.1rem; }}
    .kpi-topbar-lbl {{ font-size:.58rem; }}
    /* Tabs: scroll horizontal en mobile */
    .stTabs [data-baseweb="tab-list"] {{
        overflow-x: auto !important;
        flex-wrap: nowrap !important;
        -webkit-overflow-scrolling: touch;
    }}
    .stTabs [data-baseweb="tab"] {{
        font-size: 0.7rem !important;
        padding-left: 6px !important;
        padding-right: 6px !important;
        white-space: nowrap !important;
    }}
    /* Métricas apiladas */
    [data-testid="metric-container"] {{ padding: 6px 8px !important; }}
    /* Botones full width */
    .stButton>button {{ height:2.6em; font-size:.85rem; }}
}}

/* ── MAXIMIZAR PANTALLA ── */
/* Reducir padding lateral del contenedor principal */
.block-container {{
    padding-top: 0.8rem !important;
    padding-left: 1rem !important;
    padding-right: 1rem !important;
    padding-bottom: 0.5rem !important;
    max-width: 100% !important;
}}
/* Ocultar menú hamburguesa, footer y barra de deploy */
#MainMenu, footer, [data-testid="stToolbar"],
[data-testid="stDeployButton"], .stDeployButton {{
    display: none !important;
}}
/* Ocultar decoración superior */
[data-testid="stDecoration"] {{ display: none !important; }}
/* Header nativo de Streamlit ocupa menos espacio */
[data-testid="stHeader"] {{
    height: 0 !important;
    min-height: 0 !important;
}}
/* Tabs: labels compactos, dos filas si no entran */
.stTabs [data-baseweb="tab"] {{
    padding-top: 5px !important;
    padding-bottom: 5px !important;
    padding-left: 8px !important;
    padding-right: 8px !important;
    font-size: 0.75rem !important;
    white-space: nowrap !important;
}}
/* Métricas más compactas */
[data-testid="metric-container"] {{
    padding: 8px 10px !important;
}}
/* DataFrames: altura máxima por defecto más generosa */
[data-testid="stDataFrame"] > div {{
    border-radius: 8px !important;
}}
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# 1b. MAPA DE CATEGORÍAS DE PRODUCTOS
# ─────────────────────────────────────────────────────────────────────────────
CATEGORIAS_PRODUCTOS = {
    # HERBICIDAS
    "2 4  D ETHIL EXIL X 20 LTS (LV89 - TORNADO)":         "Herbicida",
    "2 4 D MICRO EMULSION 30% (PAMPA/BANDA AZUL)":          "Herbicida",
    "2 4 D POWERSPRAY LV X 20 LTS":                         "Herbicida",
    "2 4-D ENLIST CORTEVA X 20 LTS":                        "Herbicida",
    "2 4-D NO VOLATIL (DEDALO ELITE - RAMEX)":              "Herbicida",
    "ADENGO X 5":                                           "Herbicida",
    "ATRANEX 90 WG X 15":                                   "Herbicida",
    "ATRAZINA GRANULADA  90 x 10":                          "Herbicida",
    "BENAZOLIN 50 % X 10 (DASEN SC)":                       "Herbicida",
    "BRODAL x 5":                                           "Herbicida",
    "CAPAZ (SULFENTRAZONE)":                                "Herbicida",
    "CHUCARO X 5 LT":                                       "Herbicida",
    "CLETODIM 24% (ARROW )":                                "Herbicida",
    "CLETODIM 36% x 10 (LATIUM SUPER)":                    "Herbicida",
    "CLETODIM GENERICO  24% X 20 LTS":                     "Herbicida",
    "DASEN PLUS X 20 (BENAZOLIN + FOMESAFEN)":             "Herbicida",
    "DICAMBA":                                              "Herbicida",
    "DICAMBA (ELITE)":                                      "Herbicida",
    "DICLOSULAM GENERICO X 500 grs (MORRIGAN)":            "Herbicida",
    "DICLOSULAM x 500 grs (BIGUA)":                        "Herbicida",
    "DIQUAT 20% SL":                                        "Herbicida",
    "DIQUAT SC x 20":                                       "Herbicida",
    "FIERCE X 5 LTS":                                       "Herbicida",
    "FINESSE":                                              "Herbicida",
    "FLUMIOXAZIN GENERICO 48% x 5":                        "Herbicida",
    "FLUROXYPIR  (TOMAHAWK X 1)":                          "Herbicida",
    "FOMESAFEN X 20":                                       "Herbicida",
    "GALIL X 5 LTS":                                        "Herbicida",
    "GLUFOSINATO AMONIO 20% X 20 LTS":                     "Herbicida",
    "HALOXIFOP 81% X 5":                                    "Herbicida",
    "HALOXIFOP R 54 %":                                     "Herbicida",
    "HEAT X 350 GRS":                                       "Herbicida",
    "IMAZETHAPYR X 20 LTS":                                 "Herbicida",
    "LAUDIS x 5":                                           "Herbicida",
    "LONTREL X 5":                                          "Herbicida",
    "MAYORAL":                                              "Herbicida",
    "METRIBUZIN 48% (X 5 - 10 LTS)":                       "Herbicida",
    "METSULFURON 60% x 100 grs":                           "Herbicida",
    "NICOSULFURON 24% X 5":                                 "Herbicida",
    "PARAQUAT":                                             "Herbicida",
    "PERCUTOR WG X 1.800 KGS":                             "Herbicida",
    "PICLORAM  24% X 5 (PASO 24 - GRUMMAN)":               "Herbicida",
    "PICLORAM 27,8% X 5 (TORAM)":                          "Herbicida",
    "PIRAFLUFEN (STAGGER X 1LT)":                          "Herbicida",
    "PRODIGIO X 5 LTS":                                     "Herbicida",
    "PUCARA":                                               "Herbicida",
    "PYROXASULFONE WG X 5 KGS":                            "Herbicida",
    "RIALFA LIQ":                                           "Herbicida",
    "ROUND UP CONTROL MAX":                                 "Herbicida",
    "ROUND UP TOP x 20":                                    "Herbicida",
    "S METOLACLOR":                                         "Herbicida",
    "SENCOREX 48 X 10 LT (METRIBUZIN 48%)":               "Herbicida",
    "TERBUTILAZINA 50 SC X 20 LTS":                        "Herbicida",
    "TOPGROUND":                                            "Herbicida",
    "YAMATO TOP X 5":                                       "Herbicida",
    "ZETHAMAX X 5 LTS (FLUMIOXAZIM + IMAZETAPIR)":         "Herbicida",
    # FUNGICIDAS
    "AMISTAR X TRA (GENERICO)":                            "Fungicida",
    "CRIPTON SC X 5":                                       "Fungicida",
    "CRIPTON XPRO SC X 10":                                 "Fungicida",
    "EMINENT X 1 LT":                                       "Fungicida",
    "EUROFIT x 5 LTS":                                      "Fungicida",
    "FULLTECMAX X 1 LT":                                    "Fungicida",
    "GEMMIT TOP X 1 LT (SUMISOYA TOP)":                    "Curasemilla/Inoculante",
    "LIGATE X 1 KG":                                        "Fungicida",
    "SIGNUM 305":                                           "Fungicida",
    "TAISEI x 2 lts":                                       "Fungicida",
    "FOSFITO DE POTASIO x 5":                              "Fungicida",
    # INSECTICIDAS
    "ABAMECTINA 3.6% X 5":                                 "Insecticida",
    "ACTELLIC PLUS PACK 2x1":                              "Insecticida",
    "AMPLIGO-ZARIVA  X 1":                                 "Insecticida",
    "BELT 480 SC X 1LT":                                    "Insecticida",
    "BIFENTRIN 25% X 5":                                    "Insecticida",
    "CLORANTRANILIPROLE X 1 (AMICOR-SHENZI)":             "Insecticida",
    "CLORANTRANILIPROLE X 1 LT -CARTADO - CLORAN PRO":    "Insecticida",
    "CORAGEN X 1":                                          "Insecticida",
    "IDATEN (Fluxametamida 10,3% EC) X 5 LTS":            "Insecticida",
    "IMIDACLOPRID 60% X 5 LTS":                            "Insecticida",
    "IMIDACLOPRID 60% x 1 Lts":                            "Insecticida",
    "LAMBDA MICROEMULSION 25 % X 1 LT":                   "Insecticida",
    "LAMBDA MICROENCAPSULADA 25% x 1":                    "Insecticida",
    "SOLOMON X 5":                                          "Insecticida",
    "STARKLE X 1,700 KGS":                                 "Insecticida",
    # CURASEMILLAS / INOCULANTES
    "ACCELERON CEREALES":                                   "Curasemilla/Inoculante",
    "ECO RIZO SPRAY x 1":                                   "Curasemilla/Inoculante",
    "FERTIACTYIL LEGUMINOSA":                              "Curasemilla/Inoculante",
    "PACK RIZODERMA 206":                                   "Curasemilla/Inoculante",
    "RIZO PACK 205":                                        "Curasemilla/Inoculante",
    "RIZO SPRAY ANTIESPUMA X 1caja de 10 lts":            "Curasemilla/Inoculante",
    "RIZO SPRAY CORRECTOR x 1":                            "Curasemilla/Inoculante",
    "RIZO SPRAY EXTREMO":                                   "Curasemilla/Inoculante",
    "RIZO SPRAY INTEGRUM X 10":                            "Curasemilla/Inoculante",
    "RIZO SPRAY SULFO DRY x 5 KGS":                       "Curasemilla/Inoculante",
    "RIZODERMA 206 TMX":                                    "Curasemilla/Inoculante",
    "RIZOPOWER Z X 5":                                      "Curasemilla/Inoculante",
    "RIZOSIL":                                              "Curasemilla/Inoculante",
    "RIZOSPRAY ZEN X 5 LTS":                               "Curasemilla/Inoculante",
    "SUMISOYA  FLOW (NYAMBI-NOZOMY)":                      "Curasemilla/Inoculante",
    "YaraAmplix NRHIZO":                                    "Curasemilla/Inoculante",
    # FERTILIZANTES / FOLIARES
    "BIOZYME X 10 LTS":                                     "Fertilizante/Foliar",
    "FERTIACTYL GRAMINEAS":                                 "Fertilizante/Foliar",
    "FERTIACTYL GZ X 10":                                   "Fertilizante/Foliar",
    "FERTILEADER POS X 10":                                 "Fertilizante/Foliar",
    "NUTRITION GROW X 5 LTS":                              "Fertilizante/Foliar",
    "OPTIMIZER X 10":                                       "Fertilizante/Foliar",
    "TOP ZINC MAX":                                         "Fertilizante/Foliar",
    "TROPBIO PRO (PROTEINA) X 0,500 KGS":                 "Fertilizante/Foliar",
    "VITAGROW TS x 1 lt":                                   "Fertilizante/Foliar",
    "VITAGROW X 1 KG":                                      "Fertilizante/Foliar",
    "YaraVita CROPLIFT BIO X 10 LT":                       "Fertilizante/Foliar",
    # COADYUVANTES
    "ALQUIMIA X 10 LTS (COMPATIBILIZADOR)":               "Coadyuvante",
    "ANTIDERIVA X 1 LT":                                    "Coadyuvante",
    "BREAK THRU MSO - MAX X 10":                           "Coadyuvante",
    "BREAK THRU X 1":                                       "Coadyuvante",
    "COMPATIBILIZADOR  MEZCLA OPTIMIIX":                   "Coadyuvante",
    "LIMIPIADOR DE TANQUE OMEGA":                          "Coadyuvante",
    "TROP CS  Corrector PH x 1 lt":                        "Coadyuvante",
    "TROP L PLUS LIMPIADOR DE TANQUES x 1LT":             "Coadyuvante",
    "TROPGREEN X 1 LT (ANTIDERIVA)":                       "Coadyuvante",
    # FUMIGANTES
    "FOSFURO DE ALUMINIO (frasco)":                        "Fumigante",
    "FOSFURO DE ALUMINIO (tubos)":                         "Fumigante",
}
_CATS_ORDEN = ["Todos", "Herbicida", "Fungicida", "Insecticida",
               "Curasemilla/Inoculante", "Fertilizante/Foliar", "Coadyuvante", "Fumigante"]

# ─────────────────────────────────────────────────────────────────────────────
# 2. CAPA DE DATOS — SQLite (local/dev) o PostgreSQL/Supabase (producción)
#    Configurar: st.secrets["DATABASE_URL"] = "postgresql://user:pass@host/db"
#    o variable de entorno DATABASE_URL en Streamlit Cloud Settings → Secrets
# ─────────────────────────────────────────────────────────────────────────────

def _get_db_url() -> str:
    try:
        return st.secrets.get("DATABASE_URL", "") or ""
    except Exception:
        return os.environ.get("DATABASE_URL", "")

_DB_URL     = _get_db_url()
IS_POSTGRES = bool(_DB_URL and "postgres" in _DB_URL.lower())

# Reglas de conflicto para INSERT OR REPLACE / INSERT OR IGNORE → PostgreSQL
_UPSERT_CONF = {
    "metadata":         ["clave"],
    "usuarios":         ["username"],
    "metas_campana":    ["campana", "vendedor", "producto"],
    "cartera_clientes": ["vendedor", "cliente", "campana"],
    "productos_foco":   ["campana", "producto"],
}
_IGNORE_CONF = {
    "productos":      ["nombre"],
    "productos_foco": ["campana", "producto"],
}
_OR_REPLACE_RE = _re.compile(
    r"INSERT\s+OR\s+REPLACE\s+INTO\s+(\w+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]+)\)",
    _re.IGNORECASE | _re.DOTALL,
)
_OR_IGNORE_RE = _re.compile(
    r"INSERT\s+OR\s+IGNORE\s+INTO\s+(\w+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]+)\)",
    _re.IGNORECASE | _re.DOTALL,
)

def _adapt_pg(sql: str) -> str:
    """Traduce SQL SQLite → PostgreSQL: placeholders y variantes INSERT."""
    sql = sql.replace("?", "%s")
    m = _OR_REPLACE_RE.match(sql.strip())
    if m:
        table = m.group(1).strip()
        cols  = [c.strip() for c in m.group(2).split(",")]
        ph    = m.group(3).strip()
        conf  = _UPSERT_CONF.get(table)
        if conf:
            sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in conf)
            sql  = (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph}) "
                    f"ON CONFLICT ({', '.join(conf)}) DO UPDATE SET {sets}")
    m2 = _OR_IGNORE_RE.match(sql.strip())
    if m2:
        table = m2.group(1).strip()
        cols  = [c.strip() for c in m2.group(2).split(",")]
        ph    = m2.group(3).strip()
        conf  = _IGNORE_CONF.get(table, [])
        ct    = f"ON CONFLICT ({', '.join(conf)}) DO NOTHING" if conf else "ON CONFLICT DO NOTHING"
        sql   = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph}) {ct}"
    return sql


class _Cur:
    """Cursor normalizado que adapta SQL según el backend."""
    __slots__ = ("_c", "_pg")

    def __init__(self, raw_cursor, pg: bool):
        self._c  = raw_cursor
        self._pg = pg

    def execute(self, sql: str, params=None):
        sql = _adapt_pg(sql) if self._pg else sql
        if params is not None:
            self._c.execute(sql, list(params) if isinstance(params, tuple) else params)
        else:
            self._c.execute(sql)
        return self

    def executemany(self, sql: str, seq):
        sql = _adapt_pg(sql) if self._pg else sql
        self._c.executemany(sql, seq)

    def fetchone(self):  return self._c.fetchone()
    def fetchall(self):  return self._c.fetchall()
    def __iter__(self):  return iter(self._c)

    @property
    def description(self): return self._c.description
    @property
    def rowcount(self):    return self._c.rowcount


class _DB:
    """Conexión unificada: sqlite3 o psycopg2 según DATABASE_URL."""

    def __init__(self):
        if IS_POSTGRES:
            import psycopg2
            url = _DB_URL.replace("postgres://", "postgresql://", 1)
            try:
                self._raw = psycopg2.connect(url, connect_timeout=8)
                self._raw.autocommit = True
                self._pg  = True
            except Exception as _pg_err:
                import streamlit as _st_warn
                if not _st_warn.session_state.get("_supabase_warn_shown"):
                    _st_warn.warning(
                        f"⚠️ Supabase no disponible ({_pg_err.__class__.__name__}). "
                        "Usando base de datos local (SQLite). Los datos no se sincronizarán hasta que Supabase vuelva.",
                        icon="🗄️",
                    )
                    _st_warn.session_state["_supabase_warn_shown"] = True
                self._raw = sqlite3.connect("stock_agroquimicos.db", check_same_thread=False)
                self._pg  = False
        else:
            self._raw = sqlite3.connect("stock_agroquimicos.db", check_same_thread=False)
            self._pg  = False

    _last_ping = 0.0

    def cursor(self) -> _Cur:
        return _Cur(self._raw.cursor(), self._pg)

    def execute(self, sql: str, params=()):
        cur = self.cursor()
        cur.execute(sql, params if params else None)
        return cur

    def commit(self):
        # Con autocommit=True en PostgreSQL, cada statement se commitea solo
        if not self._pg:
            self._raw.commit()
    def close(self):
        # En PostgreSQL usamos conexión cacheada — no cerrar
        if not self._pg:
            self._raw.close()

    def __enter__(self): return self
    def __exit__(self, *_):
        try:    self.commit()
        except: pass
        self.close()


@st.cache_resource
def _get_cached_db() -> _DB:
    """Conexión única reutilizable (PostgreSQL connection pooling)."""
    return _DB()

def conectar_db() -> _DB:
    if IS_POSTGRES:
        db = _get_cached_db()
        # Reconectar si la conexión se cerró o si quedó cacheado el fallback a SQLite
        try:
            if not db._pg:
                raise RuntimeError("fallback sqlite cacheado")
            _now = _time.time()
            if _now - db._last_ping > 30:
                db._raw.cursor().execute("SELECT 1")
                db._last_ping = _now
        except Exception:
            _get_cached_db.clear()
            db = _get_cached_db()
        return db
    return _DB()


def _assert_pg(conn) -> None:
    """Corta imports batch si Supabase está configurado pero la conexión cayó a SQLite."""
    if IS_POSTGRES and not conn._pg:
        raise RuntimeError(
            "Supabase no disponible: importación cancelada para no guardar en la "
            "base SQLite temporal. Reintentá en unos minutos."
        )


def _rsql(sql: str, conn, params=None) -> pd.DataFrame:
    """Ejecuta SQL y devuelve DataFrame. Usa cursor directo en PostgreSQL."""
    raw = conn._raw if isinstance(conn, _DB) else conn
    pg  = (conn._pg if isinstance(conn, _DB) else False) or IS_POSTGRES
    if pg and params:
        sql = sql.replace("?", "%s")
    try:
        if pg:
            # PostgreSQL: cursor directo (evita deprecation de pd.read_sql_query con psycopg2)
            cur = raw.cursor()
            cur.execute(sql, list(params) if params else None)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
            return pd.DataFrame(rows, columns=cols)
        else:
            if params:
                return pd.read_sql_query(sql, raw, params=list(params))
            return pd.read_sql_query(sql, raw)
    except Exception:
        return pd.DataFrame()


def _changes(conn, cur) -> int:
    """Filas afectadas por último INSERT OR IGNORE."""
    if IS_POSTGRES:
        return cur.rowcount if cur else 0
    row = conn._raw.execute("SELECT changes()").fetchone()
    return row[0] if row else 0


def inicializar_db():
    conn = conectar_db()
    c    = conn.cursor()
    _pk  = "SERIAL PRIMARY KEY" if IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"

    for ddl in [
        f"""CREATE TABLE IF NOT EXISTS productos (
            id_producto       {_pk},
            nombre            TEXT NOT NULL UNIQUE,
            unidad            TEXT NOT NULL,
            codigo            TEXT,
            fecha_vencimiento TEXT,
            precio_unitario   REAL DEFAULT 0,
            moneda_precio     TEXT DEFAULT 'USD',
            proveedor         TEXT DEFAULT 'Bayer/Monsanto'
        )""",
        f"""CREATE TABLE IF NOT EXISTS movimientos (
            id_movimiento   {_pk},
            fecha_hora      TEXT NOT NULL,
            tipo_movimiento TEXT NOT NULL,
            id_producto     INTEGER NOT NULL,
            cantidad        REAL NOT NULL,
            lote            TEXT,
            referencia      TEXT,
            deposito        TEXT,
            origen          TEXT,
            anulado         INTEGER DEFAULT 0,
            usuario         TEXT DEFAULT ''
        )""",
        f"""CREATE TABLE IF NOT EXISTS entregas (
            id_entrega        {_pk},
            hoja              TEXT,
            rto               TEXT,
            dia_recibido      TEXT,
            cliente           TEXT,
            deposito          TEXT,
            cantidad_comprada REAL,
            producto          TEXT,
            lote              TEXT,
            cant_entregada    REAL,
            pendiente         REAL,
            estado            TEXT,
            vendedor          TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS metadata (
            clave TEXT PRIMARY KEY,
            valor TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS inventario_fisico (
            id_inventario  {_pk},
            fecha_conteo   TEXT NOT NULL,
            codigo         TEXT NOT NULL,
            producto       TEXT NOT NULL,
            deposito       TEXT NOT NULL,
            stock_sistema  REAL NOT NULL,
            conteo_fisico  REAL NOT NULL,
            diferencia     REAL NOT NULL,
            observaciones  TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS transferencias (
            id_transferencia  {_pk},
            fecha_hora        TEXT NOT NULL,
            id_producto       INTEGER NOT NULL,
            cantidad          REAL NOT NULL,
            lote              TEXT,
            deposito_origen   TEXT NOT NULL,
            deposito_destino  TEXT NOT NULL,
            referencia        TEXT,
            usuario           TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS usuarios (
            username      TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            nombre        TEXT,
            rol           TEXT DEFAULT 'operador',
            sede          TEXT DEFAULT 'San Jorge'
        )""",
        f"""CREATE TABLE IF NOT EXISTS precios_historicos (
            id_precio   {_pk},
            id_producto INTEGER NOT NULL,
            fecha       TEXT NOT NULL,
            precio      REAL NOT NULL,
            moneda      TEXT DEFAULT 'USD',
            usuario     TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS lista_precios (
            id_precio_lista {_pk},
            rubro           TEXT,
            producto        TEXT NOT NULL,
            um              TEXT,
            precio_contado  REAL DEFAULT 0,
            precio_vta      REAL DEFAULT 0,
            financiacion    TEXT,
            fecha_carga     TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS remitos (
            id_remito    {_pk},
            numero       TEXT NOT NULL,
            fecha_hora   TEXT NOT NULL,
            cliente      TEXT,
            deposito     TEXT,
            usuario      TEXT,
            observaciones TEXT,
            items_json   TEXT,
            tipo         TEXT DEFAULT 'manual'
        )""",
        f"""CREATE TABLE IF NOT EXISTS lotes_vencimiento (
            id_lote         {_pk},
            codigo          TEXT,
            producto        TEXT NOT NULL,
            unidad          TEXT,
            deposito        TEXT,
            lote            TEXT,
            stock           REAL DEFAULT 0,
            fecha_vencimiento TEXT,
            fecha_fabricacion TEXT,
            estado          TEXT DEFAULT 'activa',
            fecha_importacion TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS reservas_stock (
            id_reserva   {_pk},
            fecha_hora   TEXT NOT NULL,
            id_producto  INTEGER NOT NULL,
            cantidad     REAL NOT NULL,
            cliente      TEXT NOT NULL,
            deposito     TEXT,
            lote         TEXT,
            referencia   TEXT,
            estado       TEXT DEFAULT 'activa',
            fecha_vencimiento_reserva TEXT,
            usuario      TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS importaciones_log (
            id_log      {_pk},
            fecha_hora  TEXT NOT NULL,
            tipo        TEXT NOT NULL,
            archivo     TEXT,
            filas       INTEGER DEFAULT 0,
            usuario     TEXT,
            hash        TEXT,
            resultado   TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS metas_campana (
            id_meta          {_pk},
            campana          TEXT NOT NULL DEFAULT '2026-2027',
            vendedor         TEXT NOT NULL,
            producto         TEXT NOT NULL,
            unidad           TEXT DEFAULT 'Tn',
            meta_volumen     REAL DEFAULT 0,
            meta_facturacion REAL DEFAULT 0,
            moneda_meta      TEXT DEFAULT 'ARS',
            UNIQUE(campana, vendedor, producto)
        )""",
        f"""CREATE TABLE IF NOT EXISTS cartera_clientes (
            id_cliente            {_pk},
            vendedor              TEXT NOT NULL,
            cliente               TEXT NOT NULL,
            tipo                  TEXT DEFAULT 'activo',
            superficie_ha         REAL DEFAULT 0,
            potencial_facturacion REAL DEFAULT 0,
            field_view            INTEGER DEFAULT 0,
            ultima_compra         TEXT,
            estado                TEXT DEFAULT 'activo',
            observaciones         TEXT,
            campana               TEXT DEFAULT '2026-2027',
            UNIQUE(vendedor, cliente, campana)
        )""",
        f"""CREATE TABLE IF NOT EXISTS reportes_semanales (
            id_reporte      {_pk},
            vendedor        TEXT NOT NULL,
            fecha_semana    TEXT NOT NULL,
            facturacion     REAL DEFAULT 0,
            nuevos_clientes INTEGER DEFAULT 0,
            visitas         INTEGER DEFAULT 0,
            avances         TEXT,
            obstaculos      TEXT,
            oportunidades   TEXT,
            plan_accion     TEXT,
            campana         TEXT DEFAULT '2026-2027'
        )""",
        f"""CREATE TABLE IF NOT EXISTS productos_foco (
            id_foco    {_pk},
            campana    TEXT NOT NULL DEFAULT '2026-2027',
            producto   TEXT NOT NULL,
            unidad     TEXT DEFAULT 'Tn',
            meta_total REAL DEFAULT 0,
            prioridad  INTEGER DEFAULT 1,
            UNIQUE(campana, producto)
        )""",
        f"""CREATE TABLE IF NOT EXISTS notas_cliente (
            id_nota    {_pk},
            cliente    TEXT NOT NULL,
            nota       TEXT NOT NULL,
            usuario    TEXT DEFAULT '',
            fecha      TEXT DEFAULT '',
            destacada  INTEGER DEFAULT 0
        )""",
        f"""CREATE TABLE IF NOT EXISTS ventas_detalle (
            id_venta      {_pk},
            campana       TEXT DEFAULT '2026-2027',
            vendedor      TEXT NOT NULL,
            cuenta        TEXT,
            cliente       TEXT NOT NULL,
            cuit          TEXT,
            articulo      TEXT,
            descripcion   TEXT,
            precio        REAL DEFAULT 0,
            cantidad      REAL DEFAULT 0,
            entregada     REAL DEFAULT 0,
            importe_total REAL DEFAULT 0,
            fecha         TEXT,
            fecha_entrega TEXT,
            localidad     TEXT,
            observaciones TEXT,
            numero_pedido TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS fichas_productos (
            id              {_pk},
            nombre          TEXT UNIQUE NOT NULL,
            principio_activo TEXT DEFAULT '',
            categoria       TEXT DEFAULT '',
            para_que_sirve  TEXT DEFAULT '',
            cultivos        TEXT DEFAULT '',
            dosis           TEXT DEFAULT '',
            proveedor       TEXT DEFAULT '',
            observaciones   TEXT DEFAULT '',
            actualizado_en  TEXT DEFAULT ''
        )""",
    ]:
        try:
            c.execute(ddl)
        except Exception:
            pass

    # Migraciones para instalaciones SQLite previas (se ignoran en Supabase)
    if not IS_POSTGRES:
        for m in [
            "ALTER TABLE productos ADD COLUMN codigo TEXT",
            "ALTER TABLE productos ADD COLUMN fecha_vencimiento TEXT",
            "ALTER TABLE productos ADD COLUMN precio_unitario REAL DEFAULT 0",
            "ALTER TABLE productos ADD COLUMN moneda_precio TEXT DEFAULT 'USD'",
            "ALTER TABLE productos ADD COLUMN proveedor TEXT DEFAULT 'Bayer/Monsanto'",
            "ALTER TABLE productos ADD COLUMN stock_minimo REAL DEFAULT 0",
            "ALTER TABLE movimientos ADD COLUMN origen TEXT",
            "ALTER TABLE movimientos ADD COLUMN anulado INTEGER DEFAULT 0",
            "ALTER TABLE movimientos ADD COLUMN usuario TEXT DEFAULT ''",
            "ALTER TABLE entregas ADD COLUMN hoja TEXT",
            "ALTER TABLE entregas ADD COLUMN lote TEXT",
            "ALTER TABLE entregas ADD COLUMN deposito TEXT",
            "ALTER TABLE movimientos ADD COLUMN observaciones TEXT DEFAULT ''",
            "ALTER TABLE entregas ADD COLUMN confirmada INTEGER DEFAULT 0",
            "ALTER TABLE entregas ADD COLUMN fecha_confirmacion TEXT",
            "ALTER TABLE entregas ADD COLUMN usuario_confirmacion TEXT",
        ]:
            try:  c.execute(m)
            except: pass

    # Índices para acelerar queries sobre tablas grandes
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_mov_producto ON movimientos(id_producto)",
        "CREATE INDEX IF NOT EXISTS idx_mov_origen   ON movimientos(origen)",
        "CREATE INDEX IF NOT EXISTS idx_mov_anulado  ON movimientos(anulado)",
        "CREATE INDEX IF NOT EXISTS idx_mov_fecha    ON movimientos(fecha_hora)",
        "CREATE INDEX IF NOT EXISTS idx_ent_hoja     ON entregas(hoja)",
        "CREATE INDEX IF NOT EXISTS idx_ent_pend     ON entregas(pendiente)",
        "CREATE INDEX IF NOT EXISTS idx_ent_cliente  ON entregas(cliente)",
        "CREATE INDEX IF NOT EXISTS idx_ent_origen   ON entregas(origen)",
        "CREATE INDEX IF NOT EXISTS idx_lp_producto  ON lista_precios(producto)",
    ]:
        try:
            if IS_POSTGRES: c.execute("SAVEPOINT idx_save")
            c.execute(idx_sql)
            if IS_POSTGRES: c.execute("RELEASE SAVEPOINT idx_save")
        except Exception:
            if IS_POSTGRES:
                try: c.execute("ROLLBACK TO SAVEPOINT idx_save")
                except Exception: pass

    # Usuario admin por defecto
    row = c.execute("SELECT COUNT(*) FROM usuarios").fetchone()
    if row[0] == 0:
        c.execute(
            "INSERT INTO usuarios (username,password_hash,nombre,rol) VALUES (?,?,?,?)",
            ("admin", hashlib.sha256("admin123".encode()).hexdigest(), "Administrador", "admin")
        )

    conn.commit()
    conn.close()

# ─────────────────────────────────────────────────────────────────────────────
# 3. CRUD BÁSICO
# ─────────────────────────────────────────────────────────────────────────────
def guardar_metadata(clave, valor):
    conn = conectar_db()
    conn.execute("INSERT OR REPLACE INTO metadata (clave,valor) VALUES (?,?)", (clave, valor))
    conn.commit(); conn.close()

@st.cache_data(ttl=300, show_spinner=False)
def obtener_metadata(clave):
    conn = conectar_db()
    row  = conn.execute("SELECT valor FROM metadata WHERE clave=?", (clave,)).fetchone()
    conn.close()
    return row[0] if row else None

def borrar_datos_totales():
    conn = conectar_db()
    for t in ("movimientos","productos","metadata","inventario_fisico","transferencias","precios_historicos"):
        conn.execute(f"DELETE FROM {t}")
    conn.commit(); conn.close()
    limpiar_cache()

def borrar_solo_importacion():
    conn = conectar_db()
    conn.execute("DELETE FROM movimientos WHERE origen = 'excel'")
    conn.execute("DELETE FROM productos WHERE id_producto NOT IN (SELECT DISTINCT id_producto FROM movimientos)")
    conn.commit(); conn.close()
    limpiar_cache()

# ─────────────────────────────────────────────────────────────────────────────
# NOTAS POR CLIENTE
# ─────────────────────────────────────────────────────────────────────────────
def obtener_notas_cliente(cliente):
    try:
        conn = conectar_db()
        ph = "%s" if IS_POSTGRES else "?"
        rows = conn.execute(
            f"SELECT id_nota, nota, usuario, fecha, destacada FROM notas_cliente WHERE cliente={ph} ORDER BY destacada DESC, fecha DESC",
            (cliente,)
        ).fetchall()
        conn.close()
        return rows
    except Exception:
        return []

def guardar_nota_cliente(cliente, nota, usuario, destacada=False):
    conn = conectar_db()
    ph = "%s" if IS_POSTGRES else "?"
    conn.execute(
        f"INSERT INTO notas_cliente (cliente, nota, usuario, fecha, destacada) VALUES ({ph},{ph},{ph},{ph},{ph})",
        (cliente, nota, usuario, now_ar().strftime("%d/%m/%Y %H:%M"), 1 if destacada else 0)
    )
    conn.commit(); conn.close()

def eliminar_nota_cliente(id_nota):
    conn = conectar_db()
    ph = "%s" if IS_POSTGRES else "?"
    conn.execute(f"DELETE FROM notas_cliente WHERE id_nota={ph}", (id_nota,))
    conn.commit(); conn.close()

# ─────────────────────────────────────────────────────────────────────────────
# 4. QUERIES CON CACHÉ
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=1800, show_spinner=False)
def obtener_stock_con_lote():
    conn  = conectar_db()
    query = """
        SELECT p.nombre "Producto", p.codigo "Código", p.unidad "Unidad",
               m.lote "Lote", m.deposito "Deposito",
               m.tipo_movimiento, m.cantidad
        FROM movimientos m JOIN productos p ON m.id_producto=p.id_producto
        WHERE COALESCE(m.anulado,0)=0
          AND COALESCE(m.origen,'') <> 'MacroGest'
    """
    df = _rsql(query, conn)
    conn.close()
    if df.empty: return pd.DataFrame()
    df["neta"] = df.apply(
        lambda r: r["cantidad"] if r["tipo_movimiento"]=="Entrada" else -r["cantidad"], axis=1
    )
    return (df.groupby(["Producto","Código","Unidad","Lote","Deposito"])["neta"]
              .sum().reset_index().rename(columns={"neta":"Stock Actual"}))

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_stock_full():
    df = obtener_stock_con_lote()
    if df.empty: return df
    return df.groupby(["Producto","Código","Unidad","Deposito"])["Stock Actual"].sum().reset_index()

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_historial_movimientos():
    conn  = conectar_db()
    query = """
        SELECT m.id_movimiento "ID", m.fecha_hora "Fecha", m.tipo_movimiento "Tipo",
               p.nombre "Producto", p.codigo "Código", m.cantidad "Cantidad",
               p.unidad "Unidad", m.lote "Lote", m.deposito "Depósito",
               m.referencia "Referencia", COALESCE(m.origen,'excel') "Origen",
               COALESCE(m.anulado,0) "Anulado", COALESCE(m.usuario,'') "Usuario"
        FROM movimientos m JOIN productos p ON m.id_producto=p.id_producto
        WHERE COALESCE(m.origen,'') <> 'MacroGest'
        ORDER BY m.id_movimiento DESC
        LIMIT 2000
    """
    df = _rsql(query, conn)
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_lista_precios():
    conn = conectar_db()
    df = _rsql("SELECT * FROM lista_precios ORDER BY rubro, producto", conn)
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_entregas(hoja=None):
    conn = conectar_db()
    if hoja and hoja != "Todas":
        df = _rsql("SELECT * FROM entregas WHERE hoja=? ORDER BY dia_recibido DESC", conn, params=(hoja,))
    else:
        df = _rsql("SELECT * FROM entregas ORDER BY hoja, dia_recibido DESC", conn)
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_productos_completo():
    conn = conectar_db()
    df = _rsql("SELECT * FROM productos ORDER BY nombre", conn)
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def calcular_rotacion_stock(dias=90):
    conn           = conectar_db()
    fecha_corte_dt = now_ar() - timedelta(days=dias)
    query = """
        SELECT p.nombre "Producto", m.fecha_hora "FechaHora", m.cantidad "Cantidad"
        FROM movimientos m JOIN productos p ON m.id_producto=p.id_producto
        WHERE m.tipo_movimiento='Salida' AND COALESCE(m.anulado,0)=0
    """
    df_raw = _rsql(query, conn)
    conn.close()
    if not df_raw.empty:
        df_raw["_dt"] = pd.to_datetime(df_raw["FechaHora"], format="%d/%m/%Y %H:%M", errors="coerce")
        df_raw = df_raw[df_raw["_dt"] >= fecha_corte_dt]
        df_s = df_raw.groupby("Producto")["Cantidad"].sum().reset_index().rename(columns={"Cantidad":"Total_Salidas"})
    else:
        df_s = pd.DataFrame()

    stock = obtener_stock_full()
    if stock.empty: return pd.DataFrame()
    df_r = stock.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
    if not df_s.empty:
        df_r = df_r.merge(df_s, on="Producto", how="left")
        df_r["Total_Salidas"] = df_r["Total_Salidas"].fillna(0)
    else:
        df_r["Total_Salidas"] = 0
    df_r["Sal_Diarias"]  = df_r["Total_Salidas"] / dias
    df_r["Días_Cobertura"] = df_r.apply(
        lambda r: round(r["Stock Actual"] / r["Sal_Diarias"])
                  if r["Sal_Diarias"] > 0 else None, axis=1
    )
    df_r["Rotación_Anual"] = df_r.apply(
        lambda r: round(365 / r["Días_Cobertura"], 1)
                  if r["Días_Cobertura"] and r["Días_Cobertura"] > 0 else None, axis=1
    )
    return df_r.sort_values("Días_Cobertura", na_position="last")

# ─────────────────────────────────────────────────────────────────────────────
# 5. STOCK CON COMPROMISOS
# ─────────────────────────────────────────────────────────────────────────────
def obtener_stock_con_compromisos():
    stock = obtener_stock_full()
    if stock.empty: return stock
    ent = obtener_entregas()
    if not ent.empty:
        pend = (ent[ent["pendiente"] > 0]
                .groupby("producto")["pendiente"].sum()
                .reset_index()
                .rename(columns={"producto":"Producto","pendiente":"Comprometido"}))
        stock = stock.merge(pend, on="Producto", how="left")
        stock["Comprometido"] = stock["Comprometido"].fillna(0)
    else:
        stock["Comprometido"] = 0.0
    stock["Disponible Neto"] = stock["Stock Actual"] - stock["Comprometido"]
    return stock

# ─────────────────────────────────────────────────────────────────────────────
# 6. AUTH
# ─────────────────────────────────────────────────────────────────────────────
def hash_pwd(pwd):
    return hashlib.sha256(pwd.encode()).hexdigest()

def verificar_usuario(username, password):
    conn = conectar_db()
    row  = conn.execute(
        "SELECT rol, nombre FROM usuarios WHERE username=? AND password_hash=?",
        (username, hash_pwd(password))
    ).fetchone()
    conn.close()
    return row  # (rol, nombre) or None

def mostrar_login():
    st.markdown("""
    <div style="max-width:400px;margin:60px auto;text-align:center">
        <h1>🧪 Control de Depósito</h1>
        <p style="color:#6c757d">La Clementina S.A.</p>
    </div>
    """, unsafe_allow_html=True)
    col = st.columns([1, 2, 1])[1]
    with col:
        user = st.text_input("Usuario", key="login_user")
        pwd  = st.text_input("Contraseña", type="password", key="login_pwd")
        if st.button("Ingresar", type="primary"):
            result = verificar_usuario(user, pwd)
            if result:
                st.session_state.authenticated  = True
                st.session_state.user_rol       = result[0]
                st.session_state.user_nombre    = result[1]
                st.session_state.username       = user
                st.rerun(scope="app")
            else:
                st.error("Usuario o contraseña incorrectos.")
        st.caption("Usuario inicial: **admin** / Contraseña: **admin123**")

# ─────────────────────────────────────────────────────────────────────────────
# 7. HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def limpiar_cache():
    """Invalida todas las caches de datos. Llamar tras cualquier escritura en DB."""
    st.cache_data.clear()
    # Resetear preload y caches de session_state
    for _k in list(st.session_state.keys()):
        if _k.startswith("df_ent_cache_") or _k == "df_mg_cache":
            st.session_state[_k] = None

def limpiar_cache_entregas():
    """Invalida sólo el caché de entregas (más rápido que limpiar todo)."""
    obtener_entregas.clear()
    for _k in list(st.session_state.keys()):
        if _k.startswith("df_ent_cache_") or _k == "df_mg_cache":
            st.session_state[_k] = None

def safe_float(val, default=0.0):
    try:
        if val is None: return default
        f = float(val)
        return f if f == f else default  # NaN check
    except: return default

def safe_str(val, default=""):
    try:
        if val is None: return default
        s = str(val).strip()
        return "" if s.lower() in ("nan","nat","none","") else s
    except: return default

def safe_fecha(val):
    try:
        return "" if pd.isna(val) else pd.Timestamp(val).strftime("%d/%m/%Y")
    except: return ""

def dias_desde(fecha_str):
    try:
        return (now_ar() - datetime.strptime(str(fecha_str).strip(), "%d/%m/%Y")).days
    except: return 0

def dias_hasta(fecha_str):
    try:
        return (datetime.strptime(str(fecha_str).strip(), "%d/%m/%Y") - now_ar()).days
    except: return 9999

def _similitud(a, b):
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()

def _filtro_fonetico(serie, query, umbral=0.82):
    """Retorna máscara booleana con coincidencias exactas + fonéticas."""
    q = query.lower()
    exacta = serie.fillna("").str.lower().str.contains(q, na=False)
    if len(q) < 5:
        return exacta  # búsquedas cortas: solo exacta
    fonetica = serie.fillna("").apply(
        lambda x: any(_similitud(q, word) >= umbral for word in x.lower().split())
    )
    return exacta | fonetica

def usuario_actual():
    return st.session_state.get("username", "sistema")

def es_admin():
    return st.session_state.get("user_rol","operador") in ("admin","supervisor")

def decodificar_qr_reforzado(foto_input):
    if foto_input is None: return None
    import cv2  # import perezoso: solo se carga al escanear un QR
    try:
        foto_input.seek(0)
        img = np.array(Image.open(foto_input).convert('RGB'))
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        img = cv2.copyMakeBorder(img, 20,20,20,20, cv2.BORDER_CONSTANT, value=[255,255,255])
        det = cv2.QRCodeDetector()
        val, _, _ = det.detectAndDecode(img)
        if val: return val.strip()
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        val, _, _ = det.detectAndDecode(gray)
        return val.strip() if val else None
    except: return None

# ─────────────────────────────────────────────────────────────────────────────
# 8. EXPORTS
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_data(max_entries=32, show_spinner=False)
def to_excel_bytes(df, sheet_name="Hoja1"):
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name=sheet_name)
    return out.getvalue()

def hash_dataframe(df: pd.DataFrame) -> str:
    """SHA1 del contenido del DataFrame para detectar reimportaciones."""
    return hashlib.sha1(pd.util.hash_pandas_object(df, index=True).values.tobytes()).hexdigest()[:12]

def siguiente_numero_remito() -> str:
    """Genera el próximo número correlativo de remito: R-00001, R-00002..."""
    conn = conectar_db()
    try:
        row = conn.execute("SELECT COUNT(*) FROM remitos").fetchone()
        n   = (row[0] if row else 0) + 1
    except Exception:
        n = 1
    conn.close()
    return f"R-{n:05d}"

def registrar_remito(numero, cliente, deposito, items, usuario, observaciones="", tipo="manual"):
    import json as _json
    conn = conectar_db()
    conn.execute("""INSERT INTO remitos (numero,fecha_hora,cliente,deposito,usuario,observaciones,items_json,tipo)
                    VALUES (?,?,?,?,?,?,?,?)""",
                 (numero, now_ar().strftime("%d/%m/%Y %H:%M"),
                  cliente, deposito, usuario, observaciones,
                  _json.dumps(items, ensure_ascii=False), tipo))
    conn.commit(); conn.close()

def registrar_importacion_log(tipo, archivo, filas, hash_val="", resultado="ok"):
    conn = conectar_db()
    try:
        conn.execute("""INSERT INTO importaciones_log (fecha_hora,tipo,archivo,filas,usuario,hash,resultado)
                        VALUES (?,?,?,?,?,?,?)""",
                     (now_ar().strftime("%d/%m/%Y %H:%M"), tipo, archivo,
                      filas, usuario_actual(), hash_val, resultado))
        conn.commit()
    except Exception:
        pass
    conn.close()

def backup_db_bytes() -> bytes:
    """Exporta la DB SQLite completa como bytes para descarga (solo SQLite local)."""
    if IS_POSTGRES:
        return b""
    db_path = os.path.join(os.path.dirname(__file__), "stock.db")
    if not os.path.exists(db_path):
        return b""
    with open(db_path, "rb") as f:
        return f.read()

def generar_orden_compra_pdf(productos_bajo: pd.DataFrame, proveedor="Bayer CropScience / Monsanto-Bayer") -> bytes:
    """PDF de orden de compra sugerida para productos bajo umbral."""
    if not PDF_AVAILABLE or productos_bajo.empty:
        return b""
    buf    = io.BytesIO()
    doc    = SimpleDocTemplate(buf, pagesize=A4,
                               rightMargin=1.5*cm, leftMargin=1.5*cm,
                               topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elems  = []

    elems.append(Paragraph("<b>La Clementina S.A.</b> — Orden de Compra Sugerida", styles["Title"]))
    elems.append(Paragraph(
        f"Fecha: <b>{now_ar().strftime('%d/%m/%Y')}</b> &nbsp;&nbsp; "
        f"Proveedor: <b>{proveedor}</b> &nbsp;&nbsp; "
        f"Operador: <b>{usuario_actual()}</b>",
        styles["Normal"]
    ))
    elems.append(Spacer(1, .5*cm))

    cols = [c for c in ["Producto","Unidad","Stock Actual","Sugerido_30d","proveedor"] if c in productos_bajo.columns]
    _hdr = [["#"] + [c.replace("_"," ").replace("Sugerido 30d","Cant. Sugerida") for c in cols]]
    _rows = [[str(i+1)] + [str(round(productos_bajo.iloc[i][c],1)) if isinstance(productos_bajo.iloc[i][c], float)
                            else str(productos_bajo.iloc[i][c]) for c in cols]
             for i in range(len(productos_bajo))]
    _tbl = Table(_hdr + _rows, repeatRows=1)
    _tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,0),  rl_colors.HexColor("#3D4E6B")),
        ("TEXTCOLOR",     (0,0), (-1,0),  rl_colors.white),
        ("FONTNAME",      (0,0), (-1,0),  "Helvetica-Bold"),
        ("FONTSIZE",      (0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#FFF8E7")]),
        ("GRID",          (0,0), (-1,-1), .4, rl_colors.grey),
    ]))
    elems.append(_tbl)
    elems.append(Spacer(1, 1*cm))
    elems.append(Paragraph(
        f"<font size=7 color=grey>Generado automáticamente — La Clementina S.A. · {now_ar().strftime('%d/%m/%Y %H:%M')}</font>",
        styles["Normal"]
    ))
    doc.build(elems)
    return buf.getvalue()

def calcular_forecast(dias_proyeccion=30) -> pd.DataFrame:
    """Proyecta cuánto se necesita comprar en los próximos N días según consumo histórico."""
    rot = calcular_rotacion_stock(90)
    stk = obtener_stock_full()
    if rot.empty or stk.empty:
        return pd.DataFrame()
    stk_sum = stk.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
    rot_sum  = rot[["Producto","Sal_Diarias"]].groupby("Producto")["Sal_Diarias"].mean().reset_index()
    df_fc = stk_sum.merge(rot_sum, on="Producto", how="left").fillna(0)
    df_fc["Consumo_Proyectado"] = (df_fc["Sal_Diarias"] * dias_proyeccion).round(1)
    df_fc["Necesidad_Compra"]   = (df_fc["Consumo_Proyectado"] - df_fc["Stock Actual"]).clip(lower=0).round(1)
    df_fc["Días_Cobertura"]     = df_fc.apply(
        lambda r: round(r["Stock Actual"] / r["Sal_Diarias"]) if r["Sal_Diarias"] > 0 else None, axis=1
    )
    return df_fc[df_fc["Necesidad_Compra"] > 0].sort_values("Necesidad_Compra", ascending=False)

def generar_remito_pdf(numero: str, cliente: str, deposito: str,
                       items: list, usuario: str, observaciones: str = "") -> bytes:
    """
    Genera un remito de salida en PDF.
    items: lista de dicts con keys producto, unidad, lote, cantidad.
    """
    if not PDF_AVAILABLE:
        return b""
    buf    = io.BytesIO()
    doc    = SimpleDocTemplate(buf, pagesize=A4,
                               rightMargin=1.5*cm, leftMargin=1.5*cm,
                               topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elems  = []

    # Encabezado
    elems.append(Paragraph(
        "<b>La Clementina S.A.</b> — Remito de Salida de Depósito",
        styles["Title"]
    ))
    elems.append(Spacer(1, .3*cm))
    elems.append(Paragraph(
        f"Nro: <b>{numero}</b> &nbsp;&nbsp; Fecha: <b>{now_ar().strftime('%d/%m/%Y %H:%M')}</b>"
        f" &nbsp;&nbsp; Operador: <b>{usuario}</b>",
        styles["Normal"]
    ))
    elems.append(Paragraph(f"Cliente: <b>{cliente}</b> &nbsp;&nbsp; Depósito: <b>{deposito}</b>",
                            styles["Normal"]))
    if observaciones:
        elems.append(Paragraph(f"Observaciones: {observaciones}", styles["Normal"]))
    elems.append(Spacer(1, .5*cm))

    # Tabla de items
    _header = [["#", "Producto", "Lote", "Cantidad", "Unidad"]]
    _rows   = [[str(i+1), it["producto"], it.get("lote",""), f'{it["cantidad"]:,.2f}', it.get("unidad","")]
               for i, it in enumerate(items)]
    _tbl = Table(_header + _rows, colWidths=[1*cm, 8*cm, 3*cm, 2.5*cm, 2*cm])
    _tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,0),  rl_colors.HexColor("#3D4E6B")),
        ("TEXTCOLOR",     (0,0), (-1,0),  rl_colors.white),
        ("FONTNAME",      (0,0), (-1,0),  "Helvetica-Bold"),
        ("FONTSIZE",      (0,0), (-1,-1), 9),
        ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#FFF8E7")]),
        ("GRID",          (0,0), (-1,-1), .5, rl_colors.grey),
        ("ALIGN",         (3,0), (3,-1),  "RIGHT"),
    ]))
    elems.append(_tbl)
    elems.append(Spacer(1, 1.5*cm))

    # Firmas
    _firma = Table(
        [["Entregó:", "", "Recibió:"],
         ["_________________________", "  ", "_________________________"],
         [usuario, "", cliente]],
        colWidths=[6*cm, 3*cm, 6*cm]
    )
    elems.append(_firma)
    elems.append(Spacer(1, .5*cm))
    elems.append(Paragraph(
        f"<font size=7 color=grey>Generado por Sistema de Gestión — La Clementina S.A. · {now_ar().strftime('%d/%m/%Y %H:%M')}</font>",
        styles["Normal"]
    ))
    doc.build(elems)
    return buf.getvalue()

def descargar_excel_agrupado(df):
    if df.empty: return b""
    pivot = df.pivot_table(
        index=["Producto","Código","Unidad"], columns="Deposito",
        values="Stock Actual", aggfunc="sum"
    ).fillna(0)
    pivot["TOTAL GENERAL"] = pivot.sum(axis=1)
    return to_excel_bytes(pivot.reset_index(), "Comparativa_Stock")

def descargar_planilla_inventario(df):
    d = df.copy()
    d["CONTEO FÍSICO"] = ""; d["DIFERENCIA"] = ""; d["OBSERVACIONES"] = ""
    return to_excel_bytes(d, "Toma_Stock")

def generar_orden_reposicion(stock_df, umbral, consumo_df):
    """Excel con productos bajo umbral y cantidad sugerida (30 días de cobertura)."""
    prod_df = obtener_productos_completo()
    bajo = stock_df[stock_df["Stock Actual"] < umbral].copy()
    bajo = bajo.groupby(["Producto","Código","Unidad","Deposito"])["Stock Actual"].sum().reset_index()
    if not consumo_df.empty:
        bajo = bajo.merge(
            consumo_df[["Producto","Sal_Diarias"]].groupby("Producto")["Sal_Diarias"].mean().reset_index(),
            on="Producto", how="left"
        )
        bajo["Sal_Diarias"] = bajo["Sal_Diarias"].fillna(0)
        bajo["Sugerido_30d"] = (bajo["Sal_Diarias"] * 30 - bajo["Stock Actual"]).clip(lower=0).round(1)
    else:
        bajo["Sugerido_30d"] = (umbral * 2 - bajo["Stock Actual"]).clip(lower=0)

    if "proveedor" in prod_df.columns:
        bajo = bajo.merge(prod_df[["nombre","proveedor"]].rename(columns={"nombre":"Producto"}),
                          on="Producto", how="left")
    bajo["Fecha_Orden"] = now_ar().strftime("%d/%m/%Y")
    return to_excel_bytes(bajo, "Orden_Reposicion")

def generar_reporte_excel():
    """Reporte mensual consolidado en múltiples hojas."""
    stock = obtener_stock_full()
    hist  = obtener_historial_movimientos()
    ent   = obtener_entregas()
    out   = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        if not stock.empty:
            stock.to_excel(w, index=False, sheet_name="Stock_Actual")
        if not hist.empty:
            hist.head(500).to_excel(w, index=False, sheet_name="Movimientos")
        if not ent.empty:
            ent.to_excel(w, index=False, sheet_name="Entregas")
        # KPI summary
        kpi = pd.DataFrame({
            "Indicador": ["Total Productos","Volumen Total","Stock Negativo","Fecha Reporte"],
            "Valor": [
                len(stock["Producto"].unique()) if not stock.empty else 0,
                stock["Stock Actual"].sum() if not stock.empty else 0,
                len(stock[stock["Stock Actual"] < 0]) if not stock.empty else 0,
                now_ar().strftime("%d/%m/%Y %H:%M")
            ]
        })
        kpi.to_excel(w, index=False, sheet_name="Resumen")
    return out.getvalue()

def generar_reporte_pdf():
    """PDF mensual con reportlab. Devuelve bytes o None si no está disponible."""
    if not PDF_AVAILABLE: return None
    stock = obtener_stock_full()
    ent   = obtener_entregas()
    buf   = io.BytesIO()
    doc   = SimpleDocTemplate(buf, pagesize=A4, rightMargin=1.5*cm, leftMargin=1.5*cm,
                               topMargin=2*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    elems  = []

    # Título
    elems.append(Paragraph("Control de Depósito — La Clementina S.A.", styles["Title"]))
    elems.append(Paragraph(f"Reporte generado: {now_ar().strftime('%d/%m/%Y %H:%M')}",
                            styles["Normal"]))
    elems.append(Spacer(1, 0.5*cm))

    # KPIs
    if not stock.empty:
        U = int(obtener_metadata("umbral_alerta") or 20)
        kpi_data = [
            ["Indicador", "Valor"],
            ["Total Productos",  str(stock["Producto"].nunique())],
            ["Depósitos",        str(stock["Deposito"].nunique())],
            ["Volumen Total",    f"{stock['Stock Actual'].sum():,.0f}"],
            ["Stock Bajo",       str(len(stock[(stock["Stock Actual"] >= 0) & (stock["Stock Actual"] < U)]))],
            ["Stock Negativo",   str(len(stock[stock["Stock Actual"] < 0]))],
        ]
        t = Table(kpi_data, colWidths=[8*cm, 8*cm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), rl_colors.HexColor("#007bff")),
            ("TEXTCOLOR",  (0,0), (-1,0), rl_colors.white),
            ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#f0f8ff")]),
            ("GRID",       (0,0), (-1,-1), 0.5, rl_colors.HexColor("#dee2e6")),
            ("FONTSIZE",   (0,0), (-1,-1), 10),
            ("TOPPADDING", (0,0), (-1,-1), 6),
        ]))
        elems.append(t); elems.append(Spacer(1, 0.5*cm))

    # Top 20 stock bajo
    if not stock.empty:
        elems.append(Paragraph("Stock Bajo Umbral", styles["Heading2"]))
        bajo = stock[stock["Stock Actual"] < int(obtener_metadata("umbral_alerta") or 20)]
        if not bajo.empty:
            rows = [["Producto","Depósito","Stock","Unidad"]]
            for _, r in bajo.head(20).iterrows():
                rows.append([r["Producto"][:35], r["Deposito"], f"{r['Stock Actual']:,.1f}", r["Unidad"]])
            t2 = Table(rows, colWidths=[9*cm, 3.5*cm, 2.5*cm, 2.5*cm])
            t2.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#ffc107")),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 9),
                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#fffbf0")]),
            ]))
            elems.append(t2)
        else:
            elems.append(Paragraph("Sin productos bajo umbral.", styles["Normal"]))
        elems.append(Spacer(1, 0.5*cm))

    # Entregas pendientes
    if not ent.empty:
        elems.append(Paragraph("Entregas Pendientes por Producto", styles["Heading2"]))
        pend = (ent[ent["pendiente"] > 0]
                .groupby("producto")
                .agg(Clientes=("cliente","nunique"), Pendiente=("pendiente","sum"))
                .reset_index().sort_values("Pendiente", ascending=False).head(15))
        if not pend.empty:
            rows = [["Producto","Clientes","Pendiente"]]
            for _, r in pend.iterrows():
                rows.append([r["producto"][:40], str(r["Clientes"]), f"{r['Pendiente']:,.0f}"])
            t3 = Table(rows, colWidths=[10*cm, 3*cm, 4*cm])
            t3.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#28a745")),
                ("TEXTCOLOR",     (0,0), (-1,0), rl_colors.white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 9),
                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#f0fff4")]),
            ]))
            elems.append(t3)

    doc.build(elems)
    return buf.getvalue()

def registrar_cambio_precio(producto: str, precio_nuevo: float, moneda: str, usuario: str):
    """Guarda un registro en historial_precios cada vez que cambia el precio de un producto."""
    conn = conectar_db()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS historial_precios (
            id_precio   INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_hora  TEXT NOT NULL,
            producto    TEXT NOT NULL,
            precio      REAL NOT NULL,
            moneda      TEXT DEFAULT 'USD',
            usuario     TEXT
        )""")
        conn.execute(
            "INSERT INTO historial_precios (fecha_hora,producto,precio,moneda,usuario) VALUES (?,?,?,?,?)",
            (now_ar().strftime("%d/%m/%Y %H:%M"), producto, precio_nuevo, moneda, usuario)
        )
        conn.commit()
    except Exception:
        pass
    conn.close()


@st.cache_data(ttl=1800, show_spinner=False)
def obtener_historial_precios(producto: str = "") -> pd.DataFrame:
    conn = conectar_db()
    try:
        if producto:
            df = _rsql("SELECT * FROM historial_precios WHERE producto=? ORDER BY id_precio DESC LIMIT 200",
                       conn, params=(producto,))
        else:
            df = _rsql("SELECT * FROM historial_precios ORDER BY id_precio DESC LIMIT 500", conn)
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df


def generar_presupuesto_pdf(cliente: str, items: list, usuario: str, obs: str = "") -> bytes:
    """
    PDF de presupuesto con branding LC.
    items = [{"producto": str, "cantidad": float, "precio": float, "moneda": str}, ...]
    """
    if not PDF_AVAILABLE: return b""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                             rightMargin=1.5*cm, leftMargin=1.5*cm,
                             topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    elems  = []

    # Header
    _logo_path_p = os.path.join(os.path.dirname(__file__), "logo.png")
    if os.path.exists(_logo_path_p):
        try:
            from reportlab.platypus import Image as RLImage
            _img_p = RLImage(_logo_path_p, width=2*cm, height=2*cm, kind="proportional")
            _ht = Table([[_img_p,
                Paragraph("<font color='#3D4E6B' size=15><b>La Clementina S.A.</b></font><br/>"
                          "<font color='#888' size=9>Insumos Agropecuarios · San Jorge, Santa Fe</font>",
                          styles["Normal"]),
                Paragraph(f"<font color='#888' size=9>PRESUPUESTO<br/>"
                          f"{now_ar().strftime('%d/%m/%Y')}</font>", styles["Normal"])
            ]], colWidths=[2.5*cm, 11*cm, 4*cm])
            _ht.setStyle(TableStyle([
                ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                ("BACKGROUND", (0,0), (-1,-1), rl_colors.HexColor("#FFF8E7")),
                ("LINEBELOW", (0,0), (-1,-1), 2, rl_colors.HexColor("#F5A800")),
                ("TOPPADDING", (0,0), (-1,-1), 6),
                ("BOTTOMPADDING", (0,0), (-1,-1), 6),
            ]))
            elems.append(_ht)
        except Exception:
            elems.append(Paragraph("La Clementina S.A. — Presupuesto", styles["Title"]))
    elems.append(Spacer(1, 0.3*cm))

    # Cliente y fecha
    elems.append(Paragraph(f"<b>Cliente:</b> {cliente}", styles["Normal"]))
    elems.append(Paragraph(f"<b>Fecha:</b> {now_ar().strftime('%d/%m/%Y')}  ·  "
                           f"<b>Elaborado por:</b> {usuario}", styles["Normal"]))
    if obs:
        elems.append(Paragraph(f"<b>Observaciones:</b> {obs}", styles["Normal"]))
    elems.append(Spacer(1, 0.3*cm))

    # Tabla de ítems
    _rows = [["#", "Producto", "Cantidad", "Precio Unit.", "Moneda", "Total"]]
    _total_usd = 0.0
    _total_ars = 0.0
    for i, it in enumerate(items, 1):
        _subtotal = it["cantidad"] * it["precio"]
        if it["moneda"] == "USD": _total_usd += _subtotal
        else:                     _total_ars += _subtotal
        _rows.append([
            str(i),
            it["producto"][:45],
            f"{it['cantidad']:,.2f}",
            f"{it['precio']:,.2f}",
            it["moneda"],
            f"{_subtotal:,.2f}",
        ])
    if _total_usd > 0:
        _rows.append(["", "", "", "", "TOTAL USD", f"{_total_usd:,.2f}"])
    if _total_ars > 0:
        _rows.append(["", "", "", "", "TOTAL ARS", f"{_total_ars:,.2f}"])

    _t = Table(_rows, colWidths=[0.8*cm, 8.5*cm, 2.2*cm, 2.5*cm, 1.8*cm, 2.2*cm])
    _t.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#3D4E6B")),
        ("TEXTCOLOR",     (0,0), (-1,0), rl_colors.white),
        ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE",      (0,0), (-1,-1), 9),
        ("GRID",          (0,0), (-1,-3), 0.4, rl_colors.grey),
        ("ROWBACKGROUNDS",(0,1), (-1,-3), [rl_colors.white, rl_colors.HexColor("#FFF8E7")]),
        ("BACKGROUND",    (0,-2), (-1,-1), rl_colors.HexColor("#F5A800")),
        ("FONTNAME",      (0,-2), (-1,-1), "Helvetica-Bold"),
        ("ALIGN",         (2,0), (-1,-1), "RIGHT"),
        ("TOPPADDING",    (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    elems.append(_t)
    elems.append(Spacer(1, 0.5*cm))
    elems.append(Paragraph(
        "<font size=8 color='#888'>Precios expresados en la moneda indicada. "
        "Sujeto a disponibilidad de stock. Válido por 7 días hábiles.</font>",
        styles["Normal"]
    ))
    elems.append(Spacer(1, 0.3*cm))
    elems.append(Paragraph(
        f"<font size=8 color='#888'>La Clementina S.A. — San Jorge, Santa Fe | "
        f"Generado: {now_ar().strftime('%d/%m/%Y %H:%M')}</font>",
        styles["Normal"]
    ))
    doc.build(elems)
    return buf.getvalue()


def generar_qr_lote(producto: str, lote: str, vencimiento: str, deposito: str) -> bytes:
    """Genera imagen PNG de QR con datos del lote. Requiere qrcode."""
    try:
        import qrcode as _qr
        _data = f"Producto: {producto}\nLote: {lote}\nVence: {vencimiento}\nDepósito: {deposito}"
        _img  = _qr.make(_data)
        _buf  = io.BytesIO()
        _img.save(_buf, format="PNG")
        return _buf.getvalue()
    except ImportError:
        return b""


def conciliar_stock_vs_lotes() -> pd.DataFrame:
    """
    Compara stock del sistema (movimientos) con suma de lotes importados.
    Retorna DataFrame con diferencias por producto.
    """
    stock_sys = obtener_stock_full()
    lotes     = obtener_lotes_vencimiento()
    if stock_sys.empty or lotes.empty:
        return pd.DataFrame()

    _sys = (stock_sys.groupby("Producto")["Stock Actual"]
            .sum().reset_index().rename(columns={"Stock Actual": "Stock Sistema"}))
    _lot = (lotes.groupby("producto")["stock"]
            .sum().reset_index()
            .rename(columns={"producto": "Producto", "stock": "Stock Lotes"}))

    _merge = _sys.merge(_lot, on="Producto", how="outer").fillna(0)
    _merge["Diferencia"] = _merge["Stock Sistema"] - _merge["Stock Lotes"]
    _merge["Estado"] = _merge["Diferencia"].apply(
        lambda d: "✅ Coincide" if abs(d) < 0.01 else
                  ("📈 Sobrante en sistema" if d > 0 else "📉 Faltante en sistema")
    )
    return _merge.sort_values("Diferencia", key=abs, ascending=False)


def generar_vencimientos_timeline() -> pd.DataFrame:
    """Agrupa stock de lotes por mes de vencimiento para timeline."""
    lotes = obtener_lotes_vencimiento()
    if lotes.empty: return pd.DataFrame()
    _df = lotes[lotes["fecha_vencimiento"].notna() & (lotes["stock"] > 0)].copy()
    def _mes(fv):
        try: return datetime.strptime(str(fv)[:10], "%d/%m/%Y").strftime("%Y-%m")
        except: return None
    _df["mes"] = _df["fecha_vencimiento"].apply(_mes)
    _df = _df[_df["mes"].notna()]
    return (_df.groupby(["mes","producto"])["stock"]
            .sum().reset_index()
            .rename(columns={"mes":"Mes","producto":"Producto","stock":"Stock"})
            .sort_values("Mes"))


def generar_venc_excel_baja(lotes_venc: pd.DataFrame) -> bytes:
    """Excel con lotes vencidos para gestión de baja."""
    _out = io.BytesIO()
    with pd.ExcelWriter(_out, engine="openpyxl") as _w:
        lotes_venc.to_excel(_w, index=False, sheet_name="Lotes_Para_Baja")
    return _out.getvalue()


def generar_ejecutivo_pdf() -> bytes:
    """Reporte ejecutivo PDF con branding LC. Retorna bytes."""
    if not PDF_AVAILABLE: return b""
    stock = obtener_stock_con_compromisos()
    ent   = obtener_entregas()
    mg    = obtener_entregas("MACROGEST")
    U     = int(obtener_metadata("umbral_alerta") or 20)
    buf   = io.BytesIO()
    doc   = SimpleDocTemplate(buf, pagesize=A4,
                               rightMargin=1.5*cm, leftMargin=1.5*cm,
                               topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    elems  = []

    # ── Header con logo ──────────────────────────────────────────────────────
    _logo_path_ej = os.path.join(os.path.dirname(__file__), "logo.png")
    _header_data = []
    if os.path.exists(_logo_path_ej):
        try:
            from reportlab.platypus import Image as RLImage
            _img = RLImage(_logo_path_ej, width=2.5*cm, height=2.5*cm, kind="proportional")
            _header_data = [[_img,
                Paragraph("<font color='#3D4E6B' size=16><b>La Clementina S.A.</b></font><br/>"
                          "<font color='#555' size=10>Reporte Ejecutivo de Depósito</font>",
                          styles["Normal"]),
                Paragraph(f"<font color='#888' size=9>{now_ar().strftime('%d/%m/%Y %H:%M')}</font>",
                          styles["Normal"])]]
        except Exception:
            _header_data = None
    if _header_data:
        _ht = Table(_header_data, colWidths=[3*cm, 11*cm, 4*cm])
        _ht.setStyle(TableStyle([
            ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
            ("BACKGROUND", (0,0), (-1,-1), rl_colors.HexColor("#FFF8E7")),
            ("LINEBELOW",  (0,0), (-1,-1), 2, rl_colors.HexColor("#F5A800")),
            ("TOPPADDING", (0,0), (-1,-1), 8),
            ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ]))
        elems.append(_ht)
    else:
        elems.append(Paragraph("La Clementina S.A. — Reporte Ejecutivo", styles["Title"]))
        elems.append(Paragraph(now_ar().strftime("%d/%m/%Y %H:%M"), styles["Normal"]))
    elems.append(Spacer(1, 0.4*cm))

    # ── KPIs Stock ───────────────────────────────────────────────────────────
    if not stock.empty:
        elems.append(Paragraph("Stock — Indicadores Clave", styles["Heading2"]))
        _neg = int((stock["Stock Actual"] < 0).sum())
        _bajo = int((stock["Stock Actual"].between(0, U, inclusive="left")).sum())
        _comp = int((stock["Disponible Neto"] < 0).sum()) if "Disponible Neto" in stock.columns else 0
        _kpi = [
            ["Productos únicos", str(stock["Producto"].nunique()),
             "Volumen total", f"{stock['Stock Actual'].sum():,.0f}"],
            ["Depósitos activos", str(stock["Deposito"].nunique()),
             "Stock negativo 🔴", str(_neg)],
            ["Bajo umbral 🟡", str(_bajo),
             "Comprometido sin stock", str(_comp)],
        ]
        _t = Table(_kpi, colWidths=[5*cm, 3*cm, 5*cm, 4*cm])
        _t.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), rl_colors.HexColor("#FFF8E7")),
            ("BACKGROUND",    (0,0), (0,-1), rl_colors.HexColor("#3D4E6B")),
            ("TEXTCOLOR",     (0,0), (0,-1), rl_colors.white),
            ("BACKGROUND",    (2,0), (2,-1), rl_colors.HexColor("#3D4E6B")),
            ("TEXTCOLOR",     (2,0), (2,-1), rl_colors.white),
            ("FONTNAME",      (0,0), (-1,-1), "Helvetica"),
            ("FONTSIZE",      (0,0), (-1,-1), 10),
            ("GRID",          (0,0), (-1,-1), 0.5, rl_colors.HexColor("#ccc")),
            ("TOPPADDING",    (0,0), (-1,-1), 5),
            ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ]))
        elems.append(_t); elems.append(Spacer(1, 0.3*cm))

        # Críticos
        _crit = stock[stock["Stock Actual"] < U].sort_values("Stock Actual").head(12)
        if not _crit.empty:
            elems.append(Paragraph("Productos Críticos (bajo umbral o negativos)", styles["Heading2"]))
            _rows = [["Producto", "Depósito", "Stock", "Disponible"]]
            for _, r in _crit.iterrows():
                _dn = r.get("Disponible Neto", r["Stock Actual"])
                _rows.append([r["Producto"][:40], r["Deposito"],
                               f"{r['Stock Actual']:,.1f}", f"{_dn:,.1f}"])
            _tc = Table(_rows, colWidths=[9*cm, 3.5*cm, 2.5*cm, 2.5*cm])
            _tc.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#F5A800")),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 9),
                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#fffbf0")]),
            ]))
            elems.append(_tc); elems.append(Spacer(1, 0.3*cm))

    # ── Entregas pendientes ──────────────────────────────────────────────────
    if not ent.empty:
        elems.append(Paragraph("Entregas Pendientes — Resumen por Producto", styles["Heading2"]))
        _pend_g = (ent[ent["pendiente"] > 0]
                   .groupby("producto")
                   .agg(Clientes=("cliente","nunique"), Pendiente=("pendiente","sum"))
                   .reset_index().sort_values("Pendiente", ascending=False).head(12))
        if not _pend_g.empty:
            _re = [["Producto","Clientes","Vol. Pendiente"]]
            for _, r in _pend_g.iterrows():
                _re.append([r["producto"][:45], str(r["Clientes"]), f"{r['Pendiente']:,.0f}"])
            _te = Table(_re, colWidths=[10*cm, 3*cm, 4*cm])
            _te.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#3D4E6B")),
                ("TEXTCOLOR",     (0,0), (-1,0), rl_colors.white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 9),
                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#f0f4f8")]),
            ]))
            elems.append(_te); elems.append(Spacer(1, 0.3*cm))

    # ── Sin Entregar MG ──────────────────────────────────────────────────────
    if not mg.empty:
        _mg_p = mg[mg["pendiente"] > 0]
        if not _mg_p.empty:
            elems.append(Paragraph(f"Sin Entregar MacroGest — {len(_mg_p)} pendientes", styles["Heading2"]))
            _id_col_mg = "rto" if "rto" in _mg_p.columns else (_mg_p.columns[0] if len(_mg_p.columns) else "pendiente")
            _mg_top = (_mg_p.groupby("cliente")
                       .agg(Items=(_id_col_mg,"nunique"), Pendiente=("pendiente","sum"))
                       .reset_index().sort_values("Pendiente", ascending=False).head(10))
            _rm = [["Cliente","Remitos","Pendiente"]]
            for _, r in _mg_top.iterrows():
                _rm.append([r["cliente"][:40], str(r["Items"]), f"{r['Pendiente']:,.0f}"])
            _tmg = Table(_rm, colWidths=[10*cm, 3*cm, 4*cm])
            _tmg.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), rl_colors.HexColor("#3D4E6B")),
                ("TEXTCOLOR",     (0,0), (-1,0), rl_colors.white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 9),
                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#f0f4f8")]),
            ]))
            elems.append(_tmg); elems.append(Spacer(1, 0.3*cm))

    # ── Footer ───────────────────────────────────────────────────────────────
    elems.append(Spacer(1, 0.5*cm))
    elems.append(Paragraph(
        f"<font size=8 color='#888'>La Clementina S.A. — San Jorge, Santa Fe | "
        f"Generado: {now_ar().strftime('%d/%m/%Y %H:%M')} | Confidencial</font>",
        styles["Normal"]
    ))
    doc.build(elems)
    return buf.getvalue()


@st.cache_data(ttl=1800, show_spinner=False)
def obtener_lotes_vencimiento() -> pd.DataFrame:
    conn = conectar_db()
    df = _rsql("""SELECT codigo, producto, unidad, deposito, lote,
                         stock, fecha_vencimiento, fecha_fabricacion, estado, fecha_importacion
                  FROM lotes_vencimiento
                  WHERE estado = 'activa'
                  ORDER BY fecha_vencimiento ASC""", conn)
    conn.close()
    return df


def importar_lotes_vencimiento(df_raw: pd.DataFrame) -> tuple[int, int]:
    """
    Importa lotes desde el Excel de MacroGest (lote_vencimiento.xlsx).
    Retorna (filas_importadas, filas_con_vencimiento).
    Reemplaza todos los lotes activos previos.
    """
    from datetime import datetime as _dt
    _ahora = _dt.now().strftime("%d/%m/%Y %H:%M")

    # Normalizar columnas
    df_raw.columns = [str(c).strip().lower() for c in df_raw.columns]

    # Mapeo flexible de columnas
    _col_map = {
        "codigo":    next((c for c in df_raw.columns if c in ["codigo","código"]), None),
        "producto":  next((c for c in df_raw.columns if "descripcion" in c or "descripción" in c or "producto" in c), None),
        "unidad":    next((c for c in df_raw.columns if "unidad" in c), None),
        "deposito":  next((c for c in df_raw.columns if "deposito" in c or "depósito" in c), None),
        "lote":      next((c for c in df_raw.columns if c == "serie" or c == "lote"), None),
        "stock":     next((c for c in df_raw.columns if c in ["antidad","cantidad","stock","stock_actual","existencia","saldo","qty"]), None),
        "venc":      next((c for c in df_raw.columns if "vencimiento" in c and "muestra" not in c), None),
        "fabric":    next((c for c in df_raw.columns if "fabricacion" in c or "fabricación" in c), None),
    }

    if not _col_map["producto"]:
        raise ValueError(f"Columna de producto no encontrada. Disponibles: {list(df_raw.columns)}")

    conn = conectar_db()
    # Marcar todos los anteriores como inactivos (reemplazo completo)
    conn.execute("UPDATE lotes_vencimiento SET estado='inactiva' WHERE estado='activa'")

    filas = 0
    con_venc = 0
    rows_to_insert = []
    for _, r in df_raw.iterrows():
        _prod = safe_str(r.get(_col_map["producto"], "")).strip()
        if not _prod:
            continue
        _cod   = safe_str(r.get(_col_map["codigo"], "")) if _col_map["codigo"] else ""
        _uni   = safe_str(r.get(_col_map["unidad"], "")) if _col_map["unidad"] else ""
        _dep   = safe_str(r.get(_col_map["deposito"], "")) if _col_map["deposito"] else ""
        _lote  = safe_str(r.get(_col_map["lote"], "")) if _col_map["lote"] else ""
        _stk   = safe_float(r.get(_col_map["stock"], 0)) if _col_map["stock"] else 0.0
        _venc  = None
        _fab   = None
        if _col_map["venc"]:
            _v = r.get(_col_map["venc"])
            if pd.notna(_v):
                try:
                    _venc = pd.Timestamp(_v).strftime("%d/%m/%Y")
                    con_venc += 1
                except Exception:
                    pass
        if _col_map["fabric"]:
            _f = r.get(_col_map["fabric"])
            if pd.notna(_f):
                try:
                    _fab = pd.Timestamp(_f).strftime("%d/%m/%Y")
                except Exception:
                    pass
        rows_to_insert.append((_cod, _prod, _uni, _dep, _lote, _stk, _venc, _fab, "activa", _ahora))
        filas += 1

    _ph = "%s" if IS_POSTGRES else "?"
    _sql_lv = (
        f"INSERT INTO lotes_vencimiento "
        f"(codigo,producto,unidad,deposito,lote,stock,fecha_vencimiento,fecha_fabricacion,estado,fecha_importacion) "
        f"VALUES ({','.join([_ph]*10)})"
    )
    conn.cursor().executemany(_sql_lv, rows_to_insert)
    conn.commit()
    conn.close()
    return filas, con_venc


def exportar_macrogest_format(stock_df):
    """Excel en el formato de importación de MacroGest."""
    if stock_df.empty: return b""
    df = stock_df.copy()
    # Aseguramos stock por lote si disponible
    stk_lote = obtener_stock_con_lote()
    if not stk_lote.empty:
        out_df = stk_lote.rename(columns={
            "Código": "codigo", "Producto": "descripcion_1",
            "Unidad": "unidad_medida", "Lote": "lote",
            "Deposito": "deposito", "Stock Actual": "stock_actual"
        })[["codigo","descripcion_1","unidad_medida","deposito","lote","stock_actual"]]
    else:
        out_df = df.rename(columns={
            "Código": "codigo", "Producto": "descripcion_1",
            "Unidad": "unidad_medida",
            "Deposito": "deposito", "Stock Actual": "stock_actual"
        })
        out_df["lote"] = "S/L"
        out_df = out_df[["codigo","descripcion_1","unidad_medida","deposito","lote","stock_actual"]]
    return to_excel_bytes(out_df, "Exportacion_MacroGest")

# ─────────────────────────────────────────────────────────────────────────────
# 9. EMAIL
# ─────────────────────────────────────────────────────────────────────────────
def enviar_email_alerta(stock_bajo, pendientes_viejos):
    smtp_server = obtener_metadata("smtp_server") or ""
    smtp_port   = int(obtener_metadata("smtp_port") or 587)
    smtp_user   = obtener_metadata("smtp_user")   or ""
    smtp_pass   = obtener_metadata("smtp_pass")   or ""
    dest        = obtener_metadata("email_dest")  or ""
    if not all([smtp_server, smtp_user, smtp_pass, dest]):
        return False, "Configuración SMTP incompleta. Completar en Configuración → Email."
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"⚠️ Alerta Stock — La Clementina S.A. — {now_ar().strftime('%d/%m/%Y')}"
        msg["From"]    = smtp_user
        msg["To"]      = dest

        html_rows_stock = "".join(
            f"<tr><td>{r['Producto']}</td><td>{r['Deposito']}</td>"
            f"<td style='color:{'red' if r['Stock Actual']<0 else 'orange'};font-weight:bold'>"
            f"{r['Stock Actual']:,.1f} {r['Unidad']}</td></tr>"
            for _, r in stock_bajo.head(20).iterrows()
        ) if not stock_bajo.empty else "<tr><td colspan=3>Sin alertas</td></tr>"

        html = f"""
        <html><body style="font-family:Arial,sans-serif;color:#333">
        <h2>⚠️ Reporte de Alertas — La Clementina S.A.</h2>
        <p>Generado: {now_ar().strftime('%d/%m/%Y %H:%M')}</p>
        <h3>📦 Stock Bajo / Negativo</h3>
        <table border=1 cellpadding=6 cellspacing=0 style="border-collapse:collapse;width:100%">
        <tr style="background:#007bff;color:white"><th>Producto</th><th>Depósito</th><th>Stock</th></tr>
        {html_rows_stock}
        </table>
        """
        if pendientes_viejos > 0:
            html += f"<h3>⏳ Entregas con +30 días pendientes: <b style='color:red'>{pendientes_viejos}</b></h3>"
        html += "</body></html>"

        msg.attach(MIMEText(html, "html"))
        with smtplib.SMTP(smtp_server, smtp_port) as s:
            s.starttls()
            s.login(smtp_user, smtp_pass)
            s.send_message(msg)
        return True, f"Email enviado a {dest}"
    except Exception as e:
        return False, str(e)

# ─────────────────────────────────────────────────────────────────────────────
# 10. PARSER ENTREGAS EXCEL (igual que versión anterior)
# ─────────────────────────────────────────────────────────────────────────────
def parsear_entregas_excel(archivo):
    registros = []

    def _parse_hoja(sheet, header_row, col_map, hoja_tag, deposito_default):
        try:
            df = pd.read_excel(archivo, sheet_name=sheet, header=header_row)
            df.columns = [str(c).strip() for c in df.columns]
            fecha_col = col_map.get("fecha")
            if fecha_col and fecha_col in df.columns:
                df[fecha_col] = pd.to_datetime(df[fecha_col], errors="coerce")
            for _, r in df.iterrows():
                prod = safe_str(r.get(col_map.get("producto","PRODUCTO"),""))
                if not prod: continue
                dep = safe_str(r.get("DEPOSITO","")) if "DEPOSITO" in df.columns else ""
                registros.append({
                    "hoja":              hoja_tag,
                    "rto":               safe_str(r.get(col_map.get("rto",""),"")) if col_map.get("rto") else "",
                    "dia_recibido":      safe_fecha(r[fecha_col]) if fecha_col else "",
                    "cliente":           safe_str(r.get(col_map.get("cliente","CLIENTE"),"")) ,
                    "deposito":          (f"BAYER DEP {dep}" if dep else deposito_default) if hoja_tag=="BAYER DIRECTA" else deposito_default,
                    "cantidad_comprada": safe_float(r.get(col_map.get("comprado","CANTIDAD COMPRADA"),0)),
                    "producto":          prod,
                    "lote":              safe_str(r.get(col_map.get("lote",""),"")) if col_map.get("lote") else "",
                    "cant_entregada":    safe_float(r.get(col_map.get("entregado","CANT. ENTREGADA"),0)),
                    "pendiente":         safe_float(r.get(col_map.get("pendiente","PENDIENTE"),0)),
                    "estado":            safe_str(r.get(col_map.get("estado","ESTADO"),"")) ,
                    "vendedor":          safe_str(r.get(col_map.get("vendedor","VENDEDOR"),"")) ,
                })
        except Exception as e:
            st.warning(f"Hoja '{sheet}': {e}")

    _parse_hoja("LA CLEMENTINA S.A", 1,
                {"fecha":"DIA RECIBIDO","rto":"RTO MONSANTO","cliente":"CLIENTE",
                 "producto":"PRODUCTO","comprado":"CANTIDAD COMPRADA",
                 "entregado":"CANT. ENTREGADA","pendiente":"PENDIENTE",
                 "estado":"ESTADO","vendedor":"VENDEDOR"},
                "LA CLEMENTINA S.A", "LA CLEMENTINA")

    _parse_hoja("LCAGRO S.A", 1,
                {"fecha":"DIA RECIBIDO","rto":"RTO MONSANTO","cliente":"CLIENTE",
                 "producto":"PRODUCTO","comprado":"CANTIDAD COMPRADA",
                 "entregado":"CANT. ENTREGADA","pendiente":"PENDIENTE",
                 "estado":"ESTADO","vendedor":"VENDEDOR"},
                "LCAGRO S.A", "LCAGRO")

    _parse_hoja("MERC CONSIGNADO BAYER DEP55", 2,
                {"fecha":"DIA","cliente":"PRODUCTOR","producto":"PRODUCTO",
                 "lote":"LOTE","comprado":"CANTIDAD","entregado":"CANTIDAD ENT",
                 "pendiente":"CANTIDAD PEND","estado":"ESTADO","vendedor":"VENDEDOR"},
                "BAYER DEP55", "DEP 55")

    _parse_hoja("MERC. FACT DIRECTA BAYER 43-60", 1,
                {"fecha":"DIA RECIBIDO","rto":"RTO BAYER","cliente":"CLIENTE",
                 "producto":"PRODUCTO","lote":"NRO LOTE","comprado":"CANTIDAD COMPRADA",
                 "entregado":"CANT. ENTREGADA","pendiente":"PENDIENTE",
                 "estado":"ESTADO","vendedor":"VENDEDOR"},
                "BAYER DIRECTA", "BAYER DIRECTO")

    return pd.DataFrame(registros) if registros else pd.DataFrame()

# ─────────────────────────────────────────────────────────────────────────────
# 10b. QUERIES PLAN COMERCIAL
# ─────────────────────────────────────────────────────────────────────────────
CAMPANA_ACTUAL = "2026-2027"

PRODUCTOS_FOCO_DEFAULT = [
    ("Semilla Maíz (Híbridos Bayer)", "Bolsas"),
    ("Semilla Soja (Autógamas)",       "Bolsas"),
    ("Round Up / Glifosato",           "Litros"),
    ("Fungicidas Línea Bayer",         "Litros"),
    ("Adengo (Herbicida Maíz)",        "Litros"),
    ("Seegrown (Estimulante)",         "Litros"),
]

DISTRIBUCION_OBJETIVO = {
    "Semillas autógamas": 30,
    "Agroquímicos":        30,
    "Fertilizantes":       30,
    "Otros / Servicios":   10,
}

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_metas_campana(campana=CAMPANA_ACTUAL):
    conn = conectar_db()
    df = _rsql("SELECT * FROM metas_campana WHERE campana=?", conn, params=(campana,))
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_cartera(vendedor=None, campana=CAMPANA_ACTUAL):
    conn = conectar_db()
    if vendedor:
        df = _rsql("SELECT * FROM cartera_clientes WHERE vendedor=? AND campana=? ORDER BY tipo, cliente",
                   conn, params=(vendedor, campana))
    else:
        df = _rsql("SELECT * FROM cartera_clientes WHERE campana=? ORDER BY vendedor, tipo, cliente",
                   conn, params=(campana,))
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_reportes(vendedor=None, campana=CAMPANA_ACTUAL):
    conn = conectar_db()
    if vendedor:
        df = _rsql("SELECT * FROM reportes_semanales WHERE vendedor=? AND campana=? ORDER BY fecha_semana DESC",
                   conn, params=(vendedor, campana))
    else:
        df = _rsql("SELECT * FROM reportes_semanales WHERE campana=? ORDER BY fecha_semana DESC",
                   conn, params=(campana,))
    conn.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_productos_foco(campana=CAMPANA_ACTUAL):
    conn = conectar_db()
    df = _rsql("SELECT * FROM productos_foco WHERE campana=? ORDER BY prioridad", conn, params=(campana,))
    conn.close()
    if df.empty:
        conn2 = conectar_db()
        for i, (prod, uni) in enumerate(PRODUCTOS_FOCO_DEFAULT, 1):
            try:
                conn2.execute("INSERT OR IGNORE INTO productos_foco (campana,producto,unidad,meta_total,prioridad) VALUES (?,?,?,?,?)",
                              (campana, prod, uni, 0, i))
            except: pass
        conn2.commit(); conn2.close()
        conn3 = conectar_db()
        df = _rsql("SELECT * FROM productos_foco WHERE campana=? ORDER BY prioridad", conn3, params=(campana,))
        conn3.close()
    return df

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_ventas_detalle(vendedor=None, campana=CAMPANA_ACTUAL):
    conn = conectar_db()
    if vendedor:
        df = _rsql("SELECT * FROM ventas_detalle WHERE vendedor=? AND campana=? ORDER BY fecha DESC",
                   conn, params=(vendedor, campana))
    else:
        df = _rsql("SELECT * FROM ventas_detalle WHERE campana=? ORDER BY vendedor, fecha DESC",
                   conn, params=(campana,))
    conn.close()
    return df

def parsear_macrogest_ventas(archivo, vendedor, campana=CAMPANA_ACTUAL):
    """
    Lee exportación MacroGest con columnas:
    cuenta, deno_cuenta, cuit_cuenta, articulo, descripcion,
    precio, cantidad, entregada, fecha, localidad, observaciones_gen, numero
    Devuelve (df_cartera, df_ventas) listos para insertar.
    """
    try:
        df = pd.read_excel(archivo)
    except:
        try:
            df = pd.read_csv(archivo)
        except:
            return pd.DataFrame(), pd.DataFrame()

    df.columns = [str(c).strip().lower().replace(" ","_") for c in df.columns]

    def _f(col, default=""):
        return safe_str(col) if col in df.columns else default

    # Normalizar precio/cantidad (pueden venir con coma decimal)
    def parse_num(v):
        try:
            return float(str(v).replace(",",".").replace(" ",""))
        except: return 0.0

    filas_ventas = []
    for _, r in df.iterrows():
        cliente = safe_str(r.get("deno_cuenta",""))
        if not cliente: continue
        precio   = parse_num(r.get("precio",  0))
        cantidad = parse_num(r.get("cantidad", 0))
        entregada= parse_num(r.get("entregada",0))
        filas_ventas.append({
            "campana":       campana,
            "vendedor":      vendedor,
            "cuenta":        safe_str(r.get("cuenta","")),
            "cliente":       cliente,
            "cuit":          safe_str(r.get("cuit_cuenta","")),
            "articulo":      safe_str(r.get("articulo","")),
            "descripcion":   safe_str(r.get("descripcion","")),
            "precio":        precio,
            "cantidad":      cantidad,
            "entregada":     entregada,
            "importe_total": precio * cantidad,
            "fecha":         safe_str(r.get("fecha","")),
            "fecha_entrega": safe_str(r.get("fecha_entrega","")),
            "localidad":     safe_str(r.get("localidad","")),
            "observaciones": safe_str(r.get("observaciones_gen","")),
            "numero_pedido": safe_str(r.get("numero",""))
        })

    df_v = pd.DataFrame(filas_ventas)
    if df_v.empty:
        return pd.DataFrame(), pd.DataFrame()

    # Construir cartera: un registro por cliente con totales
    cart = (df_v.groupby(["cuenta","cliente","cuit"])
            .agg(
                importe_total=("importe_total","sum"),
                localidad=("localidad","first"),
                fecha=("fecha","max"),
            ).reset_index())

    # Clasificación automática Pareto 80/20
    cart = cart.sort_values("importe_total", ascending=False).reset_index(drop=True)
    total_imp = cart["importe_total"].sum()
    cart["acum"] = cart["importe_total"].cumsum()
    cart["pct_acum"] = cart["acum"] / total_imp if total_imp > 0 else 0
    # Los que acumulan hasta el 80% = premium
    umbral_idx = (cart["pct_acum"] <= 0.80).sum()
    cart["tipo"] = "activo"
    cart.loc[:umbral_idx, "tipo"] = "premium"

    df_cartera = pd.DataFrame({
        "vendedor":              vendedor,
        "cliente":               cart["cliente"],
        "tipo":                  cart["tipo"],
        "superficie_ha":         0.0,
        "potencial_facturacion": cart["importe_total"].round(2),
        "field_view":            0,
        "ultima_compra":         cart["fecha"].apply(lambda x: str(x)[:10] if len(str(x))>=10 else ""),
        "estado":                "activo",
        "observaciones":         cart["localidad"],
        "campana":               campana,
    })
    return df_cartera, df_v

def parsear_sin_entregar_macrogest(archivo, vendedor=""):
    """
    Lee exportacion MacroGest de pedidos sin entregar.
    Columnas: cuenta, deno_cuenta, articulo, descripcion,
    precio, cantidad, entregada, fecha, localidad, estado, numero.
    Mapea a tabla entregas con hoja='MACROGEST'.
    Calcula pendiente = cantidad - entregada.
    """
    try:
        df = pd.read_excel(archivo)
    except Exception:
        try:
            df = pd.read_csv(archivo)
        except Exception:
            return pd.DataFrame()
    df.columns = [str(c).strip().lower().replace(" ","_") for c in df.columns]

    # Vectorizado: mucho más rápido que iterrows()
    def _to_num(series):
        return pd.to_numeric(
            series.astype(str).str.replace(",", ".", regex=False).str.replace(" ", "", regex=False),
            errors="coerce"
        ).fillna(0.0)

    df["cliente"]  = df.get("deno_cuenta", pd.Series("", index=df.index)).astype(str).str.strip()
    df = df[df["cliente"].str.len() > 0].copy()
    if df.empty:
        return pd.DataFrame()

    df["cantidad_comprada"] = _to_num(df.get("cantidad",  pd.Series(0, index=df.index)))
    df["cant_entregada"]    = _to_num(df.get("entregada", pd.Series(0, index=df.index)))
    df["pendiente"]         = (df["cantidad_comprada"] - df["cant_entregada"]).clip(lower=0).round(4)

    def _fmt_fecha(s):
        try:    return pd.to_datetime(s, errors="coerce").dt.strftime("%d/%m/%Y").fillna("")
        except: return pd.Series("", index=s.index)
    df["dia_recibido"] = _fmt_fecha(df.get("fecha", pd.Series("", index=df.index)))

    out = pd.DataFrame({
        "hoja":              "MACROGEST",
        "rto":               df.get("numero",          pd.Series("", index=df.index)).astype(str).str.strip(),
        "dia_recibido":      df["dia_recibido"],
        "cliente":           df["cliente"],
        "deposito":          df.get("deposito",         pd.Series("MacroGest", index=df.index)).astype(str).str.strip().replace("", "MacroGest"),
        "cantidad_comprada": df["cantidad_comprada"],
        "producto":          df.get("descripcion",      pd.Series("", index=df.index)).astype(str).str.strip(),
        "lote":              df.get("codigo_sinonimo",  pd.Series("S/L", index=df.index)).astype(str).str.strip().replace("", "S/L"),
        "cant_entregada":    df["cant_entregada"],
        "pendiente":         df["pendiente"],
        "estado":            df.get("estado",           pd.Series("", index=df.index)).astype(str).str.strip(),
        "vendedor":          vendedor,
    })
    return out.reset_index(drop=True)

def ventas_reales_por_vendedor(campana=CAMPANA_ACTUAL):
    """
    Combina ventas_detalle (MacroGest) + entregas para medir performance real.
    ventas_detalle tiene precedencia; entregas se usa como fallback.
    """
    df_mg = obtener_ventas_detalle(campana=campana)
    if not df_mg.empty:
        r = (df_mg.groupby("vendedor")
             .agg(
                 Importe_Total=("importe_total","sum"),
                 Entregado_Total=("entregada","sum"),
                 Cant_Total=("cantidad","sum"),
                 Clientes_Activos=("cliente","nunique"),
                 Productos_Distintos=("descripcion","nunique"),
             ).reset_index())
        r["% Entregado"] = (r["Entregado_Total"] / r["Cant_Total"].replace(0,1) * 100).round(1)
        return r

    # Fallback: datos de entregas
    ent = obtener_entregas()
    if ent.empty: return pd.DataFrame()
    r = (ent.groupby("vendedor")
         .agg(Importe_Total=("cantidad_comprada","sum"),
              Entregado_Total=("cant_entregada","sum"),
              Cant_Total=("cantidad_comprada","sum"),
              Clientes_Activos=("cliente","nunique"),
              Productos_Distintos=("producto","nunique"))
         .reset_index())
    r["% Entregado"] = (r["Entregado_Total"] / r["Importe_Total"].replace(0,1) * 100).round(1)
    return r

def gauge_kpi(valor, meta, titulo, unidad=""):
    """Plotly gauge chart para un KPI individual."""
    pct = min((valor / meta * 100) if meta > 0 else 0, 150)
    color = "#28a745" if pct >= 90 else ("#ffc107" if pct >= 60 else "#dc3545")
    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=valor,
        delta={"reference": meta, "valueformat": ",.0f"},
        title={"text": titulo, "font": {"size": 13}},
        number={"suffix": f" {unidad}", "valueformat": ",.1f"},
        gauge={
            "axis": {"range": [0, max(meta * 1.3, valor * 1.1, 1)]},
            "bar":  {"color": color},
            "steps": [
                {"range": [0, meta * 0.6],  "color": "#fff0f0"},
                {"range": [meta * 0.6, meta * 0.9],  "color": "#fffbf0"},
                {"range": [meta * 0.9, meta * 1.3],  "color": "#f0fff4"},
            ],
            "threshold": {"line": {"color": "black", "width": 3}, "value": meta},
        }
    ))
    fig.update_layout(height=220, margin=dict(l=10, r=10, t=40, b=10))
    return fig

# ─────────────────────────────────────────────────────────────────────────────
# 11. INIT
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_resource(show_spinner=False)
def _inicializar_db_una_vez() -> bool:
    inicializar_db()
    return (not IS_POSTGRES) or conectar_db()._pg

if not _inicializar_db_una_vez():
    _inicializar_db_una_vez.clear()

# Session state
_defaults = {
    "qr_detectado":        "Todos",
    "wa_numero":           None,
    "umbral_alerta":       None,
    "mov_pendiente":       None,
    "ultimo_qr_procesado": None,
    "authenticated":       False,
    "user_rol":            "operador",
    "user_nombre":         "",
    "username":            "",
    "trans_pendiente":     None,
    "deposito_global":     "Todos",
    "dark_mode":           False,
}
for k, v in _defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Cargar parámetros persistidos desde DB (solo primera vez)
if st.session_state.wa_numero is None:
    st.session_state.wa_numero = obtener_metadata("wa_numero") or "5493406123456"
if st.session_state.umbral_alerta is None:
    stored = obtener_metadata("umbral_alerta")
    st.session_state.umbral_alerta = int(stored) if stored else 20

# ─────────────────────────────────────────────────────────────────────────────
# 12. AUTH GATE
# ─────────────────────────────────────────────────────────────────────────────
try:
    auth_enabled = obtener_metadata("auth_enabled") == "1"
except Exception:
    auth_enabled = False
if auth_enabled and not st.session_state.get("authenticated"):
    mostrar_login()
    st.stop()

# Header con usuario logueado + modo oscuro
# Filtro de depósito global
_deps_global_opts = ["Todos"]
try:
    _stk_deps = obtener_stock_full()
    if not _stk_deps.empty:
        _deps_global_opts += sorted(_stk_deps["Deposito"].unique().tolist())
except Exception:
    pass

_head_cols = st.columns([3, 2, 1, 1, 1])
with _head_cols[1]:
    _dep_sel = st.selectbox("🏭 Depósito", _deps_global_opts, key="deposito_global",
                             label_visibility="collapsed",
                             help="Filtro global de depósito — afecta Panel, Stock Físico e Historial")
with _head_cols[2]:
    if "dark_mode" not in st.session_state:
        st.session_state.dark_mode = False
    if st.toggle("🌙", value=st.session_state.dark_mode, key="dark_toggle", help="Modo oscuro"):
        st.session_state.dark_mode = True
        st.markdown("""<style>
        .main{background:#1a1c21!important;color:#e0e0e0!important}
        .stApp{background:#1a1c21!important}
        .stock-card{background:#2d2f36!important;border-color:#444!important;color:#e0e0e0!important}
        .stock-title{color:#e0e0e0!important}
        .stock-info{color:#aaa!important}
        section[data-testid="stSidebar"]{background:#111!important}
        </style>""", unsafe_allow_html=True)
    else:
        st.session_state.dark_mode = False
with _head_cols[3]:
    _auto_ref = st.selectbox("⏱️ Auto", ["Off", "5 min", "10 min", "30 min"],
                              key="auto_refresh_sel", label_visibility="collapsed",
                              help="Auto-actualizar datos")
    if _auto_ref != "Off":
        _ref_ms = {"5 min": 300000, "10 min": 600000, "30 min": 1800000}[_auto_ref]
        st.markdown(f"""<script>setTimeout(function(){{window.location.reload();}},{_ref_ms});</script>""",
                    unsafe_allow_html=True)
with _head_cols[2]:
    if auth_enabled and st.session_state.get("authenticated"):
        st.caption(f"👤 {st.session_state.user_nombre}")
        if st.button("Salir", key="logout_btn"):
            for k in ("authenticated","user_rol","user_nombre","username"):
                st.session_state[k] = "" if k != "authenticated" else False
            st.rerun(scope="app")
if auth_enabled and st.session_state.get("authenticated"):
    pass  # ya manejado arriba

# ─────────────────────────────────────────────────────────────────────────────
# 13. TABS PRINCIPALES
# ─────────────────────────────────────────────────────────────────────────────

# Header corporativo con logo
_logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
_logo_b64  = ""
if os.path.exists(_logo_path):
    with open(_logo_path, "rb") as _lf:
        import base64 as _b64
        _logo_b64 = _b64.b64encode(_lf.read()).decode()

_logo_html = (
    f'<img src="data:image/png;base64,{_logo_b64}" style="height:54px;border-radius:4px">'
    if _logo_b64 else
    f'<div style="background:{_LC_YELLOW};color:{_LC_NAVY};font-weight:900;font-size:1.4rem;'
    f'padding:8px 14px;border-radius:6px;letter-spacing:1px">LC</div>'
)

_user_info = ""
if st.session_state.get("authenticated"):
    _user_info = (f'<span class="lc-badge">👤 {st.session_state.user_nombre}'
                  f' &nbsp;·&nbsp; {st.session_state.user_rol}</span>')

st.markdown(f"""
<div class="lc-header">
    {_logo_html}
    <div style="flex:1">
        <p class="lc-header-title">Control de Depósito — La Clementina S.A.</p>
        <p class="lc-header-sub">Insumos Agropecuarios · Bayer CropScience / Monsanto-Bayer · San Jorge, Santa Fe</p>
    </div>
    {_user_info}
</div>
""", unsafe_allow_html=True)

# session_state para cache lazy por tab (se carga la primera vez que se abre cada tab)

_TAB_LABELS = [
    "⚡ Panel",
    "🔄 Sin Entregar MG",
    "📦 LC / LCAGRO",
    "🌿 Bayer DEP55",
    "🚚 Bayer Directa",
    "📋 Stock Físico",
    "📜 Historial",
    "💲 Valorización",
    "📈 Reportes",
    "⚙️ Configuración",
    "📊 Plan Comercial",
    "🏷️ Lista de Precios",
    "🔍 Trazabilidad",
    "📖 Fichas",
]
# Carga perezosa: con on_change="rerun" solo se ejecuta el cuerpo de la pestaña abierta (tab.open).
try:
    _TABS = st.tabs(_TAB_LABELS, on_change="rerun", key="tabs_principal")
    _LAZY_TABS = True
except TypeError:  # Streamlit viejo sin on_change
    _TABS = st.tabs(_TAB_LABELS)
    _LAZY_TABS = False
tab1, tab11, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9, tab10, tab12, tab_traz, tab_fichas = _TABS


def _tab_abierta(t) -> bool:
    return (not _LAZY_TABS) or bool(t.open)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — PANEL DE CONTROL
# ═══════════════════════════════════════════════════════════════════════════════
@st.fragment
def _render_tab1():

    stock_df = obtener_stock_con_compromisos()
    # Aplicar filtro global de depósito
    _dep_global = st.session_state.get("deposito_global", "Todos")
    if _dep_global != "Todos" and not stock_df.empty:
        stock_df = stock_df[stock_df["Deposito"] == _dep_global]

    if stock_df.empty:
        st.warning("⚠️ Sin datos. Subí el archivo en Configuración.")
        st.caption("Para empezar, andá a ⚙️ Configuración → Importar Stock desde MacroGest y subí el archivo de saldos.")
    else:
        U = st.session_state.umbral_alerta
        for meta, caption in [
            ("ultima_importacion",          "🕐 Última importación stock"),
            ("ultima_importacion_entregas",  "📦 Última importación entregas"),
            ("ultima_importacion_mg",        "🔄 Última importación MacroGest"),
        ]:
            val = obtener_metadata(meta)
            if val: st.caption(f"{caption}: **{val}**")

        # KPIs
        neg_n  = len(stock_df[stock_df["Stock Actual"] < 0])
        bajo_n = len(stock_df[(stock_df["Stock Actual"] >= 0) & (stock_df["Stock Actual"] < U)])
        comp_n = len(stock_df[stock_df["Disponible Neto"] < 0])

        ent_panel = obtener_entregas()  # una sola vez, reutilizada abajo
        venc30 = 0
        if not ent_panel.empty:
            ent_panel["dias_p"] = ent_panel["dia_recibido"].apply(dias_desde)
            venc30 = len(ent_panel[(ent_panel["pendiente"] > 0) & (ent_panel["dias_p"] > 30)])

        # ── KPI TopBar visual prominente ──────────────────────────────────────
        _vol_total = stock_df["Stock Actual"].sum()
        _mg_cache  = st.session_state.get("df_mg_cache")
        _pend_mg   = int(_mg_cache["pendiente"].sum()) if _mg_cache is not None and not _mg_cache.empty else 0
        st.markdown(
            f'<div class="kpi-topbar">'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val">{stock_df["Producto"].nunique()}</span><span class="kpi-topbar-lbl">Productos</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val">{_vol_total:,.0f}</span><span class="kpi-topbar-lbl">Volumen Total</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val kpi-{"red" if neg_n > 0 else "green"}">{neg_n}</span><span class="kpi-topbar-lbl">Negativos</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val kpi-{"yellow" if bajo_n > 0 else "green"}">{bajo_n}</span><span class="kpi-topbar-lbl">Bajo umbral</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val kpi-{"red" if comp_n > 0 else "green"}">{comp_n}</span><span class="kpi-topbar-lbl">Comprometidos</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val kpi-{"yellow" if venc30 > 0 else "green"}">{venc30}</span><span class="kpi-topbar-lbl">Pend. +30d</span></div>'
            f'<div class="kpi-topbar-item"><span class="kpi-topbar-val kpi-{"yellow" if _pend_mg > 0 else "green"}">{_pend_mg:,}</span><span class="kpi-topbar-lbl">Sin entregar MG</span></div>'
            f'</div>',
            unsafe_allow_html=True
        )

        # Alerta inmediata si hay stock negativo
        if neg_n > 0:
            _neg_prods = stock_df[stock_df["Stock Actual"] < 0]["Producto"].unique()
            st.error(
                f"🚨 **{neg_n} productos con stock negativo:** "
                + " · ".join(_neg_prods[:8])
                + (" ..." if len(_neg_prods) > 8 else ""),
                icon="🚨"
            )

        # Alerta lotes vencidos con stock positivo
        _lotes_panel = obtener_lotes_vencimiento()
        if not _lotes_panel.empty:
            def _dias_lote(fv):
                try: return (datetime.strptime(str(fv)[:10], "%d/%m/%Y") - now_ar()).days
                except: return None
            _lotes_panel["_dias"] = _lotes_panel["fecha_vencimiento"].apply(_dias_lote)
            _lv_venc = _lotes_panel[(_lotes_panel["_dias"].notna()) &
                                    (_lotes_panel["_dias"] < 0) &
                                    (_lotes_panel["stock"] > 0)]
            _lv_crit = _lotes_panel[(_lotes_panel["_dias"].notna()) &
                                    (_lotes_panel["_dias"] >= 0) &
                                    (_lotes_panel["_dias"] < 30) &
                                    (_lotes_panel["stock"] > 0)]
            if not _lv_venc.empty:
                st.error(f"⚗️ **{len(_lv_venc)} lotes VENCIDOS con stock positivo** "
                         f"({_lv_venc['stock'].sum():,.1f} unidades) — ver tab Reportes → Vencimientos",
                         icon="⚗️")
            elif not _lv_crit.empty:
                st.warning(f"⏰ **{len(_lv_crit)} lotes vencen en menos de 30 días** "
                           f"({_lv_crit['stock'].sum():,.1f} unidades) — ver Reportes → Vencimientos")

        c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
        with c1: st.metric("Productos",     stock_df["Producto"].nunique(),
                            help="Total de productos distintos con movimientos registrados")
        with c2: st.metric("Volumen Total", f"{stock_df['Stock Actual'].sum():,.0f}",
                            help="Suma de stock actual de todos los productos y depósitos")
        with c3: st.metric("Stock Bajo",    bajo_n,  delta=-bajo_n,  delta_color="inverse",
                            help=f"Productos con stock entre 0 y el umbral ({U}). Atención pero no crítico.")
        with c4: st.metric("Negativo ⚠️",   neg_n,   delta=-neg_n,   delta_color="inverse",
                            help="Productos con stock menor a 0. Requiere corrección inmediata.")
        with c5: st.metric("Comprometido",  comp_n,  delta=-comp_n,  delta_color="inverse",
                            help="Productos donde el stock disponible neto es negativo (stock < compromisos pendientes)")
        with c6: st.metric("Depósitos",     stock_df["Deposito"].nunique(),
                            help="Cantidad de depósitos/ubicaciones con stock registrado")
        with c7: st.metric("Pend. +30d ⏳", venc30,  delta=-venc30,  delta_color="inverse",
                            help="Pedidos de entrega con más de 30 días de antigüedad sin completar")

        # WhatsApp: alerta crítica + resumen KPIs del día
        wa = st.session_state.wa_numero
        _wa_col1, _wa_col2 = st.columns(2)
        if wa:
            with _wa_col1:
                if neg_n > 0 or bajo_n > 0:
                    alertas_wa = stock_df[stock_df["Stock Actual"] < U].head(15)
                    lineas = [f"⚠️ *Alerta Stock* — {now_ar().strftime('%d/%m/%Y')}",
                              f"La Clementina S.A."]
                    for _, r in alertas_wa.iterrows():
                        lineas.append(f"• {r['Producto']}: {r['Stock Actual']:,.1f} {r['Unidad']} ({r['Deposito']})")
                    st.link_button("📱 Enviar alerta WhatsApp",
                                   f"https://wa.me/{wa}?text={urllib.parse.quote(chr(10).join(lineas))}",
                                   use_container_width=True)
                else:
                    st.caption("✅ Sin alertas críticas de stock")
            with _wa_col2:
                _pend_wa = int(ent_panel["pendiente"].sum()) if not ent_panel.empty else 0
                _kpi_lines = [
                    f"📊 *Resumen LC — {now_ar().strftime('%d/%m/%Y %H:%M')}*",
                    f"Productos: {stock_df['Producto'].nunique()} · Vol: {stock_df['Stock Actual'].sum():,.0f}",
                    f"🔴 Negativos: {neg_n} · 🟡 Bajo umbral: {bajo_n}",
                    f"📦 Entregas pendientes: {_pend_wa:,}",
                    f"_La Clementina S.A. — San Jorge_",
                ]
                st.link_button("📤 Compartir KPIs del día",
                               f"https://wa.me/{wa}?text={urllib.parse.quote(chr(10).join(_kpi_lines))}",
                               use_container_width=True)
        else:
            st.caption("Configurá tu número WhatsApp en ⚙️ Configuración para habilitar compartir.")

        st.markdown("---")

        # Semáforos por producto — tabla compacta y filtrable
        with st.expander("🚦 Estado de Stock por Producto", expanded=False):
            _prod_comp = obtener_productos_completo()
            _stk_sem = stock_df.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
            if not _prod_comp.empty and "stock_minimo" in _prod_comp.columns:
                _stk_sem = _stk_sem.merge(
                    _prod_comp[["nombre","stock_minimo"]].rename(columns={"nombre":"Producto"}),
                    on="Producto", how="left"
                )
                _stk_sem["stock_minimo"] = _stk_sem["stock_minimo"].fillna(0)
            else:
                _stk_sem["stock_minimo"] = 0

            def _estado_sem(row):
                _u = row["stock_minimo"] if row["stock_minimo"] > 0 else U
                if row["Stock Actual"] < 0:        return "🔴 Negativo"
                elif row["Stock Actual"] < _u:     return "🟡 Bajo umbral"
                else:                              return "🟢 OK"

            _stk_sem["Estado"]  = _stk_sem.apply(_estado_sem, axis=1)
            _stk_sem["Mínimo"]  = _stk_sem["stock_minimo"].apply(lambda x: int(x) if x > 0 else f"global ({U})")
            _stk_sem = _stk_sem.sort_values(
                "Estado", key=lambda s: s.map({"🔴 Negativo": 0, "🟡 Bajo umbral": 1, "🟢 OK": 2})
            )

            # Resumen por estado
            _cnt = _stk_sem["Estado"].value_counts()
            _sa, _sb, _sc = st.columns(3)
            _sa.metric("🔴 Negativos",    _cnt.get("🔴 Negativo", 0))
            _sb.metric("🟡 Bajo umbral",  _cnt.get("🟡 Bajo umbral", 0))
            _sc.metric("🟢 OK",           _cnt.get("🟢 OK", 0))

            st.markdown("---")
            # Filtro por estado
            _fil_est = st.radio("Mostrar", ["Todos", "🔴 Negativos", "🟡 Bajo umbral", "🟢 OK"],
                                horizontal=True, key="sem_filtro")
            _df_sem_show = _stk_sem.copy()
            if _fil_est == "🔴 Negativos":    _df_sem_show = _df_sem_show[_df_sem_show["Estado"] == "🔴 Negativo"]
            elif _fil_est == "🟡 Bajo umbral": _df_sem_show = _df_sem_show[_df_sem_show["Estado"] == "🟡 Bajo umbral"]
            elif _fil_est == "🟢 OK":          _df_sem_show = _df_sem_show[_df_sem_show["Estado"] == "🟢 OK"]

            st.dataframe(
                _df_sem_show[["Estado","Producto","Unidad","Stock Actual","Mínimo"]]
                .rename(columns={"Stock Actual":"Stock"}),
                use_container_width=True, hide_index=True,
                column_config={
                    "Estado":  st.column_config.TextColumn("Estado", width="small"),
                    "Stock":   st.column_config.NumberColumn("Stock", format="%.1f"),
                }
            )
            if not _df_sem_show.empty:
                st.download_button("📥 Exportar estado de stock",
                                   data=to_excel_bytes(_df_sem_show[["Estado","Producto","Unidad","Stock Actual","Mínimo"]], "Estado_Stock"),
                                   file_name=f"estado_stock_{now_ar().strftime('%Y%m%d')}.xlsx",
                                   key="dl_sem")

        # Proyección de agotamiento
        with st.expander("📅 Proyección de Agotamiento", expanded=False):
            st.caption("Estimación de días de cobertura por producto basada en salidas de los últimos 90 días.")
            _rot = calcular_rotacion_stock(90)
            if _rot.empty:
                st.info("Sin historial de movimientos para calcular proyección.")
            else:
                _rot_show = _rot[_rot["Días_Cobertura"].notna()].copy()
                _rot_show["Alerta"] = _rot_show["Días_Cobertura"].apply(
                    lambda d: "🔴 Crítico (<15d)" if d < 15 else ("🟡 Bajo (<45d)" if d < 45 else "🟢 OK")
                )
                _rp1, _rp2 = st.columns([2, 1])
                with _rp1:
                    fig_rot = px.bar(
                        _rot_show.sort_values("Días_Cobertura").head(20),
                        x="Días_Cobertura", y="Producto", orientation="h",
                        color="Días_Cobertura",
                        color_continuous_scale=["#dc3545","#ffc107","#28a745"],
                        title="Días de cobertura — Top 20 productos más críticos",
                        labels={"Días_Cobertura": "Días"}
                    )
                    fig_rot.update_layout(height=420, showlegend=False, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig_rot, use_container_width=True)
                with _rp2:
                    st.dataframe(
                        _rot_show[["Producto","Stock Actual","Sal_Diarias","Días_Cobertura","Alerta"]]
                        .rename(columns={"Stock Actual":"Stock","Sal_Diarias":"Sal/día","Días_Cobertura":"Días"})
                        .round(1),
                        use_container_width=True, hide_index=True
                    )
                st.download_button("📥 Exportar Proyección (.xlsx)",
                                   data=to_excel_bytes(_rot_show, "Proyeccion"),
                                   file_name="proyeccion_agotamiento.xlsx")

        # Gráficos
        with st.expander("📊 Gráficos y Comparativas", expanded=False):
            _gtabs = st.tabs(["📦 Por Depósito", "🏆 Top Productos", "⚖️ Stock vs Compromisos", "📈 Evolución", "🔤 Clasificación ABC", "🗺️ Treemap"])

            with _gtabs[0]:
                cg1, cg2 = st.columns(2)
                with cg1:
                    dep_g = stock_df.groupby("Deposito")["Stock Actual"].sum().reset_index()
                    fig   = px.bar(dep_g.sort_values("Stock Actual"), x="Stock Actual", y="Deposito",
                                   orientation="h", title="Stock por Depósito", color="Stock Actual",
                                   color_continuous_scale="Blues")
                    fig.update_layout(height=300, showlegend=False, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig, use_container_width=True)
                with cg2:
                    if not ent_panel.empty:
                        est_g = ent_panel.groupby("estado").size().reset_index(name="N")
                        est_g = est_g[est_g["estado"].str.strip() != ""]
                        if not est_g.empty:
                            fig3 = px.pie(est_g, names="estado", values="N",
                                          title="Estado de Entregas", hole=0.4)
                            fig3.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                            st.plotly_chart(fig3, use_container_width=True)

            with _gtabs[1]:
                top = (stock_df.groupby("Producto")["Stock Actual"].sum()
                       .reset_index().sort_values("Stock Actual", ascending=False).head(15))
                fig2 = px.bar(top.sort_values("Stock Actual"), x="Stock Actual", y="Producto",
                              orientation="h", title="Top 15 Productos por Stock",
                              color="Stock Actual", color_continuous_scale="Greens")
                fig2.update_layout(height=420, showlegend=False, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig2, use_container_width=True)

            with _gtabs[2]:
                # Stock vs Compromisos por depósito
                st.caption("Compara el stock disponible contra los compromisos pendientes de entrega en cada depósito.")
                _dep_comp = stock_df.groupby("Deposito").agg(
                    Stock=("Stock Actual","sum"),
                    Comprometido=("Comprometido","sum")
                ).reset_index()
                _dep_comp["Disponible"] = (_dep_comp["Stock"] - _dep_comp["Comprometido"]).clip(lower=0)
                _dep_comp = _dep_comp.sort_values("Stock", ascending=False)
                fig_comp = px.bar(_dep_comp, x="Deposito", y=["Disponible","Comprometido"],
                                  barmode="stack", title="Stock Disponible vs Comprometido por Depósito",
                                  color_discrete_map={"Disponible":"#28a745","Comprometido":"#fd7e14"},
                                  labels={"value":"Unidades","variable":""})
                fig_comp.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_comp, use_container_width=True)
                st.dataframe(
                    _dep_comp.rename(columns={"Stock":"Stock Total","Disponible":"Disponible Neto"}),
                    use_container_width=True, hide_index=True
                )

            with _gtabs[3]:
                # Evolución del stock de un producto
                st.caption("Seleccioná un producto para ver cómo evolucionó su stock en el tiempo.")
                hist_evo = obtener_historial_movimientos()
                if hist_evo.empty:
                    st.info("Sin historial de movimientos.")
                else:
                    prod_evo = st.selectbox("Producto", sorted(stock_df["Producto"].unique()), key="evo_prod")
                    df_evo = hist_evo[hist_evo["Producto"] == prod_evo].copy()
                    if df_evo.empty:
                        st.info("Sin movimientos para este producto.")
                    else:
                        df_evo = df_evo[df_evo["Anulado"] == 0].copy()
                        df_evo["_dt"] = pd.to_datetime(df_evo["Fecha"], dayfirst=True, errors="coerce")
                        df_evo = df_evo.dropna(subset=["_dt"]).sort_values("_dt")
                        df_evo["Delta"] = df_evo.apply(
                            lambda r: r["Cantidad"] if r["Tipo"]=="Entrada" else -r["Cantidad"], axis=1)
                        df_evo["Stock Acumulado"] = df_evo["Delta"].cumsum()
                        df_evo["Fecha Mov"] = df_evo["_dt"].dt.strftime("%d/%m/%Y")
                        fig_evo = px.area(df_evo, x="_dt", y="Stock Acumulado",
                                          title=f"Evolución de stock — {prod_evo}",
                                          color_discrete_sequence=["#007bff"],
                                          labels={"_dt":"Fecha","Stock Acumulado":"Unidades"})
                        fig_evo.add_scatter(x=df_evo["_dt"], y=df_evo["Stock Acumulado"],
                                            mode="markers",
                                            marker=dict(color=df_evo["Tipo"].map(
                                                {"Entrada":"#28a745","Salida":"#dc3545"})),
                                            name="Movimientos",
                                            hovertemplate="%{customdata}<br>Stock: %{y:,.1f}<extra></extra>",
                                            customdata=df_evo["Tipo"] + " " + df_evo["Cantidad"].astype(str))
                        fig_evo.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0))
                        st.plotly_chart(fig_evo, use_container_width=True)
                        st.caption(f"Verde = Entrada · Rojo = Salida · {len(df_evo)} movimientos registrados")

            with _gtabs[4]:
                # Clasificación ABC por valor de stock
                st.caption("ABC: A = productos que concentran el 80% del stock (los más críticos), B = 15%, C = el resto.")
                _abc = stock_df.groupby("Producto")["Stock Actual"].sum().reset_index()
                _abc = _abc[_abc["Stock Actual"] > 0].sort_values("Stock Actual", ascending=False)
                if _abc.empty:
                    st.info("Sin stock positivo para clasificar.")
                else:
                    _abc["Acum %"] = _abc["Stock Actual"].cumsum() / _abc["Stock Actual"].sum() * 100
                    _abc["Clase"] = _abc["Acum %"].apply(
                        lambda x: "A — Crítico" if x <= 80 else ("B — Importante" if x <= 95 else "C — Bajo impacto"))
                    _col_abc1, _col_abc2 = st.columns(2)
                    with _col_abc1:
                        abc_res = _abc.groupby("Clase").agg(
                            Productos=("Producto","count"),
                            Stock_Total=("Stock Actual","sum")
                        ).reset_index()
                        fig_abc = px.pie(abc_res, names="Clase", values="Productos",
                                         title="Distribución ABC (por cantidad de productos)",
                                         color="Clase",
                                         color_discrete_map={
                                             "A — Crítico":"#dc3545",
                                             "B — Importante":"#ffc107",
                                             "C — Bajo impacto":"#28a745"})
                        fig_abc.update_layout(height=300, margin=dict(l=0,r=0,t=40,b=0))
                        st.plotly_chart(fig_abc, use_container_width=True)
                    with _col_abc2:
                        st.dataframe(abc_res.rename(columns={"Stock_Total":"Stock Total"}),
                                     use_container_width=True, hide_index=True)
                    st.dataframe(
                        _abc[["Producto","Stock Actual","Acum %","Clase"]].rename(
                            columns={"Stock Actual":"Stock","Acum %":"% Acumulado"}
                        ).round(1),
                        use_container_width=True, hide_index=True
                    )
                    st.download_button("📥 Exportar clasificación ABC",
                                       data=to_excel_bytes(_abc, "ABC"),
                                       file_name=f"abc_{now_ar().strftime('%Y%m%d')}.xlsx")

            with _gtabs[5]:
                # Treemap: producto × depósito, tamaño = stock, color = estado
                st.caption("Cada rectángulo = un producto. Tamaño proporcional al stock. Color por estado.")
                _tm_df = stock_df.copy()
                _tm_df = _tm_df[_tm_df["Stock Actual"] > 0]
                if _tm_df.empty:
                    st.info("Sin stock positivo para mostrar.")
                else:
                    _tm_df["Estado"] = _tm_df.apply(
                        lambda r: "🔴 Negativo" if r["Stock Actual"] < 0
                        else ("🟡 Bajo" if r["Stock Actual"] < U else "🟢 OK"), axis=1
                    )
                    _fig_tm = px.treemap(
                        _tm_df,
                        path=["Deposito", "Producto"],
                        values="Stock Actual",
                        color="Stock Actual",
                        color_continuous_scale=["#e53e3e", _LC_YELLOW, "#38a169"],
                        title="Mapa de calor — Stock por Depósito y Producto",
                        hover_data={"Stock Actual": ":.1f", "Unidad": True}
                    )
                    _fig_tm.update_layout(
                        height=500, margin=dict(l=10,r=10,t=40,b=10),
                        coloraxis_colorbar=dict(title="Stock")
                    )
                    _fig_tm.update_traces(
                        textinfo="label+value",
                        hovertemplate="<b>%{label}</b><br>Stock: %{value:,.1f}<extra></extra>"
                    )
                    st.plotly_chart(_fig_tm, use_container_width=True)

        st.markdown("---")

        # ── Novedades del día ─────────────────────────────────────────────────
        with st.expander("📅 Novedades del día", expanded=False):
            _hoy_str = now_ar().strftime("%d/%m/%Y")
            _hist_hoy = obtener_historial_movimientos()
            if not _hist_hoy.empty:
                _hoy_df = _hist_hoy[
                    _hist_hoy["Fecha"].astype(str).str.startswith(_hoy_str) &
                    (_hist_hoy["Anulado"] == 0)
                ]
                if _hoy_df.empty:
                    st.info(f"Sin movimientos registrados hoy ({_hoy_str}).")
                else:
                    _nd1, _nd2, _nd3 = st.columns(3)
                    _nd1.metric("Movimientos hoy",  len(_hoy_df))
                    _nd2.metric("Entradas",  int((_hoy_df["Tipo"]=="Entrada").sum()))
                    _nd3.metric("Salidas",   int((_hoy_df["Tipo"]=="Salida").sum()))
                    st.dataframe(
                        _hoy_df[["Fecha","Tipo","Producto","Cantidad","Unidad","Lote","Depósito","Referencia","Usuario"]]
                        .head(50),
                        use_container_width=True, hide_index=True
                    )
            else:
                st.info("Sin historial registrado.")

        # ── Tendencias mes a mes ──────────────────────────────────────────────
        with st.expander("📈 Tendencias Mensuales", expanded=False):
            st.caption("Compara el volumen de movimientos mes a mes para detectar tendencias de consumo.")
            _hist_tend = obtener_historial_movimientos()
            if _hist_tend.empty:
                st.info("Sin historial para mostrar tendencias.")
            else:
                def _mes_tend(s):
                    try: return datetime.strptime(str(s)[:10], "%d/%m/%Y").strftime("%Y-%m")
                    except: return None
                _hist_tend["Mes"] = _hist_tend["Fecha"].apply(_mes_tend)
                _tend_df = (
                    _hist_tend[_hist_tend["Anulado"] == 0]
                    .dropna(subset=["Mes"])
                    .groupby(["Mes","Tipo"])["Cantidad"].sum()
                    .reset_index()
                    .sort_values("Mes")
                )
                if not _tend_df.empty:
                    fig_tend = px.bar(
                        _tend_df, x="Mes", y="Cantidad", color="Tipo",
                        barmode="group",
                        color_discrete_map={"Entrada":"#3D4E6B","Salida":"#F5A800"},
                        title="Volumen de Entradas y Salidas por Mes",
                        labels={"Cantidad":"Unidades","Mes":"Mes"}
                    )
                    fig_tend.update_layout(height=320, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig_tend, use_container_width=True)

                    # Estacionalidad: top productos por mes
                    st.markdown("**Estacionalidad por Producto**")
                    _prod_tend = st.selectbox("Producto", ["Todos"] + sorted(stock_df["Producto"].unique().tolist()),
                                              key="tend_prod")
                    _hist_t2 = _hist_tend[_hist_tend["Anulado"] == 0].copy()
                    if _prod_tend != "Todos":
                        _hist_t2 = _hist_t2[_hist_t2["Producto"] == _prod_tend]
                    _sal_mes = (
                        _hist_t2[_hist_t2["Tipo"]=="Salida"]
                        .dropna(subset=["Mes"])
                        .groupby("Mes")["Cantidad"].sum()
                        .reset_index().sort_values("Mes")
                    )
                    if not _sal_mes.empty:
                        fig_est = px.area(
                            _sal_mes, x="Mes", y="Cantidad",
                            title=f"Salidas mensuales — {'Todos los productos' if _prod_tend=='Todos' else _prod_tend}",
                            color_discrete_sequence=["#F5A800"]
                        )
                        fig_est.update_layout(height=260, margin=dict(l=0,r=0,t=40,b=0))
                        st.plotly_chart(fig_est, use_container_width=True)

        # ── Buscador Global mejorado ──────────────────────────────────────────
        with st.expander("🔎 Buscador Global", expanded=False):
            st.caption("Busca simultáneamente en stock, entregas (todas las hojas) y pedidos MacroGest.")
            _bg_c1, _bg_c2 = st.columns([4, 1])
            with _bg_c1:
                q_glob = st.text_input("Buscar producto o cliente...", key="busq_global",
                                       placeholder="ej: Round Up, BELTRAMO, glifosato...")
            with _bg_c2:
                _bg_solo_pend = st.checkbox("Solo pendientes", value=True, key="bg_solo_pend")

            if q_glob and len(q_glob) >= 2:
                _bg_total = 0

                # Stock
                st.markdown("##### 📦 Stock")
                _bg_stk = stock_df[
                    stock_df["Producto"].str.contains(q_glob, case=False, na=False) |
                    stock_df["Código"].astype(str).str.contains(q_glob, case=False, na=False)
                ][["Producto","Deposito","Stock Actual","Comprometido","Disponible Neto"]]
                if _bg_stk.empty:
                    st.caption("Sin resultados en stock.")
                else:
                    st.dataframe(_bg_stk, use_container_width=True, hide_index=True)
                    _bg_total += len(_bg_stk)

                # Entregas todas las hojas
                st.markdown("##### 📋 Entregas (LC/LCAGRO · Bayer DEP55 · Bayer Directa)")
                _bg_ent_all = []
                for _hk_bg in ["LA CLEMENTINA S.A", "BAYER DEP55", "BAYER DIRECTA"]:
                    _ck_bg = f"df_ent_cache_{_hk_bg}"
                    _dh_bg_cached = st.session_state.get(_ck_bg)
                    _dh_bg = _dh_bg_cached if _dh_bg_cached is not None else obtener_entregas(_hk_bg)
                    if _dh_bg is not None and not _dh_bg.empty:
                        _msk_bg = (
                            _dh_bg["producto"].str.contains(q_glob, case=False, na=False) |
                            _dh_bg["cliente"].str.contains(q_glob, case=False, na=False)
                        )
                        _hit_bg = _dh_bg[_msk_bg].copy()
                        if _bg_solo_pend:
                            _hit_bg = _hit_bg[_hit_bg["pendiente"] > 0]
                        if not _hit_bg.empty:
                            _hit_bg["Hoja"] = _hk_bg
                            _bg_ent_all.append(_hit_bg)
                if _bg_ent_all:
                    _bg_ent_df = pd.concat(_bg_ent_all, ignore_index=True)
                    _cols_bg = [c for c in ["Hoja","cliente","producto","deposito","pendiente","estado"] if c in _bg_ent_df.columns]
                    st.dataframe(_bg_ent_df[_cols_bg].head(30), use_container_width=True, hide_index=True)
                    _bg_total += len(_bg_ent_df)
                else:
                    st.caption("Sin resultados en entregas.")

                # MacroGest
                st.markdown("##### 🔄 MacroGest — Sin Entregar")
                _bg_mg_cached = st.session_state.get("df_mg_cache")
                _bg_mg = _bg_mg_cached if (_bg_mg_cached is not None) else obtener_entregas("MACROGEST")
                if not _bg_mg.empty:
                    _bg_mg_f = _bg_mg[
                        _bg_mg["producto"].str.contains(q_glob, case=False, na=False) |
                        _bg_mg["cliente"].str.contains(q_glob, case=False, na=False)
                    ].copy()
                    if _bg_solo_pend:
                        _bg_mg_f = _bg_mg_f[_bg_mg_f["pendiente"] > 0]
                    if _bg_mg_f.empty:
                        st.caption("Sin resultados en MacroGest.")
                    else:
                        st.dataframe(_bg_mg_f[["cliente","producto","pendiente","deposito","dia_recibido"]].head(30),
                                     use_container_width=True, hide_index=True)
                        _bg_total += len(_bg_mg_f)
                else:
                    st.caption("Sin datos MacroGest.")

                st.success(f"Total de coincidencias: **{_bg_total}** registros")

        # ── Comparativo entre Campañas ────────────────────────────────────────
        with st.expander("📊 Comparativo entre Campañas", expanded=False):
            st.caption("Compara volumen de ventas y pendiente entre campañas registradas en MacroGest.")
            _df_vd_comp = obtener_ventas_detalle()
            if _df_vd_comp.empty:
                st.info("Sin datos de ventas. Importá desde Plan Comercial → Cartera de Clientes.")
            else:
                _campanas_disp = sorted(_df_vd_comp["campana"].dropna().unique().tolist(), reverse=True)
                if len(_campanas_disp) < 2:
                    st.info("Se necesitan al menos 2 campañas importadas para comparar.")
                else:
                    _cc1, _cc2 = st.columns(2)
                    with _cc1:
                        _camp_a = st.selectbox("Campaña A", _campanas_disp, index=0, key="comp_camp_a")
                    with _cc2:
                        _camp_b = st.selectbox("Campaña B", _campanas_disp, index=min(1, len(_campanas_disp)-1), key="comp_camp_b")

                    _df_a = _df_vd_comp[_df_vd_comp["campana"] == _camp_a]
                    _df_b = _df_vd_comp[_df_vd_comp["campana"] == _camp_b]

                    _ka1, _ka2, _ka3, _kb1, _kb2, _kb3 = st.columns(6)
                    _ka1.metric(f"Clientes {_camp_a}", _df_a["cliente"].nunique())
                    _ka2.metric(f"Productos {_camp_a}", _df_a["descripcion"].nunique())
                    _ka3.metric(f"Importe {_camp_a}", f"USD {_df_a['importe_total'].sum():,.0f}")
                    _kb1.metric(f"Clientes {_camp_b}", _df_b["cliente"].nunique())
                    _kb2.metric(f"Productos {_camp_b}", _df_b["descripcion"].nunique())
                    _kb3.metric(f"Importe {_camp_b}", f"USD {_df_b['importe_total'].sum():,.0f}")

                    # Comparativo por producto
                    _comp_a_prod = _df_a.groupby("descripcion")["cantidad"].sum().reset_index()
                    _comp_a_prod.columns = ["Producto", _camp_a]
                    _comp_b_prod = _df_b.groupby("descripcion")["cantidad"].sum().reset_index()
                    _comp_b_prod.columns = ["Producto", _camp_b]
                    _comp_merge = _comp_a_prod.merge(_comp_b_prod, on="Producto", how="outer").fillna(0)
                    _comp_merge["Variación"] = _comp_merge[_camp_a] - _comp_merge[_camp_b]
                    _comp_merge["Var %"] = (
                        (_comp_merge[_camp_a] / _comp_merge[_camp_b].replace(0, 1) - 1) * 100
                    ).round(1)
                    _comp_merge = _comp_merge.sort_values("Variación", ascending=False)

                    _top10_comp = _comp_merge.head(10)
                    _fig_comp = px.bar(_top10_comp, x="Variación", y="Producto", orientation="h",
                                       color="Variación",
                                       color_continuous_scale=["#dc3545", "#ffffff", "#28a745"],
                                       color_continuous_midpoint=0,
                                       title=f"Top 10 variaciones: {_camp_a} vs {_camp_b}")
                    _fig_comp.update_layout(height=350, margin=dict(l=10,r=10,t=40,b=10),
                                            coloraxis_showscale=False)
                    st.plotly_chart(_fig_comp, use_container_width=True)
                    st.dataframe(_comp_merge.round(1), use_container_width=True, hide_index=True)

        st.subheader("🔍 Filtros")

        search_q = st.text_input("⌨️ Buscar por nombre o código", placeholder="Escribí aquí...", key="search_p1")

        with st.expander("📷 Escanear QR"):
            c_cam, c_fil = st.columns(2)
            with c_cam:
                foto_cam = st.camera_input("Cámara", key="qr_cam")
            with c_fil:
                foto_fil = st.file_uploader("O subí imagen", type=["png","jpg","jpeg"], key="qr_fil")
            foto_qr = foto_cam or foto_fil
            if foto_qr:
                res_qr = decodificar_qr_reforzado(foto_qr)
                if res_qr:
                    qr_clean = res_qr.strip().replace("\n","").replace("\r","")
                    st.success(f"✅ QR: {qr_clean}")
                    if st.session_state.ultimo_qr_procesado != qr_clean:
                        st.session_state.ultimo_qr_procesado = qr_clean
                        m = stock_df[
                            stock_df["Producto"].str.contains(qr_clean, case=False, na=False) |
                            stock_df["Código"].astype(str).str.contains(qr_clean, case=False, na=False)
                        ].copy()
                        if len(m) == 1:
                            st.session_state.qr_detectado = m.iloc[0]["Producto"]
                            st.rerun(scope="app")
                        elif len(m) > 1:
                            opciones_qr = m["Producto"].unique().tolist()
                            st.info(f"Se encontraron {len(opciones_qr)} productos con ese código. Seleccioná uno:")
                            elegido_qr = st.selectbox("Producto del QR", opciones_qr, key="qr_multi_sel")
                            if st.button("✅ Usar este producto", key="qr_multi_btn"):
                                st.session_state.qr_detectado = elegido_qr
                                st.rerun(scope="app")
                        else:
                            st.info("QR leído pero sin coincidencia en el stock actual.")
                else:
                    st.warning("QR no detectado.")

        cf1, cf2, cf3, cf4 = st.columns(4)
        with cf1:
            lista_p = ["Todos"] + sorted(stock_df["Producto"].unique().tolist())
            idx_p   = lista_p.index(st.session_state.qr_detectado) \
                      if st.session_state.qr_detectado in lista_p else 0
            f_prod = st.selectbox("Producto", lista_p, index=idx_p)
            st.session_state.qr_detectado = f_prod
        with cf2:
            lista_d = sorted(d for d in stock_df["Deposito"].dropna().unique() if str(d).strip() not in ("", "nan"))
            f_dep   = st.selectbox("Depósito principal", ["Todos"] + lista_d, key="dep_principal")
        with cf3:
            hide_neg       = st.toggle("Solo stock positivo",       value=True)
            filter_reponer = st.toggle(f"🚨 Reponer (<{U})",        value=False)
            show_neg_f     = st.toggle("⚠️ Mostrar negativos",       value=True)
            show_comp_f    = st.toggle("🔒 Solo comprometidos",      value=False)
        with cf4:
            f_cat = st.selectbox("Categoría", _CATS_ORDEN, key="filtro_categoria")

        # ── Selector múltiple de depósitos ────────────────────────────────────
        with st.expander("🏭 Filtrar por depósitos", expanded=True):
            st.caption("Marcá los depósitos que querés ver. Si no marcás ninguno, se muestran todos.")
            _chk_cols = st.columns(min(len(lista_d), 10)) if lista_d else []
            _deps_extra = []
            for _di, _dn in enumerate(lista_d):
                with _chk_cols[_di % len(_chk_cols)]:
                    if st.checkbox(str(_dn), key=f"dep_chk_{_dn}"):
                        _deps_extra.append(_dn)
            if _deps_extra:
                st.caption(f"✅ Mostrando: {', '.join(str(d) for d in _deps_extra)}")
            else:
                st.caption("Mostrando todos los depósitos")

        df_f = stock_df.copy()
        if f_cat != "Todos":
            df_f["Categoria"] = df_f["Producto"].map(CATEGORIAS_PRODUCTOS).fillna("Otros")
            df_f = df_f[df_f["Categoria"] == f_cat]
        if search_q:
            df_f = df_f[df_f["Producto"].str.contains(search_q, case=False, na=False) |
                        df_f["Código"].astype(str).str.contains(search_q, case=False, na=False)]
        if f_prod != "Todos" and not search_q:
            df_f = df_f[df_f["Producto"] == f_prod]
        agrupar_prod = False
        # Aplicar filtro de depósito: checkboxes tienen prioridad; si ninguno marcado, usar selector principal
        _deps_filtro = set(_deps_extra)
        if not _deps_filtro and f_dep != "Todos":
            _deps_filtro.add(f_dep)
        if _deps_filtro:
            df_f = df_f[df_f["Deposito"].isin(_deps_filtro)]
        if hide_neg:
            mask = df_f["Stock Actual"] > 0
            if show_neg_f: mask = mask | (df_f["Stock Actual"] < 0)
            df_f = df_f[mask]
        if filter_reponer:
            df_f = df_f[df_f["Stock Actual"] < U]
        if show_comp_f:
            df_f = df_f[df_f["Disponible Neto"] < 0]

        if agrupar_prod and not df_f.empty:
            df_f = (df_f.groupby("Producto", as_index=False)
                    .agg({
                        "Código":          "first",
                        "Unidad":          "first",
                        "Stock Actual":    "sum",
                        "Comprometido":    "sum",
                        "Disponible Neto": "sum",
                        "Deposito":        lambda x: ", ".join(sorted(x.dropna().astype(str).unique())),
                    }))

        if not df_f.empty:
            excel_b = descargar_excel_agrupado(df_f)
            if excel_b:
                st.download_button("📥 Descargar Comparativa", data=excel_b,
                                   file_name="stock_agrupado.xlsx")

            prod_df_venc = obtener_productos_completo()

            items = df_f.to_dict("records")
            # st.html() en lugar de st.markdown(unsafe_allow_html=True)
            # st.html no usa el reconciliador de React → elimina el error removeChild
            # CSS inline dentro del HTML porque st.html tiene scope propio
            _card_css = """<style>
*{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}
body{background:transparent}
.grid{columns:4;column-gap:12px}
.card{padding:16px;border-radius:12px;border:1px solid #2D3748;box-shadow:0 4px 12px rgba(0,0,0,.4);break-inside:avoid;margin-bottom:12px}
.card-normal{background:linear-gradient(145deg,#1a2a1a,#1C2333);border-left:5px solid #38a169}
.card-low   {background:linear-gradient(145deg,#2a2010,#1C2333);border-left:5px solid #F5A800}
.card-warning{background:linear-gradient(145deg,#2a1010,#1C2333);border-left:5px solid #e53e3e}
.title{font-size:.9rem;color:#E2E8F0;font-weight:700;margin-bottom:6px;line-height:1.3}
.val{font-size:1.55rem;color:#fff;font-weight:900;letter-spacing:-.5px}
.unit{font-size:.75rem;color:#A0AEC0;font-weight:400}
.info{margin-top:8px;padding-top:6px;border-top:1px solid #2D3748;font-size:.78rem;color:#A0AEC0}
.pw{background:#2D3748;border-radius:99px;height:6px;margin:6px 0 3px;overflow:hidden}
.pb{height:6px;border-radius:99px}
.pct{font-size:.66rem;color:#A0AEC0;margin-bottom:3px}
.nb{display:inline-block;background:#e53e3e;color:#fff;font-size:.58rem;padding:1px 5px;border-radius:5px;font-weight:bold;margin-left:3px;vertical-align:middle}
.cb{display:inline-block;background:#F5A800;color:#1a2540;font-size:.58rem;padding:1px 5px;border-radius:5px;font-weight:bold;margin-left:3px;vertical-align:middle}
.vb{display:inline-block;background:#6b46c1;color:#fff;font-size:.58rem;padding:1px 5px;border-radius:5px;font-weight:bold;margin-left:3px;vertical-align:middle}
.lb{background:#1a365d;color:#90cdf4;padding:1px 5px;border-radius:3px;font-weight:bold}
table{border-collapse:collapse;width:100%}
b{color:#FAFAFA}
@media(max-width:900px){.grid{columns:2}}
@media(max-width:500px){
  .grid{columns:1}
  .card{padding:12px}
  .title{font-size:.82rem}
  .val{font-size:1.3rem}
}
</style>"""
            _cards_body = '<div class="grid">'
            for item in items:
                stk  = item["Stock Actual"]
                comp = item.get("Comprometido", 0)
                disp = item.get("Disponible Neto", stk)
                cls  = "card-warning" if stk <= 0 else ("card-low" if stk < U else "card-normal")
                b_neg  = '<span class="nb">NEGATIVO</span>'      if stk  < 0 else ""
                b_comp = '<span class="cb">COMPROMETIDO</span>'  if comp > 0 else ""

                venc_info = ""
                if not prod_df_venc.empty:
                    row_v = prod_df_venc[prod_df_venc["nombre"] == item["Producto"]]
                    if not row_v.empty:
                        fv = safe_str(row_v.iloc[0].get("fecha_vencimiento",""))
                        if fv:
                            dias_v = dias_hasta(fv)
                            if dias_v <= 90:
                                color_v = "red" if dias_v <= 30 else "orange"
                                venc_info = f'<br><span style="color:{color_v};font-size:.75rem">⏰ Vence en {dias_v}d ({fv})</span>'
                                b_comp += '<span class="vb">VENCE</span>'

                comp_line = (f"<br><b>🔒 Comprometido:</b> {comp:,.1f} | "
                             f"<b>Disp.Neto:</b> {disp:,.1f}") if comp > 0 else ""

                clientes_pend_line = ""
                if not ent_panel.empty and comp > 0:
                    cli_pend = (ent_panel[
                        (ent_panel["producto"].str.lower() == item["Producto"].lower()) &
                        (ent_panel["pendiente"] > 0)
                    ][["cliente","pendiente","deposito"]]
                    .sort_values("pendiente", ascending=False).head(5))
                    if not cli_pend.empty:
                        filas = "".join(
                            "<tr>"
                            "<td style='padding:1px 6px'>" + str(r["cliente"]) + "</td>"
                            "<td style='padding:1px 6px;text-align:right'><b>" + f"{r['pendiente']:,.0f}" + "</b></td>"
                            "<td style='padding:1px 6px;color:#aaa'>" + str(r["deposito"] or "-") + "</td>"
                            "</tr>"
                            for _, r in cli_pend.iterrows()
                        )
                        clientes_pend_line = (
                            "<br><b>Clientes pendiente:</b>"
                            "<table style='margin-top:4px;font-size:.73rem'>"
                            "<tr style='color:#aaa'><td>Cliente</td><td>Pend.</td><td>Dep.</td></tr>"
                            + filas + "</table>"
                        )

                if stk > 0 and comp > 0:
                    _pct = min(100, round(comp / stk * 100))
                    _bc  = "#e53e3e" if _pct >= 100 else ("#F5A800" if _pct >= 60 else "#38a169")
                    _prog = (f'<div class="pw"><div class="pb" style="width:{_pct}%;background:{_bc}"></div></div>'
                             f'<div class="pct">Comprometido {_pct}% del stock</div>')
                else:
                    _prog = ""

                _cards_body += (
                    f'<div class="card {cls}">'
                    f'<div class="title">{item["Producto"]}{b_neg}{b_comp}</div>'
                    f'<span class="val">{stk:,.1f} <small class="unit">{item["Unidad"]}</small></span>'
                    + _prog
                    + f'<div class="info"><b>ID</b> {item["Código"]}<br>'
                    f'<b>Dep.</b> <span class="lb">{item["Deposito"]}</span>'
                    + comp_line + venc_info + clientes_pend_line
                    + '</div></div>'
                )
            _cards_body += '</div>'
            st.html(_card_css + _cards_body)

        st.markdown("---")

        # Movimiento manual
        with st.expander("➕ Registrar movimiento manual"):
            st.markdown('<p class="seccion-titulo">Movimiento Manual de Stock</p>', unsafe_allow_html=True)
            cm1, cm2 = st.columns(2)
            with cm1:
                prod_m  = st.selectbox("Producto", sorted(stock_df["Producto"].unique()), key="mov_prod")
                tipo_m  = st.radio("Tipo", ["Entrada","Salida"], horizontal=True, key="mov_tipo")
            with cm2:
                cant_m  = st.number_input("Cantidad", min_value=0.01, step=0.5, key="mov_cant")
                dep_m   = st.selectbox("Depósito", sorted(stock_df["Deposito"].unique()), key="mov_dep")
            cm3, cm4 = st.columns(2)
            with cm3:
                lote_m = st.text_input("Lote", value="S/L", key="mov_lote")
                ref_m  = st.text_input("Referencia / Remito", value="", key="mov_ref")
            with cm4:
                obs_m  = st.text_area("Observaciones", value="", key="mov_obs", height=90,
                                      placeholder="Motivo, cliente destino, etc.")
                if tipo_m == "Salida":
                    cliente_remito = st.text_input("Cliente (para remito)", value="", key="mov_cliente")
            # Advertencia de stock disponible en tiempo real
            if tipo_m == "Salida":
                stk_disp = float(stock_df[
                    (stock_df["Producto"] == prod_m) & (stock_df["Deposito"] == dep_m)
                ]["Stock Actual"].sum()) if not stock_df.empty else 0.0
                st.metric("Stock disponible en depósito seleccionado", f"{stk_disp:,.1f}",
                          help="Cantidad actual en el depósito antes de esta salida")
                if cant_m > stk_disp:
                    st.warning(f"⚠️ La cantidad ingresada ({cant_m:,.1f}) supera el stock disponible ({stk_disp:,.1f}). El stock quedará negativo.")
                if stk_disp <= 0:
                    st.error("🚫 El stock en este depósito ya es cero o negativo.")
            if st.session_state.mov_pendiente is None:
                if st.button("📋 Preparar movimiento"):
                    st.session_state.mov_pendiente = dict(
                        producto=prod_m, tipo=tipo_m, cantidad=cant_m,
                        deposito=dep_m, lote=lote_m, referencia=ref_m,
                        observaciones=obs_m,
                        cliente=st.session_state.get("mov_cliente","") if tipo_m=="Salida" else ""
                    )
                    st.rerun(scope="app")
            else:
                p = st.session_state.mov_pendiente
                st.warning(f"**¿Confirmar?** {p['tipo']} | {p['producto']} | "
                           f"{p['cantidad']:,.2f} | {p['deposito']}")
                cc1, cc2 = st.columns(2)
                with cc1:
                    if st.button("✅ Confirmar", type="primary"):
                        conn = conectar_db()
                        id_p = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",
                                            (p["producto"],)).fetchone()
                        _remito_bytes = b""
                        if id_p:
                            conn.execute("""INSERT INTO movimientos
                                (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,
                                 deposito,origen,usuario,observaciones)
                                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                (now_ar().strftime("%d/%m/%Y %H:%M"), p["tipo"],
                                 id_p[0], p["cantidad"], p["lote"], p["referencia"],
                                 p["deposito"], "manual", usuario_actual(), p.get("observaciones","")))
                            conn.commit()
                            # Generar remito PDF si es salida
                            if p["tipo"] == "Salida":
                                _nro_remito = siguiente_numero_remito()
                                _prod_rem   = obtener_productos_completo()
                                _uni_rem    = ""
                                if not _prod_rem.empty:
                                    _row_uni = _prod_rem[_prod_rem["nombre"]==p["producto"]]
                                    _uni_rem = _row_uni.iloc[0]["unidad"] if not _row_uni.empty else ""
                                _items_rem = [{"producto":p["producto"],"lote":p["lote"],
                                               "cantidad":p["cantidad"],"unidad":_uni_rem}]
                                registrar_remito(_nro_remito, p.get("cliente","---"),
                                                 p["deposito"], _items_rem,
                                                 usuario_actual(), p.get("observaciones",""))
                                if PDF_AVAILABLE:
                                    _remito_bytes = generar_remito_pdf(
                                        numero=_nro_remito,
                                        cliente=p.get("cliente","---"),
                                        deposito=p["deposito"],
                                        items=_items_rem,
                                        usuario=usuario_actual(),
                                        observaciones=p.get("observaciones","")
                                    )
                        conn.close()
                        limpiar_cache()
                        st.session_state.mov_pendiente = None
                        st.success("✅ Registrado.")
                        if _remito_bytes:
                            st.download_button("🖨️ Descargar Remito PDF",
                                               data=_remito_bytes,
                                               file_name=f"remito_{now_ar().strftime('%Y%m%d_%H%M')}.pdf",
                                               mime="application/pdf")
                        st.rerun(scope="app")
                with cc2:
                    if st.button("❌ Cancelar"):
                        st.session_state.mov_pendiente = None
                        st.rerun(scope="app")

        # Transferencias entre depósitos
        st.markdown("---")
        with st.expander("↔️ Transferencia entre Depósitos"):
            ct1, ct2 = st.columns(2)
            with ct1:
                prod_t = st.selectbox("Producto", sorted(stock_df["Producto"].unique()), key="trans_prod")
                dep_t_options = sorted(stock_df[stock_df["Producto"]==prod_t]["Deposito"].unique().tolist())
                dep_origen = st.selectbox("Depósito Origen", dep_t_options, key="trans_origen")
                stk_orig = float(stock_df[
                    (stock_df["Producto"]==prod_t) & (stock_df["Deposito"]==dep_origen)
                ]["Stock Actual"].sum())
                st.info(f"Stock disponible en origen: **{stk_orig:,.1f}**")
            with ct2:
                todos_deps = sorted(stock_df["Deposito"].unique().tolist())
                dep_destino = st.selectbox("Depósito Destino", todos_deps, key="trans_destino")
                cant_t  = st.number_input("Cantidad", min_value=0.01,
                                          max_value=max(stk_orig, 0.01), step=0.5, key="trans_cant")
                lote_t  = st.text_input("Lote", value="S/L", key="trans_lote")
            ref_t = st.text_input("Referencia transferencia", key="trans_ref")

            if dep_origen == dep_destino:
                st.warning("Origen y destino deben ser distintos.")
            else:
                if st.session_state.trans_pendiente is None:
                    if not es_admin():
                        cod_sup_t = st.text_input("Código de supervisor", type="password",
                                                   key="cod_sup_trans",
                                                   help="Requerido para operadores. Los admins no necesitan código.")
                        puede_transferir = cod_sup_t == (obtener_metadata("codigo_supervisor") or "1234")
                        if cod_sup_t and not puede_transferir:
                            st.error("❌ Código de supervisor incorrecto.")
                    else:
                        puede_transferir = True
                    if st.button("↔️ Preparar transferencia", disabled=not puede_transferir):
                        st.session_state.trans_pendiente = dict(
                            producto=prod_t, dep_origen=dep_origen, dep_destino=dep_destino,
                            cantidad=cant_t, lote=lote_t, referencia=ref_t
                        )
                        st.rerun(scope="app")
                else:
                    tp = st.session_state.trans_pendiente
                    st.warning(
                        f"**¿Confirmar?** {tp['cantidad']:,.1f} × {tp['producto']} | "
                        f"{tp['dep_origen']} → {tp['dep_destino']}"
                    )
                    tc1, tc2 = st.columns(2)
                    with tc1:
                        if st.button("✅ Confirmar transferencia", type="primary"):
                            conn = conectar_db()
                            id_p = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",
                                                (tp["producto"],)).fetchone()
                            if id_p:
                                ts  = now_ar().strftime("%d/%m/%Y %H:%M")
                                ref = tp["referencia"] or f"Transferencia {tp['dep_origen']} → {tp['dep_destino']}"
                                usu = usuario_actual()
                                for tipo, dep in [("Salida", tp["dep_origen"]), ("Entrada", tp["dep_destino"])]:
                                    conn.execute("""INSERT INTO movimientos
                                        (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,deposito,origen,usuario)
                                        VALUES (?,?,?,?,?,?,?,?,?)""",
                                        (ts, tipo, id_p[0], tp["cantidad"], tp["lote"], ref, dep, "manual", usu))
                                conn.execute("""INSERT INTO transferencias
                                    (fecha_hora,id_producto,cantidad,lote,deposito_origen,deposito_destino,referencia,usuario)
                                    VALUES (?,?,?,?,?,?,?,?)""",
                                    (ts, id_p[0], tp["cantidad"], tp["lote"],
                                     tp["dep_origen"], tp["dep_destino"], ref, usu))
                                conn.commit()
                            conn.close()
                            limpiar_cache()
                            st.success(f"✅ Transferencia ejecutada.")
                            st.session_state.trans_pendiente = None
                            st.rerun(scope="app")
                    with tc2:
                        if st.button("❌ Cancelar transferencia"):
                            st.session_state.trans_pendiente = None
                            st.rerun(scope="app")


# ═══════════════════════════════════════════════════════════════════════════════
# FUNCIÓN REUTILIZABLE: ENTREGAS
# ═══════════════════════════════════════════════════════════════════════════════
@st.fragment
def mostrar_tab_entregas(hoja_nombre, titulo):
    st.subheader(titulo)
    if hoja_nombre == "LA CLEMENTINA S.A":
        with st.expander("📂 Importar TODAS las hojas", expanded=False):
            st.info("Subí el archivo completo de entregas Monsanto/Bayer (4 hojas).")
            arch = st.file_uploader("Archivo entregas (.xlsx)", type=["xlsx","xls"],
                                    key="uploader_entregas_global")
            co1, co2 = st.columns(2)
            with co1:
                descontar = st.toggle("🔄 Registrar como Salidas", value=False, key="tog_descontar")
            with co2:
                sf       = obtener_stock_full()
                dep_opts = sf["Deposito"].unique().tolist() if not sf.empty else ["0"]
                dep_sal  = st.selectbox("Depósito origen", dep_opts, key="dep_sal_g") if descontar else None

            if arch and st.button("🚀 IMPORTAR", type="primary"):
                try:
                    df_u = parsear_entregas_excel(arch)
                    if df_u.empty:
                        st.error("No se pudieron leer las hojas.")
                    else:
                        conn = conectar_db()
                        conn.execute("DELETE FROM entregas")
                        # Batch insert entregas
                        ent_batch = [
                            (r["hoja"], r["rto"], r["dia_recibido"], r["cliente"],
                             r["deposito"], r["cantidad_comprada"], r["producto"], r["lote"],
                             r["cant_entregada"], r["pendiente"], r["estado"], r["vendedor"])
                            for _, r in df_u.iterrows()
                        ]
                        conn.cursor().executemany("""INSERT INTO entregas
                            (hoja,rto,dia_recibido,cliente,deposito,cantidad_comprada,
                            producto,lote,cant_entregada,pendiente,estado,vendedor)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", ent_batch)
                        ok = len(ent_batch)
                        sal = 0; no_match = []
                        if descontar:
                            # Obtener IDs de productos de una sola vez
                            prod_names = df_u[df_u["cant_entregada"] > 0]["producto"].unique().tolist()
                            if prod_names:
                                ph = ",".join(["?"] * len(prod_names))
                                id_rows = conn.execute(
                                    f"SELECT id_producto, nombre FROM productos WHERE nombre IN ({ph})",
                                    prod_names).fetchall()
                                id_map_e = {row[1]: row[0] for row in id_rows}
                                _ts_e = now_ar().strftime("%d/%m/%Y %H:%M")
                                _usu_e = usuario_actual()
                                sal_batch = []
                                for _, r in df_u[df_u["cant_entregada"] > 0].iterrows():
                                    pid = id_map_e.get(r["producto"])
                                    if pid:
                                        sal_batch.append((
                                            r["dia_recibido"] or _ts_e, "Salida", pid,
                                            r["cant_entregada"], r["lote"] or "S/L",
                                            f"Entrega {r['cliente']}", dep_sal, "entrega", _usu_e))
                                        sal += 1
                                    elif r["producto"] not in no_match:
                                        no_match.append(r["producto"])
                                if sal_batch:
                                    conn.cursor().executemany("""INSERT INTO movimientos
                                        (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                         referencia,deposito,origen,usuario)
                                        VALUES (?,?,?,?,?,?,?,?,?)""", sal_batch)
                        conn.commit(); conn.close()
                        guardar_metadata("ultima_importacion_entregas",
                                         now_ar().strftime("%d/%m/%Y %H:%M"))
                        limpiar_cache()
                        msg = f"✅ {ok} registros. {sal} salidas." if descontar else f"✅ {ok} registros."
                        st.success(msg)
                        if no_match: st.warning(f"Sin coincidencia: {', '.join(no_match)}")
                        st.rerun(scope="app")
                except Exception as ex:
                    st.error(f"Error: {ex}")

    _ent_cache_key = f"df_ent_cache_{hoja_nombre}"
    if _ent_cache_key not in st.session_state or st.session_state[_ent_cache_key] is None:
        st.session_state[_ent_cache_key] = obtener_entregas(hoja_nombre)
    df_h = st.session_state[_ent_cache_key]

    _ult_ent = obtener_metadata("ultima_importacion_entregas")
    _hdr1, _hdr2 = st.columns([9, 1])
    with _hdr1:
        if _ult_ent: st.caption(f"🕐 Última importación: **{_ult_ent}**")
    with _hdr2:
        if st.button("🔄", key=f"ent_refresh_{hoja_nombre}", help="Actualizar datos"):
            st.session_state[_ent_cache_key] = obtener_entregas(hoja_nombre)
            df_h = st.session_state[_ent_cache_key]
            st.rerun(scope="app")

    if df_h is None or df_h.empty:
        st.info("Sin datos. Importá en 'LC / LCAGRO'.")
        return

    df_h["dias_pend"] = df_h["dia_recibido"].apply(dias_desde)
    tc = df_h["cantidad_comprada"].sum()
    te = df_h["cant_entregada"].sum()
    tp = df_h["pendiente"].sum()
    pct = (te/tc*100) if tc > 0 else 0
    v30 = len(df_h[(df_h["pendiente"] > 0) & (df_h["dias_pend"] > 30)])
    v60 = len(df_h[(df_h["pendiente"] > 0) & (df_h["dias_pend"] > 60)])

    k1,k2,k3,k4,k5,k6,k7 = st.columns(7)
    with k1: st.metric("Registros",     len(df_h))
    with k2: st.metric("Clientes",      df_h["cliente"].nunique())
    with k3: st.metric("Comprado",      f"{tc:,.0f}")
    with k4: st.metric("Entregado",     f"{te:,.0f}", delta=f"{pct:.1f}%")
    with k5: st.metric("Pendiente",     f"{tp:,.0f}", delta=f"-{tp:,.0f}" if tp>0 else "0", delta_color="inverse")
    with k6: st.metric("⏳ +30d",       v30, delta=-v30, delta_color="inverse")
    with k7: st.metric("🔴 +60d",       v60, delta=-v60, delta_color="inverse")

    if v60 > 0: st.error(f"🔴 {v60} entrega(s) con más de 60 días sin completar.")
    elif v30>0: st.warning(f"⚠️ {v30} entrega(s) con más de 30 días pendiente.")

    st.markdown("---")
    cf1,cf2,cf3,cf4,cf5 = st.columns(5)
    with cf1:
        f_est = st.selectbox("Estado", ["Todos"]+sorted(df_h["estado"].dropna().unique().tolist()),
                             key=f"fest_{hoja_nombre}")
    with cf2:
        f_pr = st.selectbox("Producto", ["Todos"]+sorted(df_h["producto"].dropna().unique().tolist()),
                            key=f"fprod_{hoja_nombre}")
    with cf3:
        f_vd = st.selectbox("Vendedor",
                            ["Todos"]+sorted(df_h["vendedor"].dropna().replace("","S/V").unique().tolist()),
                            key=f"fvend_{hoja_nombre}")
    with cf4:
        f_cli = st.text_input("🔍 Cliente", placeholder="Buscar...", key=f"fcli_{hoja_nombre}")
    with cf5:
        f_edad = st.selectbox("Antigüedad",
                              ["Todos","Normal (≤30d)","Demorado (30-60d)","Crítico (>60d)"],
                              key=f"fedad_{hoja_nombre}")

    # Pre-calcular columna lowercase para búsqueda instantánea por cliente
    _ent_cli_key = f"ent_cli_lower_{hoja_nombre}"
    _ent_id_key  = f"ent_cache_id_{hoja_nombre}"
    if _ent_cli_key not in st.session_state or st.session_state.get(_ent_id_key) != id(df_h):
        st.session_state[_ent_cli_key] = df_h["cliente"].fillna("").str.lower()
        st.session_state[_ent_id_key]  = id(df_h)

    _mask2 = pd.Series([True] * len(df_h), index=df_h.index)
    if f_est != "Todos": _mask2 &= df_h["estado"] == f_est
    if f_pr  != "Todos": _mask2 &= df_h["producto"] == f_pr
    if f_vd  != "Todos": _mask2 &= df_h["vendedor"].replace("","S/V") == f_vd
    if f_cli:            _mask2 &= st.session_state[_ent_cli_key].str.contains(f_cli.lower(), na=False)

    df_f2 = df_h[_mask2].copy()
    if   f_edad == "Normal (≤30d)":       df_f2 = df_f2[df_f2["dias_pend"] <= 30]
    elif f_edad == "Demorado (30-60d)":   df_f2 = df_f2[(df_f2["dias_pend"]>30) & (df_f2["dias_pend"]<=60)]
    elif f_edad == "Crítico (>60d)":      df_f2 = df_f2[df_f2["dias_pend"] > 60]

    st.markdown(f"**{len(df_f2)} registros**")
    if not df_f2.empty:
        sub = (df_f2.groupby("producto")
               .agg(Comprado=("cantidad_comprada","sum"), Entregado=("cant_entregada","sum"),
                    Pendiente=("pendiente","sum"), Clientes=("cliente","nunique"))
               .reset_index().rename(columns={"producto":"Producto"}))
        sub["% Entregado"] = (sub["Entregado"]/sub["Comprado"].replace(0,1)*100).round(1).astype(str)+"%"
        st.dataframe(sub, use_container_width=True, hide_index=True)
        st.markdown("---")

        cols_b = ["dia_recibido","cliente","producto","cantidad_comprada",
                  "cant_entregada","pendiente","estado","vendedor","dias_pend"]
        tiene_lote = (df_f2["lote"].replace("","").notna()) & (df_f2["lote"].replace("","") != "")
        if tiene_lote.any(): cols_b.insert(3,"lote")
        if "deposito" in df_f2.columns and df_f2["deposito"].nunique()>1: cols_b.insert(1,"deposito")
        if "rto" in df_f2.columns: cols_b.insert(0,"rto")
        cols_b = [c for c in cols_b if c in df_f2.columns]
        df_t = df_f2[cols_b].rename(columns={
            "dia_recibido":"Fecha","cliente":"Cliente","producto":"Producto",
            "cantidad_comprada":"Comprado","cant_entregada":"Entregado",
            "pendiente":"Pendiente","estado":"Estado","vendedor":"Vendedor",
            "lote":"Lote","deposito":"Depósito","rto":"RTO","dias_pend":"Días"
        })
        st.dataframe(df_t, use_container_width=True, hide_index=True)
        st.download_button("📥 Exportar Excel", data=to_excel_bytes(df_t, "Entregas"),
                           file_name=f"entregas_{hoja_nombre.replace(' ','_')}.xlsx")


with tab1:
    if _tab_abierta(tab1): _render_tab1()

with tab2:
    if _tab_abierta(tab2): mostrar_tab_entregas("LA CLEMENTINA S.A", "📋 Entregas — La Clementina / LCAgro")
with tab3:
    if _tab_abierta(tab3): mostrar_tab_entregas("BAYER DEP55",       "🌿 Consignado Bayer — Depósito 55")
with tab4:
    if _tab_abierta(tab4): mostrar_tab_entregas("BAYER DIRECTA",     "🚚 Facturación Directa Bayer 43-60")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 5 — STOCK FÍSICO
# ═══════════════════════════════════════════════════════════════════════════════
@st.fragment
def _render_tab5():
    st.subheader("📋 Toma de Stock Físico")
    st_df = obtener_stock_full()

    _inv_tabs = st.tabs(["📝 Conteo Individual", "📋 Conteo Masivo", "↩️ Devoluciones", "📊 Historial Auditorías", "🔀 Transferencia"])

    with _inv_tabs[0]:
        if not st_df.empty:
            st.download_button("📥 Descargar Planilla de Conteo (.xlsx)",
                               data=descargar_planilla_inventario(st_df),
                               file_name="Planilla_Toma_Stock.xlsx")
            st.markdown("---")
            st.write("### 📝 Registrar Ajuste Auditado")
            ci1, ci2, ci3 = st.columns(3)
            with ci1:
                p_inv = st.selectbox("Producto", sorted(st_df["Producto"].unique()), key="inv_p")
            with ci2:
                d_inv = st.selectbox("Depósito", sorted(st_df["Deposito"].unique()), key="inv_d")
            with ci3:
                filt_s   = st_df[(st_df["Producto"]==p_inv) & (st_df["Deposito"]==d_inv)]
                val_sis  = filt_s.iloc[0]["Stock Actual"] if not filt_s.empty else 0.0
                st.metric("Stock en Sistema", f"{val_sis:,.1f}")
            ci4, ci5 = st.columns(2)
            with ci4:
                val_fis = st.number_input("Conteo Físico Real", min_value=0.0, step=1.0, value=max(0.0, float(val_sis)))
            with ci5:
                obs_inv = st.text_input("Observaciones / Auditor")
            dif = val_fis - val_sis
            st.metric("Diferencia detectada", f"{dif:,.1f}", delta=dif)
            if dif != 0:
                if dif > 0: st.info(f"📈 Sobrante de {dif:,.1f} — se registrará una Entrada de ajuste.")
                else:       st.warning(f"📉 Faltante de {abs(dif):,.1f} — se registrará una Salida de ajuste.")
            if st.button("💾 Guardar Auditoría", type="primary"):
                conn   = conectar_db()
                cod_p  = safe_str(st_df[st_df["Producto"]==p_inv].iloc[0]["Código"]) if not st_df[st_df["Producto"]==p_inv].empty else "S/C"
                conn.execute("""INSERT INTO inventario_fisico
                    (fecha_conteo,codigo,producto,deposito,stock_sistema,conteo_fisico,diferencia,observaciones)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (now_ar().strftime("%d/%m/%Y %H:%M"), cod_p, p_inv, d_inv, val_sis, val_fis, dif, obs_inv))
                if dif != 0:
                    id_p = conn.execute("SELECT id_producto FROM productos WHERE nombre=?", (p_inv,)).fetchone()
                    if id_p:
                        conn.execute("""INSERT INTO movimientos
                            (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,deposito,origen,usuario,observaciones)
                            VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (now_ar().strftime("%d/%m/%Y %H:%M"),
                             "Entrada" if dif>0 else "Salida", id_p[0], abs(dif),
                             "S/L", f"Ajuste Inventario", d_inv, "manual", usuario_actual(), obs_inv))
                conn.commit(); conn.close()
                registrar_importacion_log("Ajuste Inventario", f"{p_inv}/{d_inv}", 1)
                limpiar_cache()
                st.success("✅ Auditoría guardada.")
                st.rerun(scope="app")
        else:
            st.info("Sin datos de stock.")

    with _inv_tabs[1]:
        st.write("### 📋 Conteo Masivo")
        st.caption("Subí la planilla de conteo completada para registrar todos los ajustes de una vez.")
        if st_df.empty:
            st.info("Sin datos de stock.")
        else:
            arch_conteo = st.file_uploader("Planilla de conteo (.xlsx)",
                                           type=["xlsx","xls","csv"], key="up_conteo_masivo")
            if arch_conteo:
                try:
                    _df_conteo = (pd.read_excel(arch_conteo) if not arch_conteo.name.endswith(".csv")
                                  else pd.read_csv(arch_conteo))
                    _df_conteo.columns = [str(c).strip() for c in _df_conteo.columns]
                    # Buscar columnas de conteo físico
                    _col_conteo = next((c for c in _df_conteo.columns
                                        if "conteo" in c.lower() or "fisico" in c.lower() or "físico" in c.lower()), None)
                    _col_prod   = next((c for c in _df_conteo.columns
                                        if "producto" in c.lower() or "nombre" in c.lower()), None)
                    _col_dep    = next((c for c in _df_conteo.columns
                                        if "deposit" in c.lower() or "dep" in c.lower()), None)
                    if not _col_conteo or not _col_prod:
                        st.error(f"Columnas no detectadas. Disponibles: {list(_df_conteo.columns)}")
                    else:
                        _df_conteo = _df_conteo[_df_conteo[_col_prod].notna()].copy()
                        st.caption(f"{len(_df_conteo)} productos en la planilla")
                        st.dataframe(_df_conteo.head(10), use_container_width=True, hide_index=True)
                        if st.button("✅ Importar conteo masivo", type="primary", key="btn_conteo_masivo"):
                            conn = conectar_db()
                            _ok_c = 0
                            for _, _rc in _df_conteo.iterrows():
                                _pn = safe_str(_rc.get(_col_prod,""))
                                _dp = safe_str(_rc.get(_col_dep,"")) if _col_dep else ""
                                _cf = safe_float(_rc.get(_col_conteo, 0))
                                if not _pn: continue
                                _filt = st_df[st_df["Producto"]==_pn]
                                if _dp: _filt = _filt[_filt["Deposito"]==_dp]
                                _vs = float(_filt["Stock Actual"].sum()) if not _filt.empty else 0.0
                                _dif = _cf - _vs
                                _cod = safe_str(_filt.iloc[0]["Código"]) if not _filt.empty else "S/C"
                                conn.execute("""INSERT INTO inventario_fisico
                                    (fecha_conteo,codigo,producto,deposito,stock_sistema,conteo_fisico,diferencia,observaciones)
                                    VALUES (?,?,?,?,?,?,?,?)""",
                                    (now_ar().strftime("%d/%m/%Y %H:%M"), _cod, _pn,
                                     _dp or "General", _vs, _cf, _dif, "Conteo masivo"))
                                if abs(_dif) > 0.001:
                                    _id_p = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",(_pn,)).fetchone()
                                    if _id_p:
                                        conn.execute("""INSERT INTO movimientos
                                            (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,deposito,origen,usuario)
                                            VALUES (?,?,?,?,?,?,?,?,?)""",
                                            (now_ar().strftime("%d/%m/%Y %H:%M"),
                                             "Entrada" if _dif>0 else "Salida", _id_p[0], abs(_dif),
                                             "S/L", "Ajuste conteo masivo", _dp or "General",
                                             "manual", usuario_actual()))
                                _ok_c += 1
                            conn.commit(); conn.close()
                            registrar_importacion_log("Conteo Masivo", arch_conteo.name, _ok_c)
                            limpiar_cache()
                            st.success(f"✅ {_ok_c} productos procesados.")
                            st.rerun(scope="app")
                except Exception as _ex:
                    st.error(f"Error: {_ex}")

    with _inv_tabs[2]:
        st.write("### ↩️ Registrar Devolución")
        st.caption("Registra la devolución de un producto por parte de un cliente. Incrementa el stock con tipo 'Devolución'.")
        if st_df.empty:
            st.info("Sin datos de stock.")
        else:
            _dv1, _dv2 = st.columns(2)
            with _dv1:
                _prod_dev = st.selectbox("Producto devuelto",
                                         sorted(obtener_productos_completo()["nombre"].tolist()
                                                if not obtener_productos_completo().empty else []),
                                         key="dev_prod")
                _cant_dev = st.number_input("Cantidad devuelta", min_value=0.01, step=1.0, key="dev_cant")
                _dep_dev  = st.selectbox("Depósito destino", sorted(st_df["Deposito"].unique()), key="dev_dep")
            with _dv2:
                _cli_dev  = st.text_input("Cliente que devuelve", key="dev_cli")
                _lote_dev = st.text_input("Lote", value="S/L", key="dev_lote")
                _obs_dev  = st.text_area("Motivo de devolución", key="dev_obs", height=80)
            _rem_dev  = st.text_input("N° Remito original (opcional)", key="dev_rem")
            if st.button("💾 Registrar Devolución", type="primary", key="btn_dev"):
                if _prod_dev and _cant_dev > 0:
                    conn = conectar_db()
                    _id_dev = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",
                                           (_prod_dev,)).fetchone()
                    if _id_dev:
                        conn.execute("""INSERT INTO movimientos
                            (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,
                             deposito,origen,usuario,observaciones)
                            VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (now_ar().strftime("%d/%m/%Y %H:%M"), "Entrada",
                             _id_dev[0], _cant_dev, _lote_dev,
                             f"Devolución — {_cli_dev}" + (f" / Rem: {_rem_dev}" if _rem_dev else ""),
                             _dep_dev, "devolucion", usuario_actual(),
                             _obs_dev))
                        conn.commit()
                        conn.close()
                        limpiar_cache()
                        st.success(f"✅ Devolución de {_cant_dev:,.1f} unidades de {_prod_dev} registrada.")
                        st.rerun(scope="app")
                    else:
                        conn.close()
                        st.error("Producto no encontrado.")
                else:
                    st.warning("Completá el producto y la cantidad.")

    with _inv_tabs[3]:
        st.write("### 📊 Historial de Auditorías de Inventario")
        conn = conectar_db()
        df_inv_h2 = _rsql("SELECT * FROM inventario_fisico ORDER BY id_inventario DESC LIMIT 500", conn)
        conn.close()
        if df_inv_h2.empty:
            st.info("Sin auditorías registradas aún.")
        else:
            _ai1, _ai2, _ai3 = st.columns(3)
            _ai1.metric("Total auditorías", len(df_inv_h2))
            _ai2.metric("Con diferencia", int((df_inv_h2["diferencia"] != 0).sum()))
            _ai3.metric("Diferencia acumulada", f"{df_inv_h2['diferencia'].sum():,.1f}")
            st.dataframe(
                df_inv_h2.rename(columns={
                    "fecha_conteo":"Fecha","codigo":"Código","producto":"Producto",
                    "deposito":"Depósito","stock_sistema":"Sistema","conteo_fisico":"Conteo",
                    "diferencia":"Dif","observaciones":"Notas"
                }),
                use_container_width=True, hide_index=True
            )
            st.download_button("📥 Exportar auditorías (.xlsx)",
                               data=to_excel_bytes(df_inv_h2, "Auditorias"),
                               file_name=f"auditorias_{now_ar().strftime('%Y%m%d')}.xlsx")

    with _inv_tabs[4]:
        st.write("### 🔀 Transferencia entre Depósitos")
        st.caption("Mover stock de un depósito a otro. Genera movimiento de Salida en origen y Entrada en destino.")
        if st_df.empty:
            st.info("Sin datos de stock.")
        else:
            _deps_tr = sorted(st_df["Deposito"].unique().tolist())
            _prods_tr = sorted(st_df["Producto"].unique().tolist())
            _tr1, _tr2 = st.columns(2)
            with _tr1:
                _prod_tr = st.selectbox("Producto", _prods_tr, key="tr_prod")
                _dep_orig_tr = st.selectbox("Depósito origen", _deps_tr, key="tr_orig")
                _dep_dest_tr = st.selectbox("Depósito destino", _deps_tr, key="tr_dest")
            with _tr2:
                _filt_tr = st_df[(st_df["Producto"]==_prod_tr) & (st_df["Deposito"]==_dep_orig_tr)]
                _stk_orig_tr = float(_filt_tr["Stock Actual"].sum()) if not _filt_tr.empty else 0.0
                st.metric("Stock disponible en origen", f"{_stk_orig_tr:,.1f}")
                _cant_tr = st.number_input("Cantidad a transferir", min_value=0.01,
                                           max_value=max(_stk_orig_tr, 0.01),
                                           step=1.0, key="tr_cant")
                _motivo_tr = st.text_input("Motivo / Referencia", key="tr_motivo",
                                           placeholder="ej: Reposición sucursal Las Varillas")
            if _dep_orig_tr == _dep_dest_tr:
                st.warning("El depósito de origen y destino deben ser distintos.")
            elif st.button("✅ Confirmar Transferencia", type="primary", key="btn_tr"):
                if _cant_tr > 0:
                    conn = conectar_db()
                    _id_tr = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",
                                         (_prod_tr,)).fetchone()
                    if _id_tr:
                        _ts_tr = now_ar().strftime("%d/%m/%Y %H:%M")
                        _ref_tr = f"TRANSF: {_dep_orig_tr} → {_dep_dest_tr}" + (f" | {_motivo_tr}" if _motivo_tr else "")
                        conn.cursor().executemany(
                            """INSERT INTO movimientos
                               (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                referencia,deposito,origen,usuario)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            [
                                (_ts_tr, "Salida",  _id_tr[0], _cant_tr, "S/L", _ref_tr, _dep_orig_tr, "transferencia", usuario_actual()),
                                (_ts_tr, "Entrada", _id_tr[0], _cant_tr, "S/L", _ref_tr, _dep_dest_tr, "transferencia", usuario_actual()),
                            ]
                        )
                        conn.commit(); conn.close()
                        limpiar_cache()
                        st.success(f"✅ Transferidos {_cant_tr:,.1f} de {_prod_tr}: {_dep_orig_tr} → {_dep_dest_tr}")
                        st.rerun(scope="app")
                    else:
                        conn.close()
                        st.error("Producto no encontrado.")
                else:
                    st.warning("Ingresá una cantidad mayor a cero.")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 6 — HISTORIAL
# ═══════════════════════════════════════════════════════════════════════════════

with tab5:
    if _tab_abierta(tab5): _render_tab5()

@st.fragment
def _render_tab6():
    st.subheader("📜 Historial de Movimientos")
    _ult_h = obtener_metadata("ultima_importacion")
    if _ult_h: st.caption(f"🕐 Última importación de stock: **{_ult_h}**")
    hist_df = obtener_historial_movimientos()

    if hist_df.empty:
        st.info("Sin movimientos registrados.")
    else:
        # KPIs rápidos
        _hk1, _hk2, _hk3, _hk4 = st.columns(4)
        with _hk1: st.metric("Total movimientos", len(hist_df))
        with _hk2: st.metric("Entradas", int((hist_df["Tipo"]=="Entrada").sum()))
        with _hk3: st.metric("Salidas",  int((hist_df["Tipo"]=="Salida").sum()))
        with _hk4:
            _usu_list = hist_df["Usuario"].replace("","sistema").unique()
            st.metric("Operadores", len(_usu_list))
        st.markdown("---")

        ch1, ch2, ch3, ch4 = st.columns(4)
        with ch1: f_tipo_h = st.selectbox("Tipo", ["Todos","Entrada","Salida"])
        with ch2: f_orig_h = st.selectbox("Origen", ["Todos","excel","manual","entrega"])
        with ch3: f_bus_h  = st.text_input("🔍 Buscar producto/lote")
        with ch4:
            usu_opts = ["Todos"] + sorted(hist_df["Usuario"].replace("","sistema").unique().tolist())
            f_usu_h  = st.selectbox("Operador", usu_opts)
        cd1, cd2, cd3 = st.columns(3)
        with cd1:
            f_desde = st.date_input("Desde", value=now_ar().date()-timedelta(days=30))
        with cd2:
            f_hasta = st.date_input("Hasta", value=now_ar().date())
        with cd3:
            f_anulados = st.toggle("Mostrar anulados", value=False)

        _hmask = pd.Series([True] * len(hist_df), index=hist_df.index)
        if f_tipo_h != "Todos": _hmask &= hist_df["Tipo"] == f_tipo_h
        if f_orig_h != "Todos": _hmask &= hist_df["Origen"] == f_orig_h
        if f_usu_h  != "Todos": _hmask &= hist_df["Usuario"].replace("","sistema") == f_usu_h
        if f_bus_h:
            _q = f_bus_h.lower()
            _hmask &= (
                hist_df["Producto"].fillna("").str.lower().str.contains(_q, na=False) |
                hist_df["Lote"].astype(str).str.lower().str.contains(_q, na=False) |
                hist_df["Referencia"].astype(str).str.lower().str.contains(_q, na=False)
            )
        if not f_anulados:
            _hmask &= hist_df["Anulado"] == 0

        df_hf = hist_df[_hmask].copy()

        def parse_fh(s):
            try: return datetime.strptime(str(s)[:10], "%d/%m/%Y").date()
            except: return None
        df_hf["_fdt"] = df_hf["Fecha"].apply(parse_fh)
        df_hf = df_hf[(df_hf["_fdt"] >= f_desde) & (df_hf["_fdt"] <= f_hasta)].drop(columns=["_fdt"])

        _PAGE_H = 150
        _total_h = len(df_hf)
        _total_pages_h = max(1, (_total_h + _PAGE_H - 1) // _PAGE_H)
        _ph1, _ph2, _ph3 = st.columns([1, 2, 1])
        with _ph1:
            st.markdown(f"**{_total_h} movimientos** · {_total_pages_h} páginas")
        with _ph2:
            _page_h = st.number_input("Página", min_value=1, max_value=_total_pages_h,
                                      value=1, step=1, key="hist_page", label_visibility="collapsed")
        with _ph3:
            st.caption(f"pág {_page_h}/{_total_pages_h}")
        df_hf_page = df_hf.iloc[(_page_h - 1) * _PAGE_H : _page_h * _PAGE_H]
        st.dataframe(df_hf_page, use_container_width=True, hide_index=True)

        if not df_hf.empty:
            _dh1, _dh2 = st.columns(2)
            with _dh1:
                st.download_button("📥 Exportar historial completo (.xlsx)",
                                   data=to_excel_bytes(df_hf, "Historial"),
                                   file_name=f"historial_{now_ar().strftime('%Y%m%d')}.xlsx",
                                   use_container_width=True)
            with _dh2:
                # Mini gráfico de actividad por día
                if len(df_hf) > 1:
                    df_hf["_fdt2"] = df_hf["Fecha"].apply(parse_fh)
                    act_g = df_hf.groupby(["_fdt2","Tipo"]).size().reset_index(name="N")
                    act_g["_fdt2"] = act_g["_fdt2"].astype(str)
                    fig_act = px.bar(act_g, x="_fdt2", y="N", color="Tipo",
                                     color_discrete_map={"Entrada":"#28a745","Salida":"#dc3545"},
                                     title="Actividad diaria", barmode="group")
                    fig_act.update_layout(height=220, margin=dict(l=0,r=0,t=30,b=0),
                                          xaxis_title="", yaxis_title="Movimientos")
                    st.plotly_chart(fig_act, use_container_width=True)

        # Anular movimiento
        if es_admin():
            st.markdown("---")
            with st.expander("🔄 Anular Movimiento"):
                id_an = st.number_input("ID del movimiento a anular", min_value=1, step=1, key="id_anular")
                if st.button("🔄 Anular", key="btn_anular"):
                    conn = conectar_db()
                    row_an = conn.execute(
                        "SELECT tipo_movimiento,id_producto,cantidad,lote,deposito,referencia,anulado "
                        "FROM movimientos WHERE id_movimiento=?", (int(id_an),)
                    ).fetchone()
                    if row_an:
                        if row_an[6]:
                            st.error("Este movimiento ya fue anulado.")
                        else:
                            tipo_rev = "Salida" if row_an[0]=="Entrada" else "Entrada"
                            conn.execute("""INSERT INTO movimientos
                                (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,referencia,deposito,origen,usuario)
                                VALUES (?,?,?,?,?,?,?,?,?)""",
                                (now_ar().strftime("%d/%m/%Y %H:%M"), tipo_rev,
                                 row_an[1], row_an[2], row_an[3],
                                 f"ANULACIÓN de ID {id_an}: {row_an[5]}", row_an[4], "manual",
                                 usuario_actual()))
                            conn.execute("UPDATE movimientos SET anulado=1 WHERE id_movimiento=?", (int(id_an),))
                            conn.commit()
                            limpiar_cache()
                            st.success(f"✅ Movimiento {id_an} anulado.")
                    else:
                        st.error(f"ID {id_an} no encontrado.")
                    conn.close()
                    st.rerun(scope="app")

        # Trazabilidad por lote
        st.markdown("---")
        with st.expander("🔍 Trazabilidad por Lote"):
            st.caption("Buscá un número de lote y ves todos sus movimientos: de dónde vino y a dónde fue.")
            _lote_q = st.text_input("Número de lote", key="trz_lote_input",
                                    placeholder="ej: L2024-001, LOTE3...")
            if _lote_q and len(_lote_q) >= 2:
                _df_trz = hist_df[
                    hist_df["Lote"].astype(str).str.contains(_lote_q, case=False, na=False)
                ].copy()
                if _df_trz.empty:
                    st.info(f"Sin movimientos para el lote '{_lote_q}'.")
                else:
                    _trz_ent = _df_trz[_df_trz["Tipo"] == "Entrada"]["Cantidad"].sum()
                    _trz_sal = _df_trz[_df_trz["Tipo"] == "Salida"]["Cantidad"].sum()
                    _tc1, _tc2, _tc3, _tc4 = st.columns(4)
                    _tc1.metric("Movimientos",      len(_df_trz))
                    _tc2.metric("Entradas totales", f"{_trz_ent:,.1f}")
                    _tc3.metric("Salidas totales",  f"{_trz_sal:,.1f}")
                    _tc4.metric("Stock neto",       f"{_trz_ent - _trz_sal:,.1f}")
                    st.dataframe(
                        _df_trz[["Fecha","Tipo","Producto","Cantidad","Unidad","Lote","Depósito","Referencia","Usuario","Anulado"]],
                        use_container_width=True, hide_index=True
                    )
                    st.download_button("📥 Exportar trazabilidad (.xlsx)",
                                       data=to_excel_bytes(_df_trz, "Trazabilidad"),
                                       file_name=f"trz_lote_{_lote_q}.xlsx")

        # Historial de transferencias
        conn = conectar_db()
        df_tr = _rsql("""
                SELECT t.id_transferencia "ID", t.fecha_hora "Fecha", p.nombre "Producto",
                       t.cantidad "Cantidad", t.lote "Lote",
                       t.deposito_origen "Origen", t.deposito_destino "Destino",
                       t.referencia "Referencia", t.usuario "Usuario"
                FROM transferencias t JOIN productos p ON t.id_producto=p.id_producto
                ORDER BY t.id_transferencia DESC""", conn)
        df_inv_h = _rsql("SELECT * FROM inventario_fisico ORDER BY id_inventario DESC", conn)
        conn.close()

        if not df_tr.empty:
            st.markdown("---")
            st.subheader("↔️ Historial de Transferencias")
            st.caption(f"{len(df_tr)} transferencias registradas")
            st.dataframe(df_tr, use_container_width=True, hide_index=True)
            st.download_button("📥 Exportar transferencias (.xlsx)",
                               data=to_excel_bytes(df_tr, "Transferencias"),
                               file_name=f"transferencias_{now_ar().strftime('%Y%m%d')}.xlsx")

        if not df_inv_h.empty:
            st.markdown("---")
            st.subheader("📋 Auditorías de Inventario")
            df_inv_show = df_inv_h.rename(columns={
                "fecha_conteo":"Fecha","codigo":"Código","producto":"Producto","deposito":"Depósito",
                "stock_sistema":"Sistema","conteo_fisico":"Conteo","diferencia":"Dif","observaciones":"Notas"
            })
            st.dataframe(df_inv_show, use_container_width=True, hide_index=True)
            st.download_button("📥 Exportar auditorías (.xlsx)",
                               data=to_excel_bytes(df_inv_show, "Auditorias"),
                               file_name=f"auditorias_{now_ar().strftime('%Y%m%d')}.xlsx")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 7 — VALORIZACIÓN Y PRECIOS
# ═══════════════════════════════════════════════════════════════════════════════

with tab6:
    if _tab_abierta(tab6): _render_tab6()

@st.fragment
def _render_tab7():
    st.subheader("💲 Valorización de Inventario")
    st.caption("Aquí podés asignar precios a cada producto para calcular el valor total del inventario en USD y ARS.")
    stk_full = obtener_stock_full()
    prod_full = obtener_productos_completo()

    if stk_full.empty:
        st.info("Sin datos de stock para valorizar.")
    else:
        # Tipo de cambio
        cv1, cv2, cv3 = st.columns(3)
        with cv1:
            tc_stored = float(obtener_metadata("tipo_cambio") or 1000)
            tipo_cambio = st.number_input("Tipo de cambio ARS/USD",
                                          min_value=1.0, value=tc_stored, step=10.0, key="tc_val")
            if st.button("💾 Guardar TC"):
                guardar_metadata("tipo_cambio", str(tipo_cambio))
                st.success("Tipo de cambio actualizado.")

        st.markdown("---")
        st.write("### 🏷️ Actualizar Precios por Producto")
        st.caption("Editá directamente la tabla. Los precios se guardan al hacer clic en Guardar.")

        if not prod_full.empty:
            cols_precio = ["nombre","precio_unitario","moneda_precio","proveedor","fecha_vencimiento"]
            cols_precio = [c for c in cols_precio if c in prod_full.columns]
            df_edit = prod_full[cols_precio].copy().rename(columns={
                "nombre":"Producto","precio_unitario":"Precio","moneda_precio":"Moneda",
                "proveedor":"Proveedor","fecha_vencimiento":"Vencimiento"
            })
            edited = st.data_editor(
                df_edit,
                column_config={
                    "Precio":      st.column_config.NumberColumn("Precio", min_value=0.0, format="%.2f"),
                    "Moneda":      st.column_config.SelectboxColumn("Moneda", options=["USD","ARS"]),
                    "Proveedor":   st.column_config.TextColumn("Proveedor"),
                    "Vencimiento": st.column_config.TextColumn("Vencimiento (dd/mm/aaaa)"),
                },
                hide_index=True,
                use_container_width=True,
                key="editor_precios"
            )
            if st.button("💾 Guardar Precios", type="primary"):
                conn = conectar_db()
                for _, r in edited.iterrows():
                    precio = float(r["Precio"]) if r["Precio"] else 0.0
                    moneda = r.get("Moneda","USD") or "USD"
                    prov   = r.get("Proveedor","") or ""
                    venc   = r.get("Vencimiento","") or ""
                    conn.execute("""UPDATE productos
                        SET precio_unitario=?, moneda_precio=?, proveedor=?, fecha_vencimiento=?
                        WHERE nombre=?""",
                        (precio, moneda, prov, venc, r["Producto"]))
                    if precio > 0:
                        id_p = conn.execute("SELECT id_producto FROM productos WHERE nombre=?",
                                            (r["Producto"],)).fetchone()
                        if id_p:
                            conn.execute("""INSERT INTO precios_historicos
                                (id_producto,fecha,precio,moneda,usuario) VALUES (?,?,?,?,?)""",
                                (id_p[0], now_ar().strftime("%d/%m/%Y"), precio, moneda,
                                 usuario_actual()))
                conn.commit(); conn.close()
                limpiar_cache()
                st.success("✅ Precios actualizados.")
                st.rerun(scope="app")

        st.markdown("---")
        st.write("### 📊 Inventario Valorizado")
        prod_refr = obtener_productos_completo()
        if not prod_refr.empty:
            stk_val = stk_full.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
            stk_val = stk_val.merge(
                prod_refr[["nombre","precio_unitario","moneda_precio"]].rename(columns={"nombre":"Producto"}),
                on="Producto", how="left"
            )
            stk_val["precio_unitario"] = stk_val["precio_unitario"].fillna(0)
            stk_val["moneda_precio"]   = stk_val["moneda_precio"].fillna("USD")
            stk_val["Valor_USD"] = stk_val.apply(
                lambda r: r["Stock Actual"] * r["precio_unitario"]
                          if r["moneda_precio"]=="USD"
                          else r["Stock Actual"] * r["precio_unitario"] / tipo_cambio, axis=1
            )
            stk_val["Valor_ARS"] = stk_val["Valor_USD"] * tipo_cambio
            total_usd = stk_val["Valor_USD"].sum()
            total_ars = stk_val["Valor_ARS"].sum()

            cv_kpi1, cv_kpi2 = st.columns(2)
            with cv_kpi1: st.metric("💵 Valor Total USD", f"USD {total_usd:,.2f}")
            with cv_kpi2: st.metric("💴 Valor Total ARS", f"ARS {total_ars:,.0f}")

            df_show = (stk_val[["Producto","Unidad","Stock Actual",
                                 "precio_unitario","moneda_precio","Valor_USD","Valor_ARS"]]
                       .sort_values("Valor_USD", ascending=False)
                       .rename(columns={
                           "precio_unitario":"Precio Unit.", "moneda_precio":"Moneda",
                           "Valor_USD":"Valor USD","Valor_ARS":"Valor ARS"
                       }))
            st.dataframe(df_show, use_container_width=True, hide_index=True)
            st.download_button("📥 Exportar Valorización",
                               data=to_excel_bytes(df_show, "Valorización"),
                               file_name="valorizacion_stock.xlsx")

        st.markdown("---")
        st.write("### 💹 Margen Bruto por Producto")
        st.caption("Cruza el precio de costo (valorización) con el precio de venta (lista 2026) para estimar margen bruto.")
        lp_mg = obtener_lista_precios()
        if lp_mg.empty:
            st.info("Cargá la Lista de Precios 2026 en la pestaña 🏷️ Lista de Precios para ver el margen.")
        elif not prod_refr.empty:
            _stk_mg = stk_full.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
            _stk_mg = _stk_mg.merge(
                prod_refr[["nombre","precio_unitario","moneda_precio"]].rename(columns={"nombre":"Producto"}),
                on="Producto", how="left"
            )
            _lp_map = lp_mg.groupby("producto")["precio_vta"].mean().reset_index()
            _lp_map.columns = ["Producto", "precio_vta"]
            _stk_mg = _stk_mg.merge(_lp_map, on="Producto", how="left")
            _tc_mg = float(obtener_metadata("tipo_cambio") or 1000)
            _stk_mg["Costo_USD"] = _stk_mg.apply(
                lambda r: r["precio_unitario"] if r.get("moneda_precio","USD")=="USD"
                          else (r["precio_unitario"] / _tc_mg), axis=1
            ).fillna(0)
            _stk_mg["Venta_ARS"]  = _stk_mg["precio_vta"].fillna(0)
            _stk_mg["Venta_USD"]  = _stk_mg["Venta_ARS"] / _tc_mg
            _stk_mg["Margen_USD"] = (_stk_mg["Venta_USD"] - _stk_mg["Costo_USD"]).round(2)
            _stk_mg["Margen_%"]   = _stk_mg.apply(
                lambda r: round((r["Margen_USD"] / r["Costo_USD"]) * 100, 1) if r["Costo_USD"] > 0 else None, axis=1
            )
            _stk_mg["Stock_Valor_USD"] = _stk_mg["Stock Actual"] * _stk_mg["Costo_USD"]
            _stk_mg_show = _stk_mg[_stk_mg["Costo_USD"] > 0].sort_values("Margen_%", ascending=False)
            if _stk_mg_show.empty:
                st.info("Asigná precios de costo en 'Actualizar Precios por Producto' para ver el margen.")
            else:
                _mg1, _mg2 = st.columns(2)
                with _mg1:
                    _avg_margin = _stk_mg_show["Margen_%"].mean()
                    st.metric("Margen promedio", f"{_avg_margin:.1f}%")
                with _mg2:
                    _productos_sin_vta = len(_stk_mg[_stk_mg["precio_vta"].isna() | (_stk_mg["precio_vta"] == 0)])
                    st.metric("Sin precio de venta", _productos_sin_vta)
                fig_mg = px.bar(
                    _stk_mg_show.head(20).sort_values("Margen_%"),
                    x="Margen_%", y="Producto", orientation="h",
                    color="Margen_%", color_continuous_scale=["#dc3545","#ffc107","#28a745"],
                    title="Margen Bruto % por Producto",
                    labels={"Margen_%":"Margen %"}
                )
                fig_mg.update_layout(height=400, showlegend=False, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_mg, use_container_width=True)
                st.dataframe(
                    _stk_mg_show[["Producto","Stock Actual","Costo_USD","Venta_USD","Margen_USD","Margen_%"]]
                    .rename(columns={"Stock Actual":"Stock","Costo_USD":"Costo USD",
                                     "Venta_USD":"PVta USD","Margen_USD":"Margen USD","Margen_%":"Margen %"})
                    .round(2),
                    use_container_width=True, hide_index=True
                )
                st.download_button("📥 Exportar Margen Bruto (.xlsx)",
                                   data=to_excel_bytes(_stk_mg_show, "Margen"),
                                   file_name="margen_bruto.xlsx")

        st.markdown("---")
        st.write("### 🛒 Orden de Reposición y Forecast")
        U_rep = st.session_state.umbral_alerta
        consumo_df = calcular_rotacion_stock()
        orden_bin  = generar_orden_reposicion(stk_full, U_rep, consumo_df)
        bajo_n_rep = len(stk_full[stk_full["Stock Actual"] < U_rep])

        _fc1, _fc2, _fc3 = st.columns(3)
        with _fc1:
            dias_fc = st.selectbox("Horizonte de forecast", [15, 30, 60, 90], index=1,
                                   help="Días hacia adelante para proyectar la necesidad de compra")
        with _fc2:
            st.metric("Productos bajo umbral", bajo_n_rep,
                       help=f"Tienen menos de {U_rep} unidades en stock")
        with _fc3:
            df_fc_now = calcular_forecast(dias_fc)
            st.metric("Necesitan reposición", len(df_fc_now),
                       help=f"Productos que se agotarían en los próximos {dias_fc} días")

        if not df_fc_now.empty:
            fig_fc = px.bar(
                df_fc_now.head(20).sort_values("Necesidad_Compra", ascending=True),
                x="Necesidad_Compra", y="Producto", orientation="h",
                title=f"Necesidad de compra — próximos {dias_fc} días",
                color="Necesidad_Compra", color_continuous_scale=["#ffc107","#dc3545"],
                labels={"Necesidad_Compra":"Unidades a reponer"}
            )
            fig_fc.update_layout(height=380, showlegend=False, margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig_fc, use_container_width=True)
            st.dataframe(
                df_fc_now[["Producto","Unidad","Stock Actual","Consumo_Proyectado","Necesidad_Compra","Días_Cobertura"]]
                .rename(columns={"Stock Actual":"Stock","Consumo_Proyectado":f"Consumo {dias_fc}d",
                                  "Necesidad_Compra":"A Reponer","Días_Cobertura":"Días Cob."}),
                use_container_width=True, hide_index=True
            )

        _or1, _or2, _or3 = st.columns(3)
        with _or1:
            st.download_button("📥 Orden de Reposición (.xlsx)",
                               data=orden_bin, file_name="orden_reposicion.xlsx",
                               use_container_width=True)
        with _or2:
            _oc_pdf = generar_orden_compra_pdf(
                df_fc_now if not df_fc_now.empty else pd.DataFrame(),
                proveedor="Bayer CropScience / Monsanto-Bayer"
            )
            if _oc_pdf:
                st.download_button("🖨️ Orden de Compra PDF",
                                   data=_oc_pdf, file_name="orden_compra.pdf",
                                   mime="application/pdf", use_container_width=True)
        with _or3:
            st.download_button("📥 Forecast (.xlsx)",
                               data=to_excel_bytes(df_fc_now, "Forecast") if not df_fc_now.empty else b"",
                               file_name=f"forecast_{dias_fc}d.xlsx",
                               use_container_width=True)

        # Historial de precios
        st.markdown("---")
        st.write("### 📈 Historial de Precios")
        conn = conectar_db()
        df_ph = _rsql("""
                SELECT ph.fecha "Fecha", p.nombre "Producto",
                       ph.precio "Precio", ph.moneda "Moneda", ph.usuario "Usuario"
                FROM precios_historicos ph JOIN productos p ON ph.id_producto=p.id_producto
                ORDER BY ph.id_precio DESC LIMIT 200""", conn)
        conn.close()
        if not df_ph.empty:
            prod_hist = st.selectbox("Producto para ver evolución",
                                     ["Todos"]+sorted(df_ph["Producto"].unique().tolist()),
                                     key="prod_hist")
            df_ph_f = df_ph if prod_hist=="Todos" else df_ph[df_ph["Producto"]==prod_hist]
            st.dataframe(df_ph_f, use_container_width=True, hide_index=True)
            if prod_hist != "Todos" and len(df_ph_f) > 1:
                fig_ph = px.line(df_ph_f.sort_values("Fecha"), x="Fecha", y="Precio",
                                 title=f"Evolución Precio — {prod_hist}")
                st.plotly_chart(fig_ph, use_container_width=True)
        else:
            st.caption("Sin historial de precios todavía.")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 8 — REPORTES
# ═══════════════════════════════════════════════════════════════════════════════

with tab7:
    if _tab_abierta(tab7): _render_tab7()

@st.fragment
def _render_tab8():
    st.subheader("📈 Reportes y Análisis")
    r_tab1, r_tab2, r_tab3, r_tab4, r_tab5, r_tab6, r_tab7, r_tab8, r_tab9, r_tab10, r_tab11, r_tab12, r_tab13 = st.tabs([
        "👥 Dashboard Vendedores",
        "🔄 Rotación de Stock",
        "⏰ Vencimientos",
        "📄 Reporte Mensual",
        "📊 Resumen Ejecutivo",
        "⏸️ Stock Inmovilizado",
        "⚡ Eficiencia Entregas",
        "🏆 Ranking Clientes",
        "📉 Proyección de Quiebre",
        "😴 Clientes Sin Actividad",
        "🔮 Predicción de Demanda",
        "💰 Clientes más Rentables",
        "🗺️ Producto por Zona",
    ])

    # ── Vendedores ────────────────────────────────────────────────────────────
    with r_tab1:
        st.write("### 👥 Performance por Vendedor")
        ent_all = obtener_entregas()
        if ent_all.empty:
            st.info("Sin datos de entregas.")
        else:
            ent_all["vendedor"] = ent_all["vendedor"].replace("","S/V")
            rv1, rv2 = st.columns(2)
            with rv1:
                f_hoja_v = st.selectbox("Hoja",
                    ["Todas","LA CLEMENTINA S.A","LCAGRO S.A","BAYER DEP55","BAYER DIRECTA"],
                    key="f_hoja_vend")
            with rv2:
                f_est_v = st.selectbox("Estado",
                    ["Todos"]+sorted(ent_all["estado"].dropna().unique().tolist()),
                    key="f_est_vend")
            df_v = ent_all.copy()
            if f_hoja_v != "Todas": df_v = df_v[df_v["hoja"]==f_hoja_v]
            if f_est_v  != "Todos": df_v = df_v[df_v["estado"]==f_est_v]

            pivot_v = df_v.groupby("vendedor").agg(
                Clientes=("cliente","nunique"),
                Registros=("id_entrega","count"),
                Comprado=("cantidad_comprada","sum"),
                Entregado=("cant_entregada","sum"),
                Pendiente=("pendiente","sum"),
            ).reset_index()
            pivot_v["% Entregado"] = (pivot_v["Entregado"]/pivot_v["Comprado"].replace(0,1)*100).round(1)
            pivot_v = pivot_v.sort_values("Pendiente", ascending=False)
            st.dataframe(pivot_v, use_container_width=True, hide_index=True)

            fig_vend = px.bar(pivot_v, x="vendedor", y=["Entregado","Pendiente"],
                              barmode="stack", title="Entregado vs Pendiente por Vendedor",
                              color_discrete_sequence=["#28a745","#dc3545"])
            fig_vend.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig_vend, use_container_width=True)

            # Pivot producto × vendedor
            st.write("#### Pendiente por Producto × Vendedor")
            pv2 = df_v[df_v["pendiente"] > 0].pivot_table(
                index="producto", columns="vendedor", values="pendiente",
                aggfunc="sum", fill_value=0
            ).reset_index()
            st.dataframe(pv2, use_container_width=True, hide_index=True)

    # ── Rotación ─────────────────────────────────────────────────────────────
    with r_tab2:
        st.write("### 🔄 Rotación de Stock")
        st.caption("Días de cobertura = Stock actual ÷ Salidas promedio diarias (90 días).")
        dias_h = st.slider("Ventana histórica (días)", 30, 180, 90, key="dias_rot")
        df_rot = calcular_rotacion_stock(dias_h)
        if df_rot.empty:
            st.info("Sin movimientos suficientes para calcular rotación.")
        else:
            cr1, cr2, cr3 = st.columns(3)
            with cr1:
                sin_mov = len(df_rot[df_rot["Días_Cobertura"].isna()])
                st.metric("Sin movimiento", sin_mov)
            with cr2:
                crit_rot = len(df_rot[df_rot["Días_Cobertura"].notna() & (df_rot["Días_Cobertura"] < 30)])
                st.metric("Cobertura < 30d 🚨", crit_rot)
            with cr3:
                ok_rot = len(df_rot[df_rot["Días_Cobertura"].notna() & (df_rot["Días_Cobertura"] >= 30)])
                st.metric("Cobertura OK ✅", ok_rot)

            st.dataframe(
                df_rot.rename(columns={
                    "Total_Salidas":"Salidas 90d","Sal_Diarias":"Sal/Día",
                    "Días_Cobertura":"Días Cobertura","Rotación_Anual":"Rotación Anual"
                }),
                use_container_width=True, hide_index=True
            )

            df_rot_graf = df_rot[df_rot["Días_Cobertura"].notna()].sort_values("Días_Cobertura").head(20)
            if not df_rot_graf.empty:
                fig_rot = px.bar(df_rot_graf, x="Días_Cobertura", y="Producto",
                                 orientation="h", title="Días de Cobertura (Top 20 más críticos)",
                                 color="Días_Cobertura", color_continuous_scale="RdYlGn")
                fig_rot.update_layout(height=500, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_rot, use_container_width=True)

            st.download_button("📥 Exportar Rotación",
                               data=to_excel_bytes(df_rot, "Rotacion"),
                               file_name="rotacion_stock.xlsx")

    # ── Vencimientos por Lote ─────────────────────────────────────────────────
    with r_tab3:
        st.write("### ⏰ Control de Vencimientos por Lote")

        df_lotes = obtener_lotes_vencimiento()

        if df_lotes.empty:
            st.info("Sin datos de lotes. Importá el archivo de lotes desde **⚙️ Configuración → Importación**.")
        else:
            # Calcular días restantes
            def _dias_v(fv):
                if not fv: return None
                try:
                    return (datetime.strptime(str(fv)[:10], "%d/%m/%Y") - now_ar()).days
                except Exception:
                    return None

            df_lotes["dias"] = df_lotes["fecha_vencimiento"].apply(_dias_v)

            def _sem_v(d):
                if d is None:   return "⚪ Sin fecha"
                if d < 0:       return "🔴 Vencido"
                if d < 30:      return "🟠 Crítico"
                if d < 90:      return "🟡 Próximo"
                return "🟢 OK"

            df_lotes["Estado"] = df_lotes["dias"].apply(_sem_v)

            # ── KPIs globales ─────────────────────────────────────────────────
            _con_fecha = df_lotes[df_lotes["dias"].notna()]
            _lv1, _lv2, _lv3, _lv4, _lv5 = st.columns(5)
            _lv1.metric("Lotes totales",      len(df_lotes))
            _lv2.metric("🔴 Vencidos",        int((_con_fecha["dias"] < 0).sum()))
            _lv3.metric("🟠 Críticos (<30d)", int(((_con_fecha["dias"] >= 0) & (_con_fecha["dias"] < 30)).sum()))
            _lv4.metric("🟡 Próximos (30-90d)",int(((_con_fecha["dias"] >= 30) & (_con_fecha["dias"] < 90)).sum()))
            _lv5.metric("🟢 OK",              int((_con_fecha["dias"] >= 90).sum()))

            # Alerta inmediata si hay vencidos con stock positivo
            _venc_con_stock = df_lotes[(df_lotes["dias"].notna()) &
                                       (df_lotes["dias"] < 0) &
                                       (df_lotes["stock"] > 0)]
            if not _venc_con_stock.empty:
                st.error(f"🚨 **{len(_venc_con_stock)} lotes VENCIDOS con stock positivo** — "
                         f"requieren revisión urgente. Stock total involucrado: "
                         f"{_venc_con_stock['stock'].sum():,.1f}")

            st.markdown("---")

            # ── Filtros ───────────────────────────────────────────────────────
            _fl1, _fl2, _fl3 = st.columns([2, 2, 2])
            with _fl1:
                _est_opts = ["Todos", "🔴 Vencido", "🟠 Crítico", "🟡 Próximo", "🟢 OK", "⚪ Sin fecha"]
                _est_fil  = st.selectbox("Estado", _est_opts, key="venc_est_fil")
            with _fl2:
                _prods_v  = ["Todos"] + sorted(df_lotes["producto"].dropna().unique().tolist())
                _prod_fil = st.selectbox("Producto", _prods_v, key="venc_prod_fil")
            with _fl3:
                _dias_max = st.number_input("Mostrar vencimientos en próximos N días (0 = todos)",
                                            min_value=0, value=365, step=30, key="venc_dias_max")

            df_v = df_lotes.copy()
            if _est_fil != "Todos":
                df_v = df_v[df_v["Estado"] == _est_fil]
            if _prod_fil != "Todos":
                df_v = df_v[df_v["producto"] == _prod_fil]
            if _dias_max > 0:
                df_v = df_v[(df_v["dias"].isna()) | (df_v["dias"] <= _dias_max)]

            df_v = df_v.sort_values("dias", na_position="last")

            st.caption(f"Mostrando {len(df_v):,} lotes")

            # ── Vista agrupada por Producto ───────────────────────────────────
            _vista = st.radio("Vista", ["Por Lote (detalle)", "Por Producto (resumen)"],
                              horizontal=True, key="venc_vista")

            if _vista == "Por Producto (resumen)":
                _grp = (df_v.groupby(["producto", "unidad"])
                        .agg(
                            Lotes=("lote", "count"),
                            Stock_Total=("stock", "sum"),
                            Vencido=("dias", lambda x: int((x < 0).sum())),
                            Critico=("dias", lambda x: int(((x >= 0) & (x < 30)).sum())),
                            Proximo=("dias", lambda x: int(((x >= 30) & (x < 90)).sum())),
                            Venc_Minima=("dias", "min"),
                        )
                        .reset_index()
                        .rename(columns={
                            "producto": "Producto", "unidad": "Unidad",
                            "Stock_Total": "Stock Total", "Venc_Minima": "Días al próximo venc."
                        }))

                def _sem_row(row):
                    if row["Vencido"] > 0:   return "🔴 Tiene vencidos"
                    if row["Critico"] > 0:   return "🟠 Crítico"
                    if row["Proximo"] > 0:   return "🟡 Próximo"
                    return "🟢 OK"

                _grp["Estado General"] = _grp.apply(_sem_row, axis=1)
                _grp = _grp.sort_values("Días al próximo venc.", na_position="last")

                st.dataframe(
                    _grp[["Producto","Unidad","Lotes","Stock Total",
                           "Vencido","Critico","Proximo","Días al próximo venc.","Estado General"]],
                    use_container_width=True, hide_index=True,
                    column_config={
                        "Stock Total":              st.column_config.NumberColumn(format="%.1f"),
                        "Días al próximo venc.":    st.column_config.NumberColumn(format="%d"),
                    }
                )
                st.download_button("📥 Exportar resumen (.xlsx)",
                                   data=to_excel_bytes(_grp, "Resumen_Vencimientos"),
                                   file_name=f"venc_resumen_{now_ar().strftime('%Y%m%d')}.xlsx")

            else:  # Detalle por lote
                _show = df_v[["producto","unidad","deposito","lote","stock",
                               "fecha_vencimiento","fecha_fabricacion","dias","Estado"]].rename(columns={
                    "producto":"Producto","unidad":"Unidad","deposito":"Depósito",
                    "lote":"Lote","stock":"Stock","fecha_vencimiento":"Vence",
                    "fecha_fabricacion":"Fabricación","dias":"Días restantes","Estado":"Estado"
                })
                st.dataframe(
                    _show,
                    use_container_width=True, hide_index=True,
                    column_config={
                        "Stock":           st.column_config.NumberColumn(format="%.2f"),
                        "Días restantes":  st.column_config.NumberColumn(format="%d"),
                    }
                )
                st.download_button("📥 Exportar detalle (.xlsx)",
                                   data=to_excel_bytes(_show, "Detalle_Lotes"),
                                   file_name=f"venc_detalle_{now_ar().strftime('%Y%m%d')}.xlsx")

            # ── Exportar lotes vencidos para baja ────────────────────────────
            _lv_para_baja = df_v[df_v["Estado"] == "🔴 Vencido"].copy()
            if not _lv_para_baja.empty:
                st.markdown("---")
                st.warning(f"**{len(_lv_para_baja)} lotes vencidos** con stock total "
                           f"{_lv_para_baja['stock'].sum():,.1f} unidades.")
                st.download_button("📋 Exportar lotes vencidos para gestión de baja",
                                   data=generar_venc_excel_baja(_lv_para_baja),
                                   file_name=f"lotes_vencidos_{now_ar().strftime('%Y%m%d')}.xlsx")

            # ── QR por lote ───────────────────────────────────────────────────
            with st.expander("🏷️ Generar QR de lote", expanded=False):
                _qr_cols = st.columns(4)
                with _qr_cols[0]:
                    _qr_prod = st.selectbox("Producto", sorted(df_lotes["producto"].dropna().unique()),
                                            key="qr_prod")
                _lotes_del_prod = df_lotes[df_lotes["producto"] == _qr_prod]
                with _qr_cols[1]:
                    _qr_lote = st.selectbox("Lote", _lotes_del_prod["lote"].fillna("S/L").unique(),
                                            key="qr_lote")
                with _qr_cols[2]:
                    _qr_dep  = st.text_input("Depósito", key="qr_dep")
                with _qr_cols[3]:
                    _qr_row  = _lotes_del_prod[_lotes_del_prod["lote"] == _qr_lote]
                    _qr_venc = _qr_row["fecha_vencimiento"].iloc[0] if not _qr_row.empty else ""
                    st.text_input("Vencimiento", value=str(_qr_venc), disabled=True, key="qr_venc_disp")
                if st.button("📲 Generar QR", key="btn_qr_lote"):
                    _qr_bytes = generar_qr_lote(_qr_prod, _qr_lote, str(_qr_venc), _qr_dep)
                    if _qr_bytes:
                        st.image(_qr_bytes, width=200, caption=f"{_qr_prod} · {_qr_lote}")
                        st.download_button("⬇️ Descargar QR (.png)", data=_qr_bytes,
                                           file_name=f"qr_{_qr_lote}.png", mime="image/png")

            # ── Timeline de vencimientos ──────────────────────────────────────
            st.markdown("---")
            st.write("#### 📅 Timeline: Stock que vence por mes")
            _tl = generar_vencimientos_timeline()
            if not _tl.empty:
                _hoy_mes = now_ar().strftime("%Y-%m")
                _tl_fut  = _tl[_tl["Mes"] >= _hoy_mes]
                _tl_grp  = _tl_fut.groupby("Mes")["Stock"].sum().reset_index()
                if not _tl_grp.empty:
                    _fig_tl = px.bar(_tl_grp, x="Mes", y="Stock",
                                     title="Unidades que vencen por mes (próximos meses)",
                                     color="Stock",
                                     color_continuous_scale=["#28a745","#ffc107","#dc3545"],
                                     labels={"Stock":"Unidades","Mes":"Mes"})
                    _fig_tl.update_layout(height=300, margin=dict(l=0,r=0,t=40,b=0),
                                          showlegend=False)
                    st.plotly_chart(_fig_tl, use_container_width=True)

                    # Top productos que más vencen en próximos 90d
                    _90d = now_ar()
                    _tl_90 = _tl_fut[_tl_fut["Mes"] <= (_90d.replace(month=min(_90d.month+3,12)
                                                         ).strftime("%Y-%m"))]
                    if not _tl_90.empty:
                        _top_venc = (_tl_90.groupby("Producto")["Stock"].sum()
                                     .reset_index().sort_values("Stock", ascending=False).head(10))
                        st.caption("**Top 10 productos con más stock venciendo en 90 días:**")
                        st.dataframe(_top_venc, use_container_width=True, hide_index=True)

            # ── Conciliación Sistema vs Lotes ─────────────────────────────────
            st.markdown("---")
            with st.expander("⚖️ Conciliación: Stock Sistema vs Lotes Importados", expanded=False):
                st.caption("Compara el stock calculado por movimientos contra la suma de lotes de MacroGest.")
                _conc = conciliar_stock_vs_lotes()
                if _conc.empty:
                    st.info("Necesitás tener stock y lotes importados para ver la conciliación.")
                else:
                    _cc1, _cc2, _cc3 = st.columns(3)
                    _cc1.metric("Productos coinciden", int((_conc["Estado"] == "✅ Coincide").sum()))
                    _cc2.metric("Sobrante en sistema", int((_conc["Estado"] == "📈 Sobrante en sistema").sum()))
                    _cc3.metric("Faltante en sistema", int((_conc["Estado"] == "📉 Faltante en sistema").sum()))
                    _conc_fil = st.radio("Filtrar", ["Todos","Solo diferencias"],
                                         horizontal=True, key="conc_fil")
                    _df_conc_show = (_conc if _conc_fil == "Todos"
                                     else _conc[_conc["Estado"] != "✅ Coincide"])
                    st.dataframe(
                        _df_conc_show.rename(columns={
                            "Stock Sistema":"Sistema","Stock Lotes":"Lotes"
                        }),
                        use_container_width=True, hide_index=True,
                        column_config={
                            "Sistema":    st.column_config.NumberColumn(format="%.2f"),
                            "Lotes":      st.column_config.NumberColumn(format="%.2f"),
                            "Diferencia": st.column_config.NumberColumn(format="%.2f"),
                        }
                    )
                    st.download_button("📥 Exportar conciliación (.xlsx)",
                                       data=to_excel_bytes(_conc, "Conciliacion"),
                                       file_name=f"conciliacion_{now_ar().strftime('%Y%m%d')}.xlsx")

    # ── Resumen Ejecutivo ─────────────────────────────────────────────────────
    with r_tab5:
        st.write("### 📊 Resumen Ejecutivo")
        st.caption(f"Generado el {now_ar().strftime('%d/%m/%Y %H:%M')} · La Clementina S.A.")
        _re_stock = obtener_stock_con_compromisos()
        _re_ent   = obtener_entregas()
        _re_mg    = obtener_entregas("MACROGEST")
        _re_U     = st.session_state.umbral_alerta

        if not _re_stock.empty:
            # KPIs principales
            st.markdown("#### 📦 Stock")
            _ek1,_ek2,_ek3,_ek4,_ek5,_ek6 = st.columns(6)
            with _ek1: st.metric("Productos",     _re_stock["Producto"].nunique())
            with _ek2: st.metric("Depósitos",     _re_stock["Deposito"].nunique())
            with _ek3: st.metric("Vol. Total",    f"{_re_stock['Stock Actual'].sum():,.0f}")
            with _ek4: st.metric("Bajo umbral 🟡", int((_re_stock["Stock Actual"].between(0, _re_U, inclusive="left")).sum()))
            with _ek5: st.metric("Negativo 🔴",   int((_re_stock["Stock Actual"] < 0).sum()))
            with _ek6: st.metric("Comprometido 🟠", int((_re_stock["Disponible Neto"] < 0).sum()))

            # Stock crítico
            _crit = _re_stock[_re_stock["Stock Actual"] < _re_U].sort_values("Stock Actual").head(10)
            if not _crit.empty:
                st.markdown("**🚨 Productos críticos (bajo umbral o negativos)**")
                st.dataframe(_crit[["Producto","Deposito","Stock Actual","Comprometido","Disponible Neto"]],
                             use_container_width=True, hide_index=True)

        if not _re_ent.empty:
            st.markdown("---")
            st.markdown("#### 📋 Entregas")
            _ee_pend = _re_ent[_re_ent["pendiente"] > 0]
            _ee_dias = (_ee_pend["dia_recibido"].apply(dias_desde)
                        if "dia_recibido" in _ee_pend.columns
                        else pd.Series(0, index=_ee_pend.index))
            _ee1,_ee2,_ee3,_ee4 = st.columns(4)
            with _ee1: st.metric("Registros pendientes", len(_ee_pend))
            with _ee2: st.metric("Clientes",             _ee_pend["cliente"].nunique())
            with _ee3: st.metric("Vol. pendiente",       f"{_ee_pend['pendiente'].sum():,.0f}")
            with _ee4: st.metric("+30 días ⏳",           int((_ee_dias > 30).sum()))

        if not _re_mg.empty:
            st.markdown("---")
            st.markdown("#### 🔄 Sin Entregar MacroGest")
            _em_pend = _re_mg[_re_mg["pendiente"] > 0]
            _em1,_em2,_em3 = st.columns(3)
            with _em1: st.metric("Pedidos pendientes", len(_em_pend))
            with _em2: st.metric("Clientes",           _em_pend["cliente"].nunique())
            with _em3: st.metric("Vol. pendiente",     f"{_em_pend['pendiente'].sum():,.0f}")

        # Descarga todo en un solo Excel + PDF
        st.markdown("---")
        _dej1, _dej2 = st.columns(2)
        with _dej1:
            if st.button("📥 Excel Ejecutivo (.xlsx)", type="primary"):
                _out_ej = io.BytesIO()
                with pd.ExcelWriter(_out_ej, engine="openpyxl") as _w:
                    if not _re_stock.empty:
                        _re_stock.to_excel(_w, index=False, sheet_name="Stock_Actual")
                        _crit_all = _re_stock[_re_stock["Stock Actual"] < _re_U]
                        if not _crit_all.empty:
                            _crit_all.to_excel(_w, index=False, sheet_name="Stock_Critico")
                    if not _re_ent.empty:
                        _re_ent[_re_ent["pendiente"] > 0].to_excel(_w, index=False, sheet_name="Entregas_Pendientes")
                    if not _re_mg.empty:
                        _re_mg[_re_mg["pendiente"] > 0].to_excel(_w, index=False, sheet_name="SinEntregar_MG")
                    _kpi_ej = pd.DataFrame({
                        "Indicador": ["Fecha","Productos","Depósitos","Stock Negativo","Bajo Umbral",
                                      "Pendientes Entregas","Pendientes MG"],
                        "Valor": [
                            now_ar().strftime("%d/%m/%Y %H:%M"),
                            _re_stock["Producto"].nunique() if not _re_stock.empty else 0,
                            _re_stock["Deposito"].nunique() if not _re_stock.empty else 0,
                            int((_re_stock["Stock Actual"] < 0).sum()) if not _re_stock.empty else 0,
                            int((_re_stock["Stock Actual"].between(0,_re_U,inclusive="left")).sum()) if not _re_stock.empty else 0,
                            len(_re_ent[_re_ent["pendiente"]>0]) if not _re_ent.empty else 0,
                            len(_re_mg[_re_mg["pendiente"]>0])  if not _re_mg.empty  else 0,
                        ]
                    })
                    _kpi_ej.to_excel(_w, index=False, sheet_name="KPIs")
                st.download_button("⬇️ Descargar Excel",
                                   data=_out_ej.getvalue(),
                                   file_name=f"ejecutivo_{now_ar().strftime('%Y%m%d_%H%M')}.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with _dej2:
            if PDF_AVAILABLE:
                if st.button("📄 PDF Ejecutivo con Logo LC"):
                    _pdf_ej = generar_ejecutivo_pdf()
                    if _pdf_ej:
                        st.download_button("⬇️ Descargar PDF",
                                           data=_pdf_ej,
                                           file_name=f"ejecutivo_{now_ar().strftime('%Y%m%d_%H%M')}.pdf",
                                           mime="application/pdf")
            else:
                st.caption("PDF: `pip install reportlab`")

    # ── Reporte Mensual ───────────────────────────────────────────────────────
    with r_tab4:
        st.write("### 📄 Reporte Mensual Consolidado")
        rm1, rm2 = st.columns(2)
        with rm1:
            reporte_excel = generar_reporte_excel()
            st.download_button("📥 Descargar Reporte Excel (.xlsx)",
                               data=reporte_excel,
                               file_name=f"reporte_{now_ar().strftime('%Y%m')}.xlsx")
        with rm2:
            if PDF_AVAILABLE:
                pdf_bytes = generar_reporte_pdf()
                if pdf_bytes:
                    st.download_button("📥 Descargar Reporte PDF",
                                       data=pdf_bytes,
                                       file_name=f"reporte_{now_ar().strftime('%Y%m')}.pdf",
                                       mime="application/pdf")
            else:
                st.warning("PDF no disponible. Instalar: `pip install reportlab`")

        # Email
        st.markdown("---")
        st.write("### 📧 Enviar Alerta por Email")
        email_dest_show = obtener_metadata("email_dest") or "(no configurado)"
        st.caption(f"Destinatario configurado: **{email_dest_show}**")
        stk_bajo = obtener_stock_full()
        pend_30  = 0
        if not stk_bajo.empty:
            U_em  = st.session_state.umbral_alerta
            stk_bajo = stk_bajo[stk_bajo["Stock Actual"] < U_em]
            ent_em = obtener_entregas()
            if not ent_em.empty:
                ent_em["dp"] = ent_em["dia_recibido"].apply(dias_desde)
                pend_30 = len(ent_em[(ent_em["pendiente"] > 0) & (ent_em["dp"] > 30)])
        if st.button("📧 Enviar Email de Alerta"):
            ok_em, msg_em = enviar_email_alerta(stk_bajo, pend_30)
            st.success(msg_em) if ok_em else st.error(msg_em)

    # ── Stock Inmovilizado ────────────────────────────────────────────────────
    with r_tab6:
        st.write("### ⏸️ Stock Inmovilizado")
        st.caption("Productos sin ningún movimiento de salida en los últimos N días. Stock que no rota y ocupa espacio o genera costo financiero.")
        _dias_inm = st.slider("Días sin movimiento", min_value=30, max_value=365, value=90, step=15,
                               help="Período de análisis: si un producto no tuvo salidas en estos días, se considera inmovilizado.")
        _hist_inm = obtener_historial_movimientos()
        _stk_inm  = obtener_stock_full()
        if _hist_inm.empty or _stk_inm.empty:
            st.info("Sin datos suficientes para el análisis.")
        else:
            def _parse_dt_inm(s):
                try: return datetime.strptime(str(s)[:10], "%d/%m/%Y")
                except: return None
            _hist_sal = _hist_inm[(_hist_inm["Tipo"] == "Salida") & (_hist_inm["Anulado"] == 0)].copy()
            _hist_sal["_dt"] = pd.to_datetime(_hist_sal["Fecha"], dayfirst=True, errors="coerce")
            _hist_sal = _hist_sal.dropna(subset=["_dt"])
            _corte = now_ar() - timedelta(days=_dias_inm)
            _recientes = set(
                _hist_sal[_hist_sal["_dt"] >= _corte]["Producto"].unique()
            )
            _todos_prods = set(_stk_inm["Producto"].unique())
            _inmovilizados = _todos_prods - _recientes
            _stk_inm_f = _stk_inm[_stk_inm["Producto"].isin(_inmovilizados)].copy()
            _stk_inm_f = _stk_inm_f.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()

            # Última salida por producto
            _ult_sal = (
                _hist_sal.groupby("Producto")["_dt"].max().reset_index()
                .rename(columns={"_dt":"Última Salida"})
            )
            _ult_sal["Última Salida"] = _ult_sal["Última Salida"].apply(
                lambda d: d.strftime("%d/%m/%Y") if d else "Sin salidas"
            )
            _stk_inm_f = _stk_inm_f.merge(_ult_sal, on="Producto", how="left")
            _stk_inm_f["Última Salida"] = _stk_inm_f["Última Salida"].fillna("Sin salidas")

            _in1, _in2, _in3 = st.columns(3)
            _in1.metric("Productos inmovilizados", len(_stk_inm_f))
            _in2.metric("% del catálogo",
                        f"{len(_stk_inm_f)/max(1,len(_todos_prods))*100:.1f}%")
            _in3.metric("Stock total inmovilizado",
                        f"{_stk_inm_f['Stock Actual'].sum():,.0f}")

            if not _stk_inm_f.empty:
                fig_inm = px.bar(
                    _stk_inm_f.sort_values("Stock Actual", ascending=False).head(20),
                    x="Producto", y="Stock Actual",
                    title=f"Top 20 — Productos sin salidas en {_dias_inm} días",
                    color="Stock Actual",
                    color_continuous_scale=["#28a745","#ffc107","#dc3545"],
                    labels={"Stock Actual":"Stock"}
                )
                fig_inm.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0),
                                       xaxis_tickangle=-40, showlegend=False)
                st.plotly_chart(fig_inm, use_container_width=True)
                st.dataframe(
                    _stk_inm_f.sort_values("Stock Actual", ascending=False)
                    .rename(columns={"Stock Actual":"Stock"}),
                    use_container_width=True, hide_index=True
                )
                st.download_button("📥 Exportar Inmovilizado (.xlsx)",
                                   data=to_excel_bytes(_stk_inm_f, "Inmovilizado"),
                                   file_name=f"inmovilizado_{now_ar().strftime('%Y%m%d')}.xlsx")
            else:
                st.success(f"✅ Todos los productos tuvieron movimientos en los últimos {_dias_inm} días.")

    # ── Eficiencia de Entregas ────────────────────────────────────────────────
    with r_tab7:
        st.write("### ⚡ Eficiencia de Entregas")
        st.caption("Tiempo promedio entre la fecha de recepción del pedido y la confirmación de entrega, por vendedor y producto.")
        _ent_ef = obtener_entregas()
        if _ent_ef.empty:
            st.info("Sin datos de entregas.")
        else:
            _ent_conf = _ent_ef[_ent_ef.get("confirmada", pd.Series(0, index=_ent_ef.index)).fillna(0) == 1].copy() \
                        if "confirmada" in _ent_ef.columns else pd.DataFrame()

            # Global metrics
            _ef1, _ef2, _ef3, _ef4 = st.columns(4)
            _total_pend  = len(_ent_ef[_ent_ef["pendiente"] > 0])
            _prom_dias_g = _ent_ef["dia_recibido"].apply(dias_desde).mean() if "dia_recibido" in _ent_ef.columns else 0
            _ef1.metric("Registros activos", len(_ent_ef))
            _ef2.metric("Pendientes de entrega", _total_pend)
            _ef3.metric("Días prom. en espera", f"{_prom_dias_g:.1f}")
            _ef4.metric("Confirmadas",
                        len(_ent_conf) if not _ent_conf.empty else "—")

            st.markdown("---")
            # Tiempo en cola por vendedor
            if "vendedor" in _ent_ef.columns and "dia_recibido" in _ent_ef.columns:
                _ent_ef["dias_espera"] = _ent_ef["dia_recibido"].apply(dias_desde)
                _id_col_ef = "rto" if "rto" in _ent_ef.columns else "pendiente"
                _by_vend = (_ent_ef[_ent_ef["pendiente"] > 0]
                            .groupby("vendedor")
                            .agg(Pedidos=(_id_col_ef,"nunique"),
                                 Volumen=("pendiente","sum"),
                                 DiasPromedio=("dias_espera","mean"))
                            .reset_index().sort_values("DiasPromedio", ascending=False))
                if not _by_vend.empty:
                    st.write("#### Por Vendedor")
                    fig_vend_ef = px.bar(
                        _by_vend, x="vendedor", y="DiasPromedio",
                        color="DiasPromedio",
                        color_continuous_scale=["#28a745","#ffc107","#dc3545"],
                        labels={"DiasPromedio":"Días promedio","vendedor":"Vendedor"},
                        title="Días promedio en cola por vendedor"
                    )
                    fig_vend_ef.update_layout(height=320, margin=dict(l=0,r=0,t=40,b=0), showlegend=False)
                    st.plotly_chart(fig_vend_ef, use_container_width=True)
                    st.dataframe(
                        _by_vend.rename(columns={"vendedor":"Vendedor","DiasPromedio":"Días Prom."}),
                        use_container_width=True, hide_index=True
                    )

            # Por producto
            if "producto" in _ent_ef.columns and "dia_recibido" in _ent_ef.columns:
                _by_prod_ef = (_ent_ef[_ent_ef["pendiente"] > 0]
                               .groupby("producto")
                               .agg(Pedidos=(_id_col_ef,"nunique"),
                                    Volumen=("pendiente","sum"),
                                    DiasPromedio=("dias_espera","mean"))
                               .reset_index().sort_values("Volumen", ascending=False).head(15))
                if not _by_prod_ef.empty:
                    st.write("#### Por Producto (top 15 por volumen pendiente)")
                    st.dataframe(
                        _by_prod_ef.rename(columns={"producto":"Producto","DiasPromedio":"Días Prom."}),
                        use_container_width=True, hide_index=True
                    )
                    st.download_button("📥 Exportar eficiencia (.xlsx)",
                                       data=to_excel_bytes(_by_prod_ef, "Eficiencia"),
                                       file_name=f"eficiencia_{now_ar().strftime('%Y%m%d')}.xlsx")

    # ── Ranking de Clientes ───────────────────────────────────────────────────
    with r_tab8:
        st.write("### 🏆 Ranking de Clientes")
        st.caption("Clientes ordenados por volumen total pedido, cantidad de remitos y balance pendiente.")
        _ent_rk = obtener_entregas()
        if _ent_rk.empty:
            st.info("Sin datos de entregas.")
        else:
            # Columnas presentes en el DataFrame
            _agg_rk = {"Pendiente": ("pendiente", "sum")}
            if "rto"      in _ent_rk.columns: _agg_rk["Remitos"]  = ("rto",      "nunique")
            if "cantidad" in _ent_rk.columns: _agg_rk["Vol. Total"] = ("cantidad", "sum")
            if "producto" in _ent_rk.columns: _agg_rk["Productos"] = ("producto", "nunique")
            _rk = (_ent_rk.groupby("cliente")
                   .agg(**_agg_rk)
                   .reset_index()
                   .rename(columns={"cliente": "Cliente"})
                   .sort_values("Pendiente", ascending=False)
                   .reset_index(drop=True))
            _rk.index = _rk.index + 1  # ranking 1-based

            _rk_top = _rk.head(5)
            st.markdown("**Top 5 clientes por pendiente**")
            _rc = st.columns(min(5, len(_rk_top)))
            for _ci, _row in enumerate(_rk_top.itertuples()):
                _val_lbl = f"{_row.Pendiente:,.0f}"
                _sub_lbl = f"{_row.Remitos} remitos" if hasattr(_row, "Remitos") else ""
                _rc[_ci].metric(f"#{_ci+1} {str(_row.Cliente)[:15]}", _val_lbl, _sub_lbl)

            st.markdown("---")
            _n_rk   = st.slider("Mostrar top N clientes", 10, 100, 25, key="rk_n")
            _y_col  = "Vol. Total" if "Vol. Total" in _rk.columns else "Pendiente"
            fig_rk  = px.bar(
                _rk.head(_n_rk),
                x="Cliente", y=_y_col,
                color="Pendiente",
                color_continuous_scale=["#3D4E6B","#F5A800","#dc3545"],
                title=f"Top {_n_rk} clientes"
            )
            fig_rk.update_layout(height=380, margin=dict(l=0,r=0,t=40,b=0), xaxis_tickangle=-40)
            st.plotly_chart(fig_rk, use_container_width=True)
            st.dataframe(_rk.head(_n_rk), use_container_width=True)
            st.download_button("📥 Exportar ranking (.xlsx)",
                               data=to_excel_bytes(_rk, "Ranking_Clientes"),
                               file_name=f"ranking_{now_ar().strftime('%Y%m%d')}.xlsx")

    # ── Proyección de Quiebre de Stock ────────────────────────────────────────
    with r_tab9:
        st.write("### 📉 Proyección de Quiebre de Stock")
        st.caption("Estima cuántos días quedan de stock por producto según el ritmo de salidas de los últimos 30 días.")
        _hist_qb = obtener_historial_movimientos()
        _stk_qb  = obtener_stock_full()
        if _hist_qb.empty or _stk_qb.empty:
            st.info("Sin datos suficientes para calcular proyección.")
        else:
            _hoy_qb = now_ar()
            def _parse_fecha_qb(s):
                try:
                    return datetime.strptime(str(s).strip()[:16], "%d/%m/%Y %H:%M")
                except Exception:
                    try: return datetime.strptime(str(s).strip()[:10], "%d/%m/%Y")
                    except: return None

            _hist_qb["_dt"] = _hist_qb["Fecha"].apply(_parse_fecha_qb)
            _desde30 = _hoy_qb - timedelta(days=30)
            _sal30 = _hist_qb[
                (_hist_qb["Tipo"] == "Salida") &
                (_hist_qb["Anulado"] == 0) &
                (_hist_qb["_dt"].notna()) &
                (_hist_qb["_dt"] >= _desde30)
            ].groupby("Producto")["Cantidad"].sum().reset_index()
            _sal30.columns = ["Producto", "Salidas_30d"]
            _sal30["Tasa_Diaria"] = (_sal30["Salidas_30d"] / 30).round(3)

            _stk_tot = _stk_qb.groupby(["Producto","Unidad"])["Stock Actual"].sum().reset_index()
            _df_qb = _stk_tot.merge(_sal30, on="Producto", how="left").fillna(0)
            _df_qb["Días_Quiebre"] = _df_qb.apply(
                lambda r: round(r["Stock Actual"] / r["Tasa_Diaria"]) if r["Tasa_Diaria"] > 0 else None, axis=1
            )

            def _sem_qb(d):
                if d is None: return "⚪ Sin movimiento"
                if d < 15:    return "🔴 Crítico (<15d)"
                if d < 30:    return "🟡 Atención (15-30d)"
                return "🟢 OK (>30d)"

            _df_qb["Estado"] = _df_qb["Días_Quiebre"].apply(_sem_qb)
            _df_qb = _df_qb[_df_qb["Salidas_30d"] > 0].sort_values(
                "Días_Quiebre", ascending=True, na_position="last"
            )

            _qb1, _qb2, _qb3 = st.columns(3)
            _qb1.metric("🔴 Críticos (<15d)",    int((_df_qb["Estado"]=="🔴 Crítico (<15d)").sum()))
            _qb2.metric("🟡 Atención (15-30d)",  int((_df_qb["Estado"]=="🟡 Atención (15-30d)").sum()))
            _qb3.metric("🟢 OK",                 int((_df_qb["Estado"]=="🟢 OK (>30d)").sum()))

            st.dataframe(
                _df_qb[["Estado","Producto","Unidad","Stock Actual","Tasa_Diaria","Días_Quiebre"]]
                .rename(columns={"Stock Actual":"Stock","Tasa_Diaria":"Sal/día","Días_Quiebre":"Días al quiebre"}),
                use_container_width=True, hide_index=True
            )
            st.download_button("📥 Exportar proyección (.xlsx)",
                               data=to_excel_bytes(_df_qb, "Proyeccion_Quiebre"),
                               file_name=f"proyeccion_quiebre_{now_ar().strftime('%Y%m%d')}.xlsx")

    # ── Clientes Sin Actividad ────────────────────────────────────────────────
    with r_tab10:
        st.write("### 😴 Clientes Sin Actividad")
        st.caption(
            "Clientes con historial en La Clementina (LA CLEMENTINA S.A) "
            "que NO tienen pedidos en la campaña actual (MACROGEST)."
        )
        _ent_all_cs = obtener_entregas()
        if _ent_all_cs.empty:
            st.info("Sin datos de entregas.")
        else:
            _cli_hist = set(
                _ent_all_cs[_ent_all_cs["hoja"]=="LA CLEMENTINA S.A"]["cliente"].dropna().unique()
            )
            _cli_mg   = set(
                _ent_all_cs[_ent_all_cs["hoja"]=="MACROGEST"]["cliente"].dropna().unique()
            )
            _cli_sin  = _cli_hist - _cli_mg

            if not _cli_sin:
                st.success("Todos los clientes históricos tienen al menos un pedido en MacroGest.")
            else:
                _df_hist_lc = _ent_all_cs[
                    (_ent_all_cs["hoja"]=="LA CLEMENTINA S.A") &
                    (_ent_all_cs["cliente"].isin(_cli_sin))
                ]
                _agg_cs = _df_hist_lc.groupby("cliente").agg(
                    Ultima_Compra=("dia_recibido", "max"),
                    Total_Comprado=("cantidad_comprada", "sum"),
                    Registros=("id_entrega", "count"),
                ).reset_index().rename(columns={
                    "cliente":"Cliente",
                    "Ultima_Compra":"Última Compra",
                    "Total_Comprado":"Total Comprado",
                }).sort_values("Última Compra", ascending=False)

                st.metric("Clientes sin actividad en campaña actual", len(_agg_cs))
                st.dataframe(_agg_cs, use_container_width=True, hide_index=True)
                st.download_button(
                    "📥 Exportar clientes sin actividad (.xlsx)",
                    data=to_excel_bytes(_agg_cs, "Clientes_Sin_Actividad"),
                    file_name=f"clientes_sin_actividad_{now_ar().strftime('%Y%m%d')}.xlsx"
                )

    # ══════════════════════════════════════════════════════════════════════════
    # R_TAB 11 — PREDICCIÓN DE DEMANDA
    # ══════════════════════════════════════════════════════════════════════════
    with r_tab11:
        st.write("### 🔮 Predicción de Demanda")
        st.caption("Estimación del volumen de ventas del próximo mes basada en el historial de movimientos.")

        _hist_pred = obtener_historial_movimientos()
        if _hist_pred.empty:
            st.info("Sin historial de movimientos para calcular predicciones.")
        else:
            _hp = _hist_pred[_hist_pred["Anulado"] == 0].copy()
            _hp["_fecha"] = pd.to_datetime(_hp["Fecha"], dayfirst=True, errors="coerce")
            _hp["_mes"]   = _hp["_fecha"].dt.to_period("M").astype(str)
            _hp_sal = _hp[_hp["Tipo"] == "Salida"].dropna(subset=["_mes"])

            _prod_pred = st.selectbox("Producto a predecir",
                                      ["Todos"] + sorted(_hp_sal["Producto"].dropna().unique().tolist()),
                                      key="pred_prod")
            if _prod_pred != "Todos":
                _hp_sal = _hp_sal[_hp_sal["Producto"] == _prod_pred]

            _sal_mes = (_hp_sal.groupby("_mes")["Cantidad"].sum()
                        .reset_index().sort_values("_mes"))
            _sal_mes.columns = ["Mes", "Salidas"]

            if len(_sal_mes) < 2:
                st.warning("Se necesitan al menos 2 meses de historial para predecir.")
            else:
                # Promedio móvil 3 meses como predicción simple
                _sal_mes["Promedio 3M"] = _sal_mes["Salidas"].rolling(3, min_periods=1).mean().round(0)
                _pred_val = _sal_mes["Promedio 3M"].iloc[-1]
                _prev_val = _sal_mes["Salidas"].iloc[-1]
                _var_pct  = (_pred_val - _prev_val) / _prev_val * 100 if _prev_val > 0 else 0

                _pc1, _pc2, _pc3 = st.columns(3)
                _pc1.metric("Último mes real",    f"{_prev_val:,.0f} uds")
                _pc2.metric("Predicción próx. mes", f"{_pred_val:,.0f} uds",
                            delta=f"{_var_pct:+.1f}%",
                            delta_color="normal")
                _pc3.metric("Promedio histórico", f"{_sal_mes['Salidas'].mean():,.0f} uds")

                # Gráfico con predicción
                _fig_pred = go.Figure()
                _fig_pred.add_trace(go.Bar(
                    x=_sal_mes["Mes"], y=_sal_mes["Salidas"],
                    name="Salidas reales", marker_color=_LC_NAVY
                ))
                _fig_pred.add_trace(go.Scatter(
                    x=_sal_mes["Mes"], y=_sal_mes["Promedio 3M"],
                    name="Promedio móvil 3M", mode="lines+markers",
                    line=dict(color=_LC_YELLOW, width=2, dash="dash")
                ))
                # Punto de predicción
                _mes_pred = (pd.Period(_sal_mes["Mes"].iloc[-1], "M") + 1).strftime("%Y-%m")
                _fig_pred.add_trace(go.Scatter(
                    x=[_mes_pred], y=[_pred_val],
                    name="Predicción", mode="markers",
                    marker=dict(color="#68d391", size=14, symbol="star")
                ))
                _fig_pred.update_layout(
                    title=f"Historial + Predicción — {'Todos' if _prod_pred=='Todos' else _prod_pred}",
                    height=380, margin=dict(l=10,r=10,t=40,b=10),
                    legend=dict(orientation="h", y=-0.2),
                    paper_bgcolor="rgba(0,0,0,0)", font_color="#FAFAFA",
                    plot_bgcolor="rgba(0,0,0,0)"
                )
                st.plotly_chart(_fig_pred, use_container_width=True)

                # Tabla de predicciones para todos los productos
                st.markdown("#### 📋 Predicción por producto")
                _all_pred = []
                for _pp in _hp[_hp["Tipo"]=="Salida"]["Producto"].dropna().unique():
                    _pp_mes = (_hp[(_hp["Tipo"]=="Salida") & (_hp["Producto"]==_pp)]
                               .groupby("_mes")["Cantidad"].sum())
                    if len(_pp_mes) >= 2:
                        _pp_pred  = round(_pp_mes.rolling(3, min_periods=1).mean().iloc[-1], 0)
                        _pp_real  = _pp_mes.iloc[-1]
                        _pp_var   = round((_pp_pred - _pp_real) / _pp_real * 100, 1) if _pp_real > 0 else 0
                        _all_pred.append({
                            "Producto": _pp,
                            "Último mes": int(_pp_real),
                            "Predicción": int(_pp_pred),
                            "Variación %": f"{_pp_var:+.1f}%",
                            "Tendencia": "📈 Sube" if _pp_var > 5 else ("📉 Baja" if _pp_var < -5 else "➡️ Estable")
                        })
                if _all_pred:
                    _df_pred_tbl = pd.DataFrame(_all_pred).sort_values("Predicción", ascending=False)
                    st.dataframe(_df_pred_tbl, use_container_width=True, hide_index=True)
                    st.download_button("📥 Exportar predicciones",
                                       data=to_excel_bytes(_df_pred_tbl, "Prediccion"),
                                       file_name=f"prediccion_demanda_{now_ar().strftime('%Y%m%d')}.xlsx",
                                       key="dl_pred")

    # ══════════════════════════════════════════════════════════════════════════
    # R_TAB 12 — CLIENTES MÁS RENTABLES
    # ══════════════════════════════════════════════════════════════════════════
    with r_tab12:
        st.write("### 💰 Clientes más Rentables")
        st.caption("Ranking de clientes por importe total comprado en la campaña actual.")

        _df_vd_rent = obtener_ventas_detalle()
        if _df_vd_rent.empty:
            st.info("Sin datos de ventas. Importá desde Plan Comercial → Cartera de Clientes.")
        else:
            _camp_opts = sorted(_df_vd_rent["campana"].dropna().unique().tolist(), reverse=True)
            _camp_sel  = st.selectbox("Campaña", _camp_opts, key="rent_camp")
            _df_rent   = _df_vd_rent[_df_vd_rent["campana"] == _camp_sel].copy()

            _rank_rent = (_df_rent.groupby("cliente").agg(
                Importe_Total=("importe_total", "sum"),
                Cantidad_Total=("cantidad",     "sum"),
                Productos=("descripcion",       "nunique"),
                Pedidos=("numero_pedido",       "nunique"),
                Entregado=("entregada",         "sum"),
            ).reset_index()
            .rename(columns={"cliente":"Cliente"})
            .sort_values("Importe_Total", ascending=False))

            _rank_rent["% Entregado"] = (
                _rank_rent["Entregado"] / _rank_rent["Cantidad_Total"].replace(0,1) * 100
            ).round(1).astype(str) + "%"
            _rank_rent["Importe USD"] = _rank_rent["Importe_Total"].apply(lambda x: f"USD {x:,.0f}")
            _rank_rent["#"] = range(1, len(_rank_rent)+1)

            # KPIs top
            _rk1, _rk2, _rk3, _rk4 = st.columns(4)
            _rk1.metric("Total clientes",   len(_rank_rent))
            _rk2.metric("Facturación total", f"USD {_rank_rent['Importe_Total'].sum():,.0f}")
            _rk3.metric("Top cliente",       _rank_rent["Cliente"].iloc[0] if not _rank_rent.empty else "-")
            _rk4.metric("Ticket promedio",   f"USD {_rank_rent['Importe_Total'].mean():,.0f}")

            # Gráfico top 15
            _fig_rent = px.bar(
                _rank_rent.head(15),
                x="Importe_Total", y="Cliente", orientation="h",
                color="Importe_Total",
                color_continuous_scale=[_LC_NAVY, _LC_YELLOW],
                text="Importe USD",
                title=f"Top 15 Clientes por Importe — Campaña {_camp_sel}"
            )
            _fig_rent.update_traces(textposition="outside")
            _fig_rent.update_layout(
                yaxis={"categoryorder":"total ascending"},
                height=480, margin=dict(l=10,r=10,t=40,b=10),
                coloraxis_showscale=False,
                paper_bgcolor="rgba(0,0,0,0)", font_color="#FAFAFA",
                plot_bgcolor="rgba(0,0,0,0)"
            )
            st.plotly_chart(_fig_rent, use_container_width=True)

            # Pareto — cuántos clientes concentran el 80% de la facturación
            _rank_rent["Acum %"] = (_rank_rent["Importe_Total"].cumsum() /
                                     _rank_rent["Importe_Total"].sum() * 100).round(1)
            _pareto80 = len(_rank_rent[_rank_rent["Acum %"] <= 80])
            st.info(f"📊 **Ley de Pareto:** {_pareto80} clientes concentran el 80% de la facturación ({_pareto80}/{len(_rank_rent)} = {_pareto80/len(_rank_rent)*100:.0f}% de la cartera)")

            st.dataframe(
                _rank_rent[["#","Cliente","Importe USD","Cantidad_Total","Productos","% Entregado","Acum %"]],
                use_container_width=True, hide_index=True
            )
            st.download_button("📥 Exportar ranking",
                               data=to_excel_bytes(_rank_rent, "Ranking_Clientes"),
                               file_name=f"ranking_clientes_{_camp_sel}_{now_ar().strftime('%Y%m%d')}.xlsx",
                               key="dl_rank_rent")

    # ══════════════════════════════════════════════════════════════════════════
    # R_TAB 13 — PRODUCTO POR ZONA
    # ══════════════════════════════════════════════════════════════════════════
    with r_tab13:
        st.write("### 🗺️ Producto más vendido por Zona")
        st.caption("Cruce entre localidad del cliente y productos comprados. Identifica qué se vende más en cada zona.")

        _df_vd_zona = obtener_ventas_detalle()
        if _df_vd_zona.empty:
            st.info("Sin datos de ventas. Importá desde Plan Comercial → Cartera de Clientes.")
        else:
            _camp_zona = st.selectbox("Campaña", sorted(_df_vd_zona["campana"].dropna().unique(), reverse=True),
                                      key="zona_camp")
            _df_zona = _df_vd_zona[(_df_vd_zona["campana"] == _camp_zona) &
                                    (_df_vd_zona["localidad"].notna()) &
                                    (_df_vd_zona["localidad"] != "")].copy()

            if _df_zona.empty:
                st.warning("Sin datos de localidad en esta campaña. Verificá que el campo Localidad esté cargado al importar.")
            else:
                _zc1, _zc2 = st.columns(2)
                with _zc1:
                    _zona_sel = st.selectbox("Filtrar por localidad",
                                             ["Todas"] + sorted(_df_zona["localidad"].unique().tolist()),
                                             key="zona_loc")
                with _zc2:
                    _top_n_zona = st.slider("Top N productos", 5, 20, 10, key="zona_topn")

                _df_zona_f = _df_zona if _zona_sel == "Todas" else _df_zona[_df_zona["localidad"] == _zona_sel]

                # Heatmap zona × producto
                _pivot = (_df_zona_f.groupby(["localidad","descripcion"])["cantidad"]
                          .sum().reset_index())
                _top_prods_zona = (_pivot.groupby("descripcion")["cantidad"].sum()
                                   .nlargest(_top_n_zona).index.tolist())
                _pivot_top = _pivot[_pivot["descripcion"].isin(_top_prods_zona)]
                _heat_df   = _pivot_top.pivot_table(index="localidad", columns="descripcion",
                                                     values="cantidad", aggfunc="sum", fill_value=0)

                if not _heat_df.empty:
                    _fig_heat = px.imshow(
                        _heat_df,
                        color_continuous_scale=["#0E1117", _LC_NAVY, _LC_YELLOW],
                        title=f"Volumen por Zona × Producto — Top {_top_n_zona}",
                        aspect="auto",
                        text_auto=".0f"
                    )
                    _fig_heat.update_layout(
                        height=max(350, len(_heat_df) * 30),
                        margin=dict(l=10,r=10,t=40,b=10),
                        paper_bgcolor="rgba(0,0,0,0)", font_color="#FAFAFA",
                        coloraxis_colorbar=dict(title="Unidades")
                    )
                    st.plotly_chart(_fig_heat, use_container_width=True)

                # Ranking por localidad
                st.markdown("#### 🏆 Producto líder por localidad")
                _lider_zona = (_df_zona_f.groupby(["localidad","descripcion"])["cantidad"]
                               .sum().reset_index()
                               .sort_values("cantidad", ascending=False)
                               .groupby("localidad").first()
                               .reset_index()
                               .rename(columns={"descripcion":"Producto líder","cantidad":"Unidades"})
                               .sort_values("Unidades", ascending=False))
                st.dataframe(_lider_zona, use_container_width=True, hide_index=True)

                # Gráfico barras apiladas top zonas
                _top_zonas = (_df_zona_f.groupby("localidad")["cantidad"].sum()
                              .nlargest(12).index.tolist())
                _df_stack = (_df_zona_f[_df_zona_f["localidad"].isin(_top_zonas) &
                                        _df_zona_f["descripcion"].isin(_top_prods_zona)]
                             .groupby(["localidad","descripcion"])["cantidad"].sum().reset_index())
                if not _df_stack.empty:
                    _fig_stack = px.bar(
                        _df_stack, x="localidad", y="cantidad", color="descripcion",
                        title="Top 12 Zonas — Composición por Producto",
                        labels={"cantidad":"Unidades","localidad":"Localidad","descripcion":"Producto"},
                        barmode="stack"
                    )
                    _fig_stack.update_layout(
                        height=420, margin=dict(l=10,r=10,t=40,b=10),
                        legend=dict(orientation="h", y=-0.3),
                        paper_bgcolor="rgba(0,0,0,0)", font_color="#FAFAFA",
                        plot_bgcolor="rgba(0,0,0,0)"
                    )
                    st.plotly_chart(_fig_stack, use_container_width=True)

                st.download_button("📥 Exportar datos por zona",
                                   data=to_excel_bytes(_pivot_top, "Producto_Zona"),
                                   file_name=f"producto_zona_{_camp_zona}_{now_ar().strftime('%Y%m%d')}.xlsx",
                                   key="dl_zona")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 9 — CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════════════════════════

with tab8:
    if _tab_abierta(tab8): _render_tab8()

@st.fragment
def _render_tab9():
    st.subheader("⚙️ Configuración")
    cfg1, cfg2, cfg3, cfg4 = st.tabs([
        "📥 Importación / Exportación", "🔧 Parámetros & Sistema",
        "⚙️ Config JSON", "📋 Changelog"
    ])

    # ── Importación / Exportación ─────────────────────────────────────────────
    with cfg1:
        # Importación completa
        with st.expander("📥 Importar Stock desde MacroGest (reemplaza todo)", expanded=True):
            st.info("CSV/Excel con columnas: `codigo`, `descripcion_1`, `unidad_medida`, `deposito`, `lote`, `stock_actual`")
            arch_s = st.file_uploader("Archivo de stock", type=["csv","xlsx","xls"], key="up_stock")
            if arch_s:
                # ── Preview de columnas ───────────────────────────────────────
                try:
                    _df_prev = pd.read_csv(arch_s) if arch_s.name.endswith(".csv") else pd.read_excel(arch_s)
                    arch_s.seek(0)
                    st.caption(f"📋 Columnas detectadas: `{'`, `'.join(str(c) for c in _df_prev.columns)}`  |  {len(_df_prev)} filas")
                except Exception:
                    pass
            if arch_s:
                # Verificar duplicado por hash del archivo
                _file_bytes = arch_s.read(); arch_s.seek(0)
                _file_hash  = hashlib.sha1(_file_bytes).hexdigest()[:12]
                _hash_prev  = obtener_metadata("ultimo_hash_stock")
                if _hash_prev == _file_hash:
                    st.warning(f"⚠️ Este archivo ya fue importado anteriormente (hash: `{_file_hash}`). "
                               "Podés igualmente importarlo de nuevo si querés actualizar.")
            if arch_s and st.button("🚀 IMPORTAR STOCK COMPLETO", type="primary", key="btn_imp_stock"):
                import traceback as _tb
                _prog = st.progress(0, "Leyendo archivo...")
                try:
                    arch_s.seek(0)
                    df_s = pd.read_csv(arch_s) if arch_s.name.endswith(".csv") else pd.read_excel(arch_s)
                    _prog.progress(15, f"Archivo leído: {len(df_s)} filas")
                    # Normalizar columnas
                    df_s.columns = [str(c).strip().lower().replace(" ","_").replace(".","") for c in df_s.columns]
                    _COL_MAP = {
                        "descripcion":      "descripcion_1",
                        "descripcion1":     "descripcion_1",
                        "desc":             "descripcion_1",
                        "nombre":           "descripcion_1",
                        "articulo":         "descripcion_1",
                        "unidad":           "unidad_medida",
                        "um":               "unidad_medida",
                        "u_medida":         "unidad_medida",
                        "stock":            "stock_actual",
                        "saldo":            "stock_actual",
                        "existencia":       "stock_actual",
                        "deposito_nombre":  "deposito",
                        "dep":              "deposito",
                        "almacen":          "deposito",
                    }
                    df_s.rename(columns={k: v for k, v in _COL_MAP.items() if k in df_s.columns}, inplace=True)
                    if "descripcion_1" not in df_s.columns:
                        raise ValueError(f"Columna de producto no encontrada. Disponibles: {list(df_s.columns)}")
                    # Filtrar filas válidas
                    df_s["_nom"] = df_s["descripcion_1"].apply(safe_str)
                    df_validas = df_s[df_s["_nom"] != ""].copy()
                    _prog.progress(25, f"{len(df_validas)} filas válidas de {len(df_s)}")
                    if df_validas.empty:
                        raise ValueError("No hay filas con producto válido en el archivo.")
                    _prog.progress(30, "Limpiando datos anteriores...")
                    borrar_solo_importacion()
                    conn = conectar_db()
                    _total = len(df_validas)
                    _ts = now_ar().strftime("%d/%m/%Y %H:%M")
                    _usu = usuario_actual()

                    # ── Paso 1: preparar filas ─────────────────────────────────
                    _prog.progress(35, f"Preparando {_total} filas...")
                    filas_raw = []
                    for _, row in df_validas.iterrows():
                        filas_raw.append({
                            "nom": row["_nom"],
                            "cod": safe_str(row.get("codigo","")),
                            "uni": safe_str(row.get("unidad_medida","U")) or "U",
                            "dep": safe_str(row.get("deposito","0")) or "0",
                            "lot": safe_str(row.get("lote","S/L")) or "S/L",
                            "stk": safe_float(row.get("stock_actual", 0.0)),
                        })

                    # ── Paso 2: insertar productos únicos en batch ─────────────────────────────
                    _prog.progress(45, "Insertando productos (batch)...")
                    productos_uniq = {r["nom"]: r for r in filas_raw}
                    prod_batch = [(p["nom"], p["uni"], p["cod"]) for p in productos_uniq.values()]
                    _assert_pg(conn)
                    if conn._pg:
                        from psycopg2.extras import execute_values as _ev
                        _rc = conn._raw.cursor()
                        _ev(_rc,
                            "INSERT INTO productos (nombre,unidad,codigo) VALUES %s ON CONFLICT (nombre) DO NOTHING",
                            prod_batch)
                    else:
                        conn.cursor().executemany(
                            "INSERT OR IGNORE INTO productos (nombre,unidad,codigo) VALUES (?,?,?)",
                            prod_batch
                        )
                    conn.commit()
                    pa = len(prod_batch)

                    # ── Paso 3: cargar mapa nombre → id_producto ───────────────────────────────
                    _prog.progress(60, "Mapeando IDs de productos...")
                    noms_sql = ",".join(["?" if not IS_POSTGRES else "%s"] * len(productos_uniq))
                    id_map_rows = conn.execute(
                        f"SELECT id_producto, nombre FROM productos WHERE nombre IN ({noms_sql})",
                        list(productos_uniq.keys())
                    ).fetchall()
                    id_map = {r[1]: r[0] for r in id_map_rows}

                    # ── Paso 4: insertar movimientos en batch ──────────────────────────────────
                    _prog.progress(70, "Insertando movimientos (batch)...")
                    mov_batch = []
                    for r in filas_raw:
                        pid = id_map.get(r["nom"])
                        if pid is None:
                            continue
                        mov_batch.append((
                            _ts, "Entrada", pid,
                            r["stk"], r["lot"], "Saldo Inicial",
                            r["dep"], "excel", _usu
                        ))
                    if conn._pg:
                        from psycopg2.extras import execute_values as _ev
                        _rc2 = conn._raw.cursor()
                        _ev(_rc2,
                            """INSERT INTO movimientos
                               (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                referencia,deposito,origen,usuario)
                               VALUES %s""",
                            mov_batch)
                    else:
                        conn.cursor().executemany(
                            """INSERT INTO movimientos
                               (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                referencia,deposito,origen,usuario)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            mov_batch
                        )
                    conn.commit()
                    mo = len(mov_batch)
                    conn.close()
                    _prog.progress(100, "¡Listo!")
                    guardar_metadata("ultima_importacion", now_ar().strftime("%d/%m/%Y %H:%M"))
                    guardar_metadata("ultimo_hash_stock", _file_hash)
                    registrar_importacion_log("Stock Completo", arch_s.name, mo, _file_hash)
                    limpiar_cache()
                    st.session_state["stock_imp_ok"] = (
                        f"✅ Stock importado: {pa} productos nuevos, {mo} líneas "
                        f"(de {_total} filas válidas)."
                    )
                    st.rerun(scope="app")
                except Exception as ex:
                    _prog.empty()
                    st.error(f"❌ Error durante la importación: {ex}")
                    st.code(_tb.format_exc(), language="python")
            # Mensaje persistente post-rerun
            if st.session_state.get("stock_imp_ok"):
                st.success(st.session_state.pop("stock_imp_ok"))
            # ── Diagnóstico rápido DB ──────────────────────────────────────────
            with st.expander("🔍 Diagnóstico base de datos", expanded=False):
                if st.button("🔄 Verificar estado DB", key="btn_diag"):
                    try:
                        conn_d = conectar_db()
                        n_prod = conn_d.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
                        n_mov  = conn_d.execute("SELECT COUNT(*) FROM movimientos").fetchone()[0]
                        n_exc  = conn_d.execute("SELECT COUNT(*) FROM movimientos WHERE origen='excel'").fetchone()[0]
                        n_ent  = conn_d.execute("SELECT COUNT(*) FROM entregas").fetchone()[0]
                        conn_d.close()
                        st.info(
                            f"**Productos:** {n_prod}  |  "
                            f"**Movimientos totales:** {n_mov}  |  "
                            f"**Movimientos excel:** {n_exc}  |  "
                            f"**Entregas:** {n_ent}"
                        )
                    except Exception as ex:
                        st.error(f"Error al consultar DB: {ex}")

        # ── Importación Lotes + Vencimientos ──────────────────────────────────
        with st.expander("📦 Importar Lotes y Vencimientos (MacroGest)", expanded=False):
            st.info(
                "Subí el archivo de MacroGest con columnas: `codigo`, `descripcion_1`, "
                "`unidad_medida`, `deposito`, `serie` (lote), `antidad` (stock), "
                "`lote_vencimiento`, `lote_fabricacion`. "
                "**Reemplaza todos los lotes activos anteriores.**"
            )
            _df_lv_prev = obtener_lotes_vencimiento()
            if not _df_lv_prev.empty:
                _lv_fecha = (_df_lv_prev['fecha_importacion'].iloc[0]
                             if 'fecha_importacion' in _df_lv_prev.columns and not _df_lv_prev.empty else '—')
                st.caption(f"Actualmente: {len(_df_lv_prev):,} lotes cargados · última importación: {_lv_fecha}")

            arch_lv = st.file_uploader("Archivo de lotes (.xlsx / .xls / .csv)",
                                       type=["xlsx","xls","csv"], key="up_lotes_venc")
            if arch_lv:
                try:
                    _df_lv = (pd.read_excel(arch_lv) if not arch_lv.name.endswith(".csv")
                              else pd.read_csv(arch_lv))
                    arch_lv.seek(0)
                    _lv_col_venc = next((c for c in _df_lv.columns
                                        if "vencimiento" in str(c).lower() and "muestra" not in str(c).lower()), None)
                    _lv_con_v = int(_df_lv[_lv_col_venc].notna().sum()) if _lv_col_venc else 0
                    st.caption(f"📋 {len(_df_lv):,} filas · {_df_lv['descripcion_1'].nunique() if 'descripcion_1' in _df_lv.columns else '?'} productos · "
                               f"{_lv_con_v:,} lotes con fecha de vencimiento")
                    if st.button("🚀 IMPORTAR LOTES", type="primary", key="btn_imp_lotes"):
                        _prog_lv = st.progress(0, "Procesando...")
                        try:
                            arch_lv.seek(0)
                            _df_lv2 = (pd.read_excel(arch_lv) if not arch_lv.name.endswith(".csv")
                                       else pd.read_csv(arch_lv))
                            _prog_lv.progress(30, "Importando lotes...")
                            _tot, _cv = importar_lotes_vencimiento(_df_lv2)
                            _prog_lv.progress(100, "¡Listo!")
                            registrar_importacion_log("Lotes/Vencimientos", arch_lv.name, _tot)
                            limpiar_cache()
                            st.success(f"✅ {_tot:,} lotes importados · {_cv:,} con fecha de vencimiento.")
                            st.rerun(scope="app")
                        except Exception as _ex_lv:
                            _prog_lv.empty()
                            st.error(f"Error: {_ex_lv}")
                except Exception as _ex_prev:
                    st.error(f"No se pudo leer el archivo: {_ex_prev}")

        # Importación incremental
        with st.expander("🔄 Importación Incremental (solo diferencias)"):
            st.info(
                "Calcula la diferencia entre el archivo nuevo y el stock actual, "
                "e inserta **solo los ajustes**. Preserva movimientos manuales."
            )
            arch_inc = st.file_uploader("Archivo MacroGest nuevo", type=["csv","xlsx","xls"], key="up_incr")
            if arch_inc and st.button("🔄 IMPORTAR INCREMENTAL", type="primary"):
                try:
                    df_inc = pd.read_csv(arch_inc) if arch_inc.name.endswith(".csv") else pd.read_excel(arch_inc)
                    df_inc.columns = [str(c).strip().lower().replace(" ","_").replace(".","") for c in df_inc.columns]
                    _COL_MAP_INC = {
                        "descripcion":"descripcion_1","descripcion1":"descripcion_1",
                        "desc":"descripcion_1","nombre":"descripcion_1","articulo":"descripcion_1",
                        "unidad":"unidad_medida","um":"unidad_medida",
                        "stock":"stock_actual","saldo":"stock_actual","existencia":"stock_actual","cantidad":"stock_actual",
                        "dep":"deposito","almacen":"deposito",
                    }
                    df_inc.rename(columns={k: v for k, v in _COL_MAP_INC.items() if k in df_inc.columns}, inplace=True)
                    stk_actual = obtener_stock_full()
                    stk_actual_dict = {} if stk_actual.empty else {
                        (r["Producto"],r["Deposito"]): r["Stock Actual"]
                        for _, r in stk_actual.iterrows()
                    }
                    conn = conectar_db()
                    # Calcular ajustes necesarios
                    ajustes_raw = []
                    for _, row in df_inc.iterrows():
                        nom = safe_str(row.get("descripcion_1",""))
                        if not nom: continue
                        dep = safe_str(row.get("deposito","0"))
                        stk_nuevo = safe_float(row.get("stock_actual",0.0))
                        stk_prev  = stk_actual_dict.get((nom, dep), 0.0)
                        dif_inc   = stk_nuevo - stk_prev
                        if abs(dif_inc) < 0.001: continue
                        ajustes_raw.append({
                            "nom": nom, "dep": dep,
                            "cod": safe_str(row.get("codigo","")),
                            "uni": safe_str(row.get("unidad_medida","U")) or "U",
                            "lot": safe_str(row.get("lote","S/L")) or "S/L",
                            "dif": dif_inc,
                        })
                    # Batch insert productos nuevos
                    if ajustes_raw:
                        prod_inc = list({r["nom"]: (r["nom"],r["uni"],r["cod"]) for r in ajustes_raw}.values())
                        conn.cursor().executemany(
                            "INSERT OR IGNORE INTO productos (nombre,unidad,codigo) VALUES (?,?,?)",
                            prod_inc)
                        conn.commit()
                        # Obtener IDs de una vez
                        noms_inc = [r["nom"] for r in ajustes_raw]
                        ph_inc = ",".join(["?"] * len(set(noms_inc)))
                        id_rows_inc = conn.execute(
                            f"SELECT id_producto,nombre FROM productos WHERE nombre IN ({ph_inc})",
                            list(set(noms_inc))).fetchall()
                        id_map_inc = {r[1]: r[0] for r in id_rows_inc}
                        _ts_inc = now_ar().strftime("%d/%m/%Y %H:%M")
                        _usu_inc = usuario_actual()
                        mov_inc_batch = [
                            (_ts_inc, "Entrada" if r["dif"] > 0 else "Salida",
                             id_map_inc[r["nom"]], abs(r["dif"]),
                             r["lot"], "Ajuste Incremental MacroGest",
                             r["dep"], "excel", _usu_inc)
                            for r in ajustes_raw if r["nom"] in id_map_inc
                        ]
                        conn.cursor().executemany("""INSERT INTO movimientos
                            (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                             referencia,deposito,origen,usuario)
                            VALUES (?,?,?,?,?,?,?,?,?)""", mov_inc_batch)
                    ajustes = len(ajustes_raw)
                    conn.commit(); conn.close()
                    guardar_metadata("ultima_importacion", now_ar().strftime("%d/%m/%Y %H:%M"))
                    limpiar_cache()
                    st.success(f"✅ {ajustes} ajustes incrementales aplicados.")
                    st.rerun(scope="app")
                except Exception as ex:
                    st.error(f"Error: {ex}")

        # Exportación MacroGest
        with st.expander("📤 Exportar para reimportar en MacroGest"):
            stk_exp = obtener_stock_full()
            if not stk_exp.empty:
                exp_mg = exportar_macrogest_format(stk_exp)
                st.download_button("📥 Exportar formato MacroGest (.xlsx)",
                                   data=exp_mg, file_name="exportacion_macrogest.xlsx")
            else:
                st.info("Sin datos de stock.")

    # ── Parámetros & Sistema ──────────────────────────────────────────────────
    with cfg2:
        st.write("### 🚨 Parámetros Operativos")
        new_umbral = st.number_input("Umbral de Stock Bajo (global)", min_value=1,
                                     value=max(1, int(st.session_state.umbral_alerta)),
                                     help="Nivel de stock a partir del cual se dispara la alerta amarilla (global).")
        new_wa     = st.text_input("WhatsApp (5493XXXXXXXXX)", value=st.session_state.wa_numero)
        cod_sup_cfg = st.text_input("Código de supervisor (para transferencias)",
            value=obtener_metadata("codigo_supervisor") or "1234",
            type="password", key="cod_sup_cfg",
            help="Código que deben ingresar los operadores para autorizar transferencias entre depósitos")
        if st.button("💾 Guardar Parámetros"):
            st.session_state.umbral_alerta = new_umbral
            st.session_state.wa_numero     = new_wa
            guardar_metadata("umbral_alerta", str(new_umbral))
            guardar_metadata("wa_numero",     new_wa)
            guardar_metadata("codigo_supervisor", cod_sup_cfg)
            st.success("Guardado.")

        st.markdown("---")
        st.write("### 📊 Stock Mínimo por Producto")
        st.caption("Definí el stock mínimo individual de cada producto. Si es 0, se usa el umbral global.")
        _prod_cfg = obtener_productos_completo()
        if _prod_cfg.empty:
            st.info("Sin productos cargados.")
        else:
            _cols_sm = ["nombre","stock_minimo"] if "stock_minimo" in _prod_cfg.columns else ["nombre"]
            _df_sm = _prod_cfg[_cols_sm].copy().rename(columns={"nombre":"Producto","stock_minimo":"Stock Mínimo"})
            if "Stock Mínimo" not in _df_sm.columns:
                _df_sm["Stock Mínimo"] = 0.0
            _edited_sm = st.data_editor(
                _df_sm,
                column_config={
                    "Producto":      st.column_config.TextColumn("Producto", disabled=True),
                    "Stock Mínimo":  st.column_config.NumberColumn("Stock Mínimo", min_value=0.0, format="%.0f",
                                     help="0 = usar umbral global"),
                },
                hide_index=True, use_container_width=True, key="editor_stock_min"
            )
            if st.button("💾 Guardar Stocks Mínimos", type="primary", key="save_stock_min"):
                _conn_sm = conectar_db()
                for _, _r in _edited_sm.iterrows():
                    try:
                        _conn_sm.execute(
                            "UPDATE productos SET stock_minimo=? WHERE nombre=?",
                            (float(_r["Stock Mínimo"]), _r["Producto"])
                        )
                    except: pass
                _conn_sm.commit(); _conn_sm.close()
                limpiar_cache()
                st.success("✅ Stocks mínimos guardados.")
                st.rerun(scope="app")

        st.markdown("---")
        st.write("### 📧 Configuración de Email")
        with st.expander("Configurar SMTP"):
            ep1, ep2 = st.columns(2)
            with ep1:
                smtp_s = st.text_input("SMTP Server",
                    value=obtener_metadata("smtp_server") or "smtp.gmail.com", key="smtp_s")
                smtp_u = st.text_input("Usuario SMTP",
                    value=obtener_metadata("smtp_user") or "", key="smtp_u")
                smtp_dest = st.text_input("Email destinatario",
                    value=obtener_metadata("email_dest") or "", key="smtp_dest")
            with ep2:
                smtp_p_val = int(obtener_metadata("smtp_port") or 587)
                smtp_port  = st.number_input("Puerto", min_value=1, value=smtp_p_val, key="smtp_port")
                smtp_pw    = st.text_input("Contraseña SMTP", type="password", key="smtp_pw")
            if st.button("💾 Guardar Config Email"):
                guardar_metadata("smtp_server", smtp_s)
                guardar_metadata("smtp_port",   str(smtp_port))
                guardar_metadata("smtp_user",   smtp_u)
                guardar_metadata("email_dest",  smtp_dest)
                if smtp_pw:
                    guardar_metadata("smtp_pass", smtp_pw)
                st.success("Config email guardada.")

        st.markdown("---")
        if es_admin():
            st.write("### 👥 Gestión de Usuarios")
            conn = conectar_db()
            try:
                df_u = _rsql("SELECT username, nombre, rol, sede FROM usuarios", conn)
            except: df_u = pd.DataFrame()
            conn.close()
            st.dataframe(df_u, use_container_width=True, hide_index=True)

            with st.expander("➕ Agregar / Actualizar Usuario"):
                nu1, nu2 = st.columns(2)
                with nu1:
                    n_usr  = st.text_input("Username", key="n_usr")
                    n_pwd  = st.text_input("Contraseña", type="password", key="n_pwd")
                    n_nom  = st.text_input("Nombre completo", key="n_nom")
                with nu2:
                    n_rol  = st.selectbox("Rol", ["operador","supervisor","admin"], key="n_rol")
                    n_sede = st.selectbox("Sede", ["San Jorge","Las Varillas","San Francisco"], key="n_sede")
                if st.button("💾 Guardar Usuario", type="primary"):
                    if n_usr and n_pwd:
                        conn = conectar_db()
                        conn.execute("""INSERT OR REPLACE INTO usuarios
                            (username,password_hash,nombre,rol,sede) VALUES (?,?,?,?,?)""",
                            (n_usr, hash_pwd(n_pwd), n_nom, n_rol, n_sede))
                        conn.commit(); conn.close()
                        st.success(f"Usuario '{n_usr}' guardado.")
                        st.rerun(scope="app")
                    else:
                        st.error("Username y contraseña son obligatorios.")

            auth_on = st.toggle("🔐 Activar autenticación",
                                value=(obtener_metadata("auth_enabled")=="1"),
                                key="auth_toggle")
            if st.button("💾 Guardar config auth"):
                guardar_metadata("auth_enabled", "1" if auth_on else "0")
                st.success("Config auth guardada. Recargá la página.")
            if auth_on:
                st.warning("⚠️ Recordá cambiar la contraseña del usuario **admin** antes de activar.")

        st.markdown("---")
        st.write("### ⚠️ Mantenimiento de Datos")
        col_b1, col_b2, col_b3 = st.columns(3)
        with col_b1:
            if st.button("🗑️ Borrar solo datos importados"):
                borrar_solo_importacion()
                st.success("Datos de importación eliminados.")
                st.rerun(scope="app")
        with col_b2:
            conf_borrado = st.text_input("Escribí **CONFIRMAR** para habilitar borrado total",
                                         placeholder="CONFIRMAR", key="conf_borrado")
            if st.button("🔥 BORRAR BASE COMPLETA", type="primary",
                         disabled=(conf_borrado.strip() != "CONFIRMAR")):
                borrar_datos_totales()
                st.success("Base vaciada.")
                st.rerun(scope="app")
        with col_b3:
            _bk = backup_db_bytes()
            if _bk:
                st.download_button("💾 Backup DB (.sqlite)",
                                   data=_bk,
                                   file_name=f"backup_lc_{now_ar().strftime('%Y%m%d_%H%M')}.sqlite",
                                   help="Descarga una copia completa de la base de datos local",
                                   use_container_width=True)
            else:
                st.caption("Backup disponible solo en modo local (SQLite).")

        # ── Historial de Importaciones ────────────────────────────────────────
        st.markdown("---")
        st.write("### 📋 Historial de Importaciones")
        st.caption("Registro automático de cada importación realizada en la app.")
        conn_log = conectar_db()
        df_log = _rsql("""SELECT fecha_hora "Fecha", tipo "Tipo", archivo "Archivo",
                                  filas "Filas", usuario "Usuario", resultado "Resultado"
                           FROM importaciones_log ORDER BY id_log DESC LIMIT 100""", conn_log)
        conn_log.close()
        if df_log.empty:
            st.info("Sin importaciones registradas aún.")
        else:
            st.dataframe(df_log, use_container_width=True, hide_index=True)
            st.download_button("📥 Exportar log (.xlsx)",
                               data=to_excel_bytes(df_log, "Log_Importaciones"),
                               file_name="log_importaciones.xlsx")

        # ── Historial de Remitos ───────────────────────────────────────────────
        st.markdown("---")
        st.write("### 🖨️ Historial de Remitos")
        conn_rem = conectar_db()
        df_rem_log = _rsql("""SELECT numero "Nro", fecha_hora "Fecha", tipo "Tipo",
                                      cliente "Cliente", deposito "Depósito",
                                      usuario "Usuario", observaciones "Observaciones"
                               FROM remitos ORDER BY id_remito DESC LIMIT 200""", conn_rem)
        conn_rem.close()
        if df_rem_log.empty:
            st.info("Sin remitos emitidos aún.")
        else:
            st.metric("Total remitos emitidos", len(df_rem_log))
            st.dataframe(df_rem_log, use_container_width=True, hide_index=True)
            st.download_button("📥 Exportar remitos (.xlsx)",
                               data=to_excel_bytes(df_rem_log, "Remitos"),
                               file_name=f"remitos_{now_ar().strftime('%Y%m%d')}.xlsx")

    # ── Config JSON ───────────────────────────────────────────────────────────
    with cfg3:
        st.write("### ⚙️ Exportar / Importar Configuración JSON")
        st.caption("Hacé backup de todos los parámetros de la app en un archivo JSON. Útil para restaurar configuración en otro equipo o luego de un reset.")

        # Exportar
        _cfg_keys = [
            "umbral_alerta","wa_numero","smtp_server","smtp_port","smtp_user",
            "email_dest","codigo_supervisor","auth_enabled",
            "ultimo_hash_stock","ultimo_hash_entregas","ultimo_hash_mg",
        ]
        _cfg_exp = {}
        for _k in _cfg_keys:
            _v = obtener_metadata(_k)
            if _v: _cfg_exp[_k] = _v
        # También metas
        _conn_cfg = conectar_db()
        _metas_cfg = _rsql("SELECT campana, vendedor, producto, meta_cantidad, meta_valor FROM metas_campana", _conn_cfg)
        _conn_cfg.close()
        if not _metas_cfg.empty:
            _cfg_exp["metas_campana"] = _metas_cfg.to_dict(orient="records")
        _json_bytes = json.dumps(_cfg_exp, ensure_ascii=False, indent=2).encode("utf-8")
        st.download_button(
            "📥 Exportar configuración (.json)",
            data=_json_bytes,
            file_name=f"config_lc_{now_ar().strftime('%Y%m%d')}.json",
            mime="application/json",
            type="primary"
        )
        st.markdown("---")
        # Importar
        st.write("#### Importar configuración desde JSON")
        _arch_cfg = st.file_uploader("Archivo config (.json)", type=["json"], key="up_cfg_json")
        if _arch_cfg:
            try:
                _cfg_imp = json.loads(_arch_cfg.read().decode("utf-8"))
                st.json(_cfg_imp)
                if st.button("✅ Aplicar configuración", type="primary", key="btn_apply_cfg"):
                    for _k, _v in _cfg_imp.items():
                        if _k == "metas_campana":
                            continue  # no sobrescribir metas automáticamente
                        guardar_metadata(_k, str(_v))
                    # Refrescar session state
                    if "umbral_alerta" in _cfg_imp:
                        st.session_state.umbral_alerta = int(_cfg_imp["umbral_alerta"])
                    if "wa_numero" in _cfg_imp:
                        st.session_state.wa_numero = _cfg_imp["wa_numero"]
                    st.success("✅ Configuración importada correctamente.")
                    st.rerun(scope="app")
            except Exception as _ex:
                st.error(f"Error leyendo JSON: {_ex}")

    # ── Changelog ─────────────────────────────────────────────────────────────
    with cfg4:
        st.write("### 📋 Changelog — Historial de Versiones")
        st.markdown("""
| Versión | Fecha | Cambios |
|---------|-------|---------|
| **v4.0 PRO** | Jul 2026 | Inventario físico masivo, devoluciones, eficiencia entregas, ranking clientes, reporte ejecutivo PDF con logo, exportación config JSON, tabs de reportes ampliados |
| **v3.5** | Jun 2026 | Reservas de stock, filtro global de depósito, comparativa campañas, WhatsApp share, changelog, importación múltiple |
| **v3.0 PRO** | Jun 2026 | Remitos correlativos (R-00001...), log de importaciones, backup SQLite, orden de compra PDF, forecast de demanda, novedades del día, tendencias mensuales, tooltips KPIs, alerta stock negativo inmediata |
| **v2.5** | May 2026 | Logo LC + colores corporativos, header profesional, remitos PDF, confirmación entregas MG con descuento stock, observaciones en movimientos, stock inmovilizado, validación duplicados |
| **v2.0** | May 2026 | Índices DB, stock mínimo por producto, semáforos, proyección, trazabilidad lote, margen bruto, paginación historial, modo oscuro |
| **v1.5** | Abr 2026 | Lista de precios separada, cache TTL 300s, LIMIT 2000 en historial, batch imports (executemany) |
| **v1.0** | Mar 2026 | Versión inicial: control de stock multi-depósito, importación MacroGest, entregas, historial, valorización |
""")
        st.markdown("---")
        st.write("#### 🔧 Estado del Sistema")
        _sys1, _sys2, _sys3, _sys4 = st.columns(4)
        _sys1.metric("Versión", "v4.0 PRO")
        _sys2.metric("PDF", "✅" if PDF_AVAILABLE else "❌")
        _sys3.metric("DB", "PostgreSQL" if IS_POSTGRES else "SQLite")
        _sys4.metric("Usuario", usuario_actual())

    st.markdown("---")
    st.caption(f"La Clementina S.A. — v4.0 PRO — "
               f"{'PDF ✅' if PDF_AVAILABLE else 'PDF ❌ (pip install reportlab)'}")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 10 — PLAN COMERCIAL 2026-2027
# ═══════════════════════════════════════════════════════════════════════════════

with tab9:
    if _tab_abierta(tab9): _render_tab9()

@st.fragment
def _render_tab10():
    st.markdown("""
    <div style="background:linear-gradient(135deg,#1a5276,#2e86c1);
                color:white;padding:24px 28px;border-radius:12px;margin-bottom:20px">
        <h2 style="margin:0;font-size:1.5rem">📊 Plan Comercial — Campaña 2026-2027</h2>
        <p style="margin:6px 0 0;opacity:.85">La Clementina S.A. · Dirección Comercial · San Jorge, Santa Fe</p>
    </div>
    """, unsafe_allow_html=True)

    pc1, pc2, pc3, pc4, pc5 = st.tabs([
        "📋 El Plan",
        "🎯 Metas & Productos",
        "📈 KPI Dashboard",
        "👥 Cartera de Clientes",
        "📝 Reportes Semanales",
    ])

    # ── SUBTAB 1: DOCUMENTO DEL PLAN ─────────────────────────────────────────
    with pc1:
        st.markdown("""
## 1. PROPÓSITO DEL PLAN

El presente Plan Comercial establece los lineamientos estratégicos y operativos que orientarán la gestión de ventas durante la **Campaña 2026-2027**. Su propósito es proveer a cada integrante del equipo comercial un marco claro de objetivos, métricas de seguimiento y metodología de trabajo.

Este documento es de **cumplimiento obligatorio**. Cada vendedor deberá presentar su propio plan de acción antes del **15 de julio de 2026**, el cual será evaluado semanalmente y reportado a Dirección de forma mensual.

---

## 2. OBJETIVOS GENERALES

### 2.1 Crecimiento de Facturación
| Canal | Objetivo |
|---|---|
| La Clementina + Bayer | **+30 %** sobre la campaña anterior (en línea con ajuste de precios) |
| Volumen físico estratégico | **+20 %** en Maíz, Round Up y Semillas Autógamas |

> ⚠️ Toda desviación superior al **10 % negativo** sobre la meta mensual debe ser informada y fundamentada dentro de las **48 horas** al responsable comercial.

### 2.2 Distribución Objetivo de Facturación (La Clementina)
| Rubro | Participación |
|---|---|
| Semillas autógamas | **30 %** |
| Agroquímicos | **30 %** |
| Fertilizantes | **30 %** |
| Otros / Servicios | **10 %** |

---

## 3. SEGMENTACIÓN DE CARTERA

### 3.1 Clientes Premium (Regla 80/20)
- El segmento Premium representa el **80 % de la facturación** en **no menos del 20 %** de los clientes activos.
- Con una cartera de 50 clientes: mínimo 10 cuentas Premium.
- Una concentración inferior es un **riesgo estratégico** → acción de captación inmediata.

### 3.2 Fidelización y Reactivación
- **Clientes activos**: seguimiento, propuestas de valor, presencia en campo.
- **Clientes inactivos**: propuesta de retorno focalizada en necesidades actuales.

Cada vendedor presenta mensualmente el **estado de su cartera** con clientes en riesgo y acciones en curso.

---

## 4. FIELD VIEW — CLIENTES OBJETIVOS
Cada vendedor debe:
- Identificar **mínimo 5 clientes** para seguimiento productivo vía Field View.
- Presentar el listado + cronograma antes del **31 de julio de 2026**.
- Usar los datos de la plataforma como argumento comercial en visitas.

---

## 5. KPIs Y METODOLOGÍA DE SEGUIMIENTO

| Indicador | Objetivo | Frecuencia |
|---|---|---|
| Facturación total (LC + Bayer) | Meta mensual / acumulado | Semanal y mensual |
| Facturación por rubro | Mix 30/30/30 | Mensual |
| Clientes Premium activos | ≥ 20 % del total | Mensual |
| Nuevos clientes | Meta por zona | Mensual |
| Volumen productos foco | Meta por producto / semestre | Mensual |
| Clientes Field View activos | **Mínimo 5** por vendedor | Semestral |
| Clientes reactivados | Sobre base inactivos previos | Mensual |

### Ciclo de Reporte
- **Reunión semanal**: avances, obstáculos y oportunidades.
- **Reporte mensual escrito** a Dirección: KPIs, desvíos y plan correctivo.
- **Revisión semestral**: evaluación integral y ajuste de metas.

---

## 6. COMPROMISOS DEL EQUIPO
- ✅ Plan de acción individual antes del **15 de julio de 2026**.
- ✅ Registro semanal en **MacroGest**: visitas, oportunidades, cartera.
- ✅ Asistencia a reuniones con información actualizada.
- ✅ Comunicación proactiva de situaciones de riesgo.

---
> *"El éxito comercial no es consecuencia del azar. Es el resultado de planificar, ejecutar y mejorar de forma consistente."*
        """)

    # ── SUBTAB 2: METAS & PRODUCTOS FOCO ─────────────────────────────────────
    with pc2:
        st.write("### 🎯 Productos Foco — Metas Generales de Campaña")

        df_pf = obtener_productos_foco()
        if not df_pf.empty:
            pf_edit = st.data_editor(
                df_pf[["producto","unidad","meta_total","prioridad"]].rename(columns={
                    "producto":"Producto","unidad":"Unidad",
                    "meta_total":"Meta Total Campaña","prioridad":"Prioridad"
                }),
                column_config={
                    "Meta Total Campaña": st.column_config.NumberColumn(min_value=0, format="%.0f"),
                    "Prioridad":          st.column_config.NumberColumn(min_value=1, max_value=10),
                },
                hide_index=True, use_container_width=True, key="edit_pf"
            )
            if st.button("💾 Guardar Productos Foco", key="save_pf"):
                conn = conectar_db()
                for i, r in pf_edit.iterrows():
                    conn.execute("""UPDATE productos_foco
                        SET meta_total=?, prioridad=?
                        WHERE campana=? AND producto=?""",
                        (float(r["Meta Total Campaña"]), int(r["Prioridad"]),
                         CAMPANA_ACTUAL, r["Producto"]))
                conn.commit(); conn.close()
                limpiar_cache()
                st.success("✅ Metas actualizadas.")
                st.rerun(scope="app")

        st.markdown("---")
        st.write("### 👤 Metas Individuales por Vendedor")

        ent_vend = obtener_entregas()
        vendedores_lista = sorted(ent_vend["vendedor"].dropna().replace("","S/V").unique().tolist()) \
                           if not ent_vend.empty else []
        if not vendedores_lista:
            vendedores_lista = ["Vendedor 1","Vendedor 2","Vendedor 3"]

        vend_sel_m = st.selectbox("Vendedor", vendedores_lista, key="vend_sel_metas")
        df_metas   = obtener_metas_campana()
        df_metas_v = df_metas[df_metas["vendedor"]==vend_sel_m] if not df_metas.empty else pd.DataFrame()

        # Armar tabla editable combinando productos_foco con metas existentes
        df_pf2 = obtener_productos_foco()
        if not df_pf2.empty:
            df_base = df_pf2[["producto","unidad"]].copy()
            df_base.columns = ["Producto","Unidad"]
            if not df_metas_v.empty:
                df_base = df_base.merge(
                    df_metas_v[["producto","meta_volumen","meta_facturacion","moneda_meta"]]
                    .rename(columns={"producto":"Producto","meta_volumen":"Meta Volumen",
                                     "meta_facturacion":"Meta Facturación","moneda_meta":"Moneda"}),
                    on="Producto", how="left"
                )
            if "Meta Volumen" not in df_base.columns:
                df_base["Meta Volumen"]      = 0.0
            if "Meta Facturación" not in df_base.columns:
                df_base["Meta Facturación"]  = 0.0
            if "Moneda" not in df_base.columns:
                df_base["Moneda"]            = "ARS"
            df_base = df_base.fillna(0)

            edited_m = st.data_editor(
                df_base,
                column_config={
                    "Meta Volumen":      st.column_config.NumberColumn(min_value=0, format="%.1f"),
                    "Meta Facturación":  st.column_config.NumberColumn(min_value=0, format="%.0f"),
                    "Moneda":            st.column_config.SelectboxColumn(options=["ARS","USD"]),
                },
                hide_index=True, use_container_width=True, key="edit_metas_v"
            )
            if st.button(f"💾 Guardar metas de {vend_sel_m}", type="primary", key="save_metas_v"):
                conn = conectar_db()
                for _, r in edited_m.iterrows():
                    conn.execute("""INSERT OR REPLACE INTO metas_campana
                        (campana,vendedor,producto,unidad,meta_volumen,meta_facturacion,moneda_meta)
                        VALUES (?,?,?,?,?,?,?)""",
                        (CAMPANA_ACTUAL, vend_sel_m, r["Producto"], r["Unidad"],
                         float(r["Meta Volumen"]), float(r["Meta Facturación"]), r["Moneda"]))
                conn.commit(); conn.close()
                limpiar_cache()
                st.success(f"✅ Metas de {vend_sel_m} guardadas.")
                st.rerun(scope="app")

    # ── SUBTAB 3: KPI DASHBOARD ───────────────────────────────────────────────
    with pc3:
        st.write("### 📈 KPI Dashboard — Campaña 2026-2027")

        # Estado de datos disponibles
        n_ventas_est = len(obtener_ventas_detalle())
        n_mg_est = len(obtener_entregas("MACROGEST"))
        est1, est2 = st.columns(2)
        with est1:
            st.metric("📋 Líneas de venta cargadas", n_ventas_est,
                      delta="Con datos ✓" if n_ventas_est > 0 else "Sin datos",
                      delta_color="normal" if n_ventas_est > 0 else "inverse")
        with est2:
            st.metric("🔄 Pedidos sin entregar", n_mg_est,
                      delta="Con datos ✓" if n_mg_est > 0 else "Sin datos",
                      delta_color="normal" if n_mg_est > 0 else "inverse")
        if n_ventas_est == 0:
            st.info("💡 Para ver el dashboard completo: importá ventas desde "
                    "**Plan Comercial → Cartera de Clientes → Importar desde MacroGest** "
                    "y pedidos desde el tab **🔄 Sin Entregar MG**.")
        st.markdown("---")
        ventas_r = ventas_reales_por_vendedor()
        df_metas_all = obtener_metas_campana()
        df_cart  = obtener_cartera()
        df_reps  = obtener_reportes()

        # KPIs globales
        total_entregado = ventas_r["Entregado_Total"].sum() if not ventas_r.empty else 0
        total_clientes  = df_cart[df_cart["tipo"]=="premium"]["cliente"].nunique() if not df_cart.empty else 0
        total_premium_pct = 0
        total_activos   = df_cart["cliente"].nunique() if not df_cart.empty else 0
        if total_activos > 0:
            total_premium_pct = round(df_cart[df_cart["tipo"]=="premium"]["cliente"].nunique() / total_activos * 100, 1)
        field_view_n  = int(df_cart["field_view"].sum()) if not df_cart.empty else 0
        nuevos_n      = int(df_cart[df_cart["tipo"]=="prospecto"]["cliente"].nunique()) if not df_cart.empty else 0

        kp1, kp2, kp3, kp4, kp5 = st.columns(5)
        with kp1: st.metric("📦 Entregado Total",    f"{total_entregado:,.0f}")
        with kp2: st.metric("⭐ Clientes Premium",   total_clientes)
        with kp3: st.metric("% Premium / Total",     f"{total_premium_pct:.1f}%",
                             delta="OK" if total_premium_pct >= 20 else "< 20% ⚠️",
                             delta_color="normal" if total_premium_pct >= 20 else "inverse")
        with kp4: st.metric("🌐 Field View activos", field_view_n,
                             delta="OK" if field_view_n >= 5 else f"< 5 objetivo",
                             delta_color="normal" if field_view_n >= 5 else "inverse")
        with kp5: st.metric("🆕 Prospectos",         nuevos_n)

        st.markdown("---")

        # Gauges por vendedor (facturación real vs meta)
        if not ventas_r.empty and not df_metas_all.empty:
            st.write("#### Facturación Real vs Meta por Vendedor")
            metas_vend = (df_metas_all.groupby("vendedor")["meta_facturacion"].sum().reset_index()
                          .rename(columns={"meta_facturacion":"Meta"}))
            merged_g = ventas_r.merge(metas_vend, left_on="vendedor", right_on="vendedor", how="outer").fillna(0)
            cols_g = st.columns(min(len(merged_g), 4))
            for i, (_, r) in enumerate(merged_g.iterrows()):
                if i >= 4: break
                with cols_g[i % 4]:
                    fig_g = gauge_kpi(r["Entregado_Total"], r["Meta"],
                                      r["vendedor"][:20], "u.")
                    st.plotly_chart(fig_g, use_container_width=True)

        st.markdown("---")
        st.write("#### Performance por Vendedor")
        if not ventas_r.empty:
            st.dataframe(ventas_r.rename(columns={
                "vendedor":"Vendedor",
                "Importe_Total":"Importe Total $",
                "Entregado_Total":"Cant. Entregada",
                "Cant_Total":"Cant. Total",
                "Clientes_Activos":"Clientes",
                "Productos_Distintos":"Productos",
                "% Entregado":"% Entregado"
            }), use_container_width=True, hide_index=True)

            fig_bar = px.bar(
                ventas_r.sort_values("Importe_Total", ascending=False),
                x="vendedor", y="Importe_Total",
                title="Importe Total por Vendedor",
                color_discrete_sequence=["#007bff"],
                labels={"vendedor":"Vendedor","Importe_Total":"Importe $"}
            )
            fig_bar.update_layout(height=320, margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig_bar, use_container_width=True)

        # Detalle ventas MacroGest por vendedor
        df_mg_all = obtener_ventas_detalle()
        if not df_mg_all.empty:
            st.markdown("---")
            st.write("#### 🔍 Análisis de Ventas MacroGest")
            vend_kpi = st.selectbox("Vendedor",
                                    ["Todos"] + sorted(df_mg_all["vendedor"].unique().tolist()),
                                    key="vend_kpi_mg")
            df_mg_f = df_mg_all if vend_kpi=="Todos" else df_mg_all[df_mg_all["vendedor"]==vend_kpi]

            mk1, mk2, mk3, mk4 = st.columns(4)
            with mk1: st.metric("Importe Total",    f"${df_mg_f['importe_total'].sum():,.0f}")
            with mk2: st.metric("Clientes",          df_mg_f["cliente"].nunique())
            with mk3: st.metric("Productos",         df_mg_f["descripcion"].nunique())
            with mk4: st.metric("Líneas de pedido",  len(df_mg_f))

            # Top clientes
            mc1, mc2 = st.columns(2)
            with mc1:
                top_cli = (df_mg_f.groupby("cliente")["importe_total"].sum()
                           .reset_index().sort_values("importe_total", ascending=False).head(10))
                fig_cli = px.bar(top_cli.sort_values("importe_total"), x="importe_total", y="cliente",
                                 orientation="h", title="Top 10 Clientes por Importe",
                                 color_discrete_sequence=["#ffd700"])
                fig_cli.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_cli, use_container_width=True)
            with mc2:
                top_prod2 = (df_mg_f.groupby("descripcion")["importe_total"].sum()
                             .reset_index().sort_values("importe_total", ascending=False).head(10))
                fig_pr2 = px.bar(top_prod2.sort_values("importe_total"), x="importe_total", y="descripcion",
                                 orientation="h", title="Top 10 Productos por Importe",
                                 color_discrete_sequence=["#28a745"])
                fig_pr2.update_layout(height=350, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_pr2, use_container_width=True)

            # Tabla detalle filtrable
            with st.expander("📋 Ver detalle de ventas"):
                f_cli_k = st.text_input("Buscar cliente", key="bus_cli_k")
                f_prod_k = st.text_input("Buscar producto", key="bus_prod_k")
                df_det = df_mg_f.copy()
                if f_cli_k:
                    df_det = df_det[df_det["cliente"].str.contains(f_cli_k, case=False, na=False)]
                if f_prod_k:
                    df_det = df_det[df_det["descripcion"].str.contains(f_prod_k, case=False, na=False)]
                st.dataframe(
                    df_det[["vendedor","cliente","descripcion","cantidad","precio","importe_total",
                             "entregada","fecha","localidad","observaciones"]].rename(columns={
                        "vendedor":"Vendedor","cliente":"Cliente","descripcion":"Producto",
                        "cantidad":"Cant.","precio":"Precio","importe_total":"Importe $",
                        "entregada":"Entregado","fecha":"Fecha","localidad":"Localidad",
                        "observaciones":"Obs."
                    }),
                    use_container_width=True, hide_index=True
                )
                st.download_button("📥 Exportar ventas",
                                   data=to_excel_bytes(df_det, "Ventas"),
                                   file_name=f"ventas_{vend_kpi}.xlsx")

        st.markdown("---")
        st.write("#### Distribución de Facturación por Rubro (objetivo: 30/30/30/10)")
        st.info("Cargá los montos reales por rubro para comparar contra la distribución objetivo.")
        rubros = list(DISTRIBUCION_OBJETIVO.keys())
        vals_reales = []
        col_r = st.columns(4)
        for i, rubro in enumerate(rubros):
            with col_r[i]:
                v = st.number_input(rubro, min_value=0.0, step=1000.0, key=f"rubro_{i}")
                vals_reales.append(v)
        total_rubros = sum(vals_reales)
        if total_rubros > 0:
            pcts_reales = [v/total_rubros*100 for v in vals_reales]
            df_dist = pd.DataFrame({
                "Rubro": rubros,
                "% Real": [round(p,1) for p in pcts_reales],
                "% Objetivo": list(DISTRIBUCION_OBJETIVO.values())
            })
            fig_dist = px.bar(df_dist, x="Rubro", y=["% Real","% Objetivo"],
                              barmode="group", title="Mix Real vs Objetivo",
                              color_discrete_sequence=["#007bff","#dee2e6"])
            fig_dist.update_layout(height=320, margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig_dist, use_container_width=True)

        # Evolución semanal de reportes
        if not df_reps.empty:
            st.markdown("---")
            st.write("#### Evolución de Facturación Semanal Reportada")
            df_evo = (df_reps.groupby("fecha_semana")["facturacion"].sum()
                      .reset_index().sort_values("fecha_semana"))
            df_evo["Acumulado"] = df_evo["facturacion"].cumsum()
            fig_evo = px.area(df_evo, x="fecha_semana", y="Acumulado",
                              title="Facturación Acumulada (según reportes)",
                              color_discrete_sequence=["#007bff"])
            fig_evo.update_layout(height=300, margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig_evo, use_container_width=True)

    # ── SUBTAB 4: CARTERA DE CLIENTES ─────────────────────────────────────────
    with pc4:
        st.write("### 👥 Gestión de Cartera de Clientes")

        ent_v2 = obtener_entregas()
        vendedores_c = sorted(ent_v2["vendedor"].dropna().replace("","S/V").unique().tolist()) \
                       if not ent_v2.empty else ["Vendedor 1"]
        vend_c = st.selectbox("Vendedor", ["Todos"] + vendedores_c, key="vend_cart")

        df_c = obtener_cartera(None if vend_c=="Todos" else vend_c)

        # KPIs cartera
        if not df_c.empty:
            n_prem  = len(df_c[df_c["tipo"]=="premium"])
            n_act   = len(df_c[df_c["tipo"]=="activo"])
            n_inact = len(df_c[df_c["tipo"]=="inactivo"])
            n_prosp = len(df_c[df_c["tipo"]=="prospecto"])
            n_fv    = int(df_c["field_view"].sum())
            n_tot   = len(df_c)
            pct_pr  = round(n_prem/n_tot*100,1) if n_tot>0 else 0

            kc1,kc2,kc3,kc4,kc5,kc6 = st.columns(6)
            with kc1: st.metric("⭐ Premium",     n_prem)
            with kc2: st.metric("✅ Activos",     n_act)
            with kc3: st.metric("😴 Inactivos",   n_inact)
            with kc4: st.metric("🆕 Prospectos",  n_prosp)
            with kc5: st.metric("🌐 Field View",  n_fv)
            with kc6: st.metric("% Premium",      f"{pct_pr}%",
                                 delta="OK ✅" if pct_pr>=20 else "< 20% ⚠️",
                                 delta_color="normal" if pct_pr>=20 else "inverse")

            # Gráfico torta tipos
            cc1, cc2 = st.columns(2)
            with cc1:
                tipo_g = df_c.groupby("tipo").size().reset_index(name="N")
                fig_tp = px.pie(tipo_g, names="tipo", values="N",
                                title="Distribución por Tipo",
                                color="tipo",
                                color_discrete_map={"premium":"#ffd700","activo":"#28a745",
                                                    "inactivo":"#6c757d","prospecto":"#007bff"},
                                hole=0.4)
                fig_tp.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig_tp, use_container_width=True)
            with cc2:
                if not df_c[df_c["tipo"]=="premium"].empty:
                    df_prem_g = df_c[df_c["tipo"]=="premium"].sort_values("potencial_facturacion",ascending=False).head(10)
                    fig_pr = px.bar(df_prem_g, x="potencial_facturacion", y="cliente",
                                    orientation="h", title="Top Premium por Potencial",
                                    color_discrete_sequence=["#ffd700"])
                    fig_pr.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig_pr, use_container_width=True)

            st.markdown("---")
            st.dataframe(
                df_c[["vendedor","cliente","tipo","superficie_ha","potencial_facturacion","field_view","estado","ultima_compra","observaciones"]]
                .rename(columns={"vendedor":"Vendedor","cliente":"Cliente","tipo":"Tipo",
                                  "superficie_ha":"Ha","potencial_facturacion":"Potencial $",
                                  "field_view":"FV","estado":"Estado",
                                  "ultima_compra":"Últ. Compra","observaciones":"Obs."}),
                use_container_width=True, hide_index=True
            )

        st.markdown("---")
        st.write("#### ➕ Agregar / Actualizar Cliente")
        if vend_c == "Todos":
            vend_nuevo = st.selectbox("Vendedor", vendedores_c, key="vend_nc")
        else:
            vend_nuevo = vend_c

        nc1, nc2, nc3 = st.columns(3)
        with nc1:
            cli_nom  = st.text_input("Nombre del cliente", key="nc_nom")
            cli_tipo = st.selectbox("Tipo", ["activo","premium","inactivo","prospecto"], key="nc_tipo")
        with nc2:
            cli_ha   = st.number_input("Superficie (ha)", min_value=0.0, step=10.0, key="nc_ha")
            cli_pot  = st.number_input("Potencial facturación $", min_value=0.0, step=1000.0, key="nc_pot")
        with nc3:
            cli_fv   = st.toggle("Field View activo", value=False, key="nc_fv")
            cli_uc   = st.text_input("Última compra (dd/mm/aaaa)", key="nc_uc")
        cli_obs = st.text_input("Observaciones", key="nc_obs")

        if st.button("💾 Guardar Cliente", type="primary", key="save_nc"):
            if cli_nom:
                conn = conectar_db()
                conn.execute("""INSERT OR REPLACE INTO cartera_clientes
                    (vendedor,cliente,tipo,superficie_ha,potencial_facturacion,
                     field_view,ultima_compra,estado,observaciones,campana)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (vend_nuevo, cli_nom, cli_tipo, cli_ha, cli_pot,
                     1 if cli_fv else 0, cli_uc, "activo", cli_obs, CAMPANA_ACTUAL))
                conn.commit(); conn.close()
                limpiar_cache()
                st.success(f"✅ Cliente '{cli_nom}' guardado.")
                st.rerun(scope="app")
            else:
                st.error("El nombre del cliente es obligatorio.")

        # ── Importar desde MacroGest (formato nativo) ──────────────────────
        st.markdown("---")
        with st.expander("🚀 Importar desde MacroGest (formato exportación ventas)", expanded=True):
            st.info(
                "Subí la exportación directa de MacroGest con columnas: "
                "`cuenta`, `deno_cuenta`, `cuit_cuenta`, `articulo`, `descripcion`, "
                "`precio`, `cantidad`, `entregada`, `fecha`, `localidad`, `observaciones_gen`, `numero`. "
                "La app clasifica automáticamente Premium / Activo por Pareto 80/20."
            )
            img_col, frm_col = st.columns([1,2])
            with frm_col:
                vend_mg   = st.text_input("Nombre del vendedor", value="Horacio", key="mg_vend")
                reemplazar = st.toggle("Reemplazar datos previos del vendedor", value=True, key="mg_reempl")
            arch_mg = st.file_uploader("Archivo MacroGest (.xlsx/.csv)", type=["xlsx","csv","xls"], key="up_mg")

            if arch_mg:
                df_car_prev, df_ven_prev = parsear_macrogest_ventas(arch_mg, vend_mg)
                if df_car_prev.empty:
                    st.error("No se pudo leer el archivo. Verificá que tenga las columnas correctas.")
                else:
                    # Preview
                    st.write(f"**{len(df_car_prev)} clientes detectados** — distribución Pareto automática:")
                    prev_cols = ["cliente","tipo","potencial_facturacion","ultima_compra","observaciones"]
                    st.dataframe(
                        df_car_prev[prev_cols].rename(columns={
                            "cliente":"Cliente","tipo":"Tipo",
                            "potencial_facturacion":"Importe Total $",
                            "ultima_compra":"Últ. Compra","observaciones":"Localidad"
                        }),
                        use_container_width=True, hide_index=True
                    )
                    n_prem = (df_car_prev["tipo"]=="premium").sum()
                    n_act  = (df_car_prev["tipo"]=="activo").sum()
                    st.caption(f"⭐ {n_prem} Premium  |  ✅ {n_act} Activos  |  "
                               f"📦 {len(df_ven_prev)} líneas de venta")

                    # Top productos por importe
                    if not df_ven_prev.empty:
                        top_prod = (df_ven_prev.groupby("descripcion")["importe_total"].sum()
                                    .reset_index().sort_values("importe_total", ascending=False).head(8))
                        fig_tp2 = px.bar(top_prod, x="importe_total", y="descripcion",
                                         orientation="h", title="Top Productos por Importe $",
                                         color_discrete_sequence=["#007bff"])
                        fig_tp2.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                        st.plotly_chart(fig_tp2, use_container_width=True)

                    if st.button(f"✅ Confirmar importación de {vend_mg}", type="primary", key="confirm_mg"):
                        conn = conectar_db()
                        if reemplazar:
                            conn.execute("DELETE FROM cartera_clientes WHERE vendedor=? AND campana=?",
                                         (vend_mg, CAMPANA_ACTUAL))
                            conn.execute("DELETE FROM ventas_detalle WHERE vendedor=? AND campana=?",
                                         (vend_mg, CAMPANA_ACTUAL))
                        # Batch insert cartera
                        cart_batch = [
                            (r["vendedor"],r["cliente"],r["tipo"],0,
                             r["potencial_facturacion"],0,r["ultima_compra"],
                             "activo",r["observaciones"],r["campana"])
                            for _, r in df_car_prev.iterrows()
                        ]
                        conn.cursor().executemany("""INSERT OR REPLACE INTO cartera_clientes
                            (vendedor,cliente,tipo,superficie_ha,potencial_facturacion,
                             field_view,ultima_compra,estado,observaciones,campana)
                            VALUES (?,?,?,?,?,?,?,?,?,?)""", cart_batch)
                        # Batch insert ventas detalle
                        ven_batch = [
                            (r["campana"],r["vendedor"],r["cuenta"],r["cliente"],r["cuit"],
                             r["articulo"],r["descripcion"],r["precio"],r["cantidad"],
                             r["entregada"],r["importe_total"],r["fecha"],r["fecha_entrega"],
                             r["localidad"],r["observaciones"],r["numero_pedido"])
                            for _, r in df_ven_prev.iterrows()
                        ]
                        conn.cursor().executemany("""INSERT INTO ventas_detalle
                            (campana,vendedor,cuenta,cliente,cuit,articulo,descripcion,
                             precio,cantidad,entregada,importe_total,fecha,fecha_entrega,
                             localidad,observaciones,numero_pedido)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", ven_batch)
                        conn.commit(); conn.close()
                        limpiar_cache()
                        st.success(f"✅ {len(cart_batch)} clientes y {len(ven_batch)} líneas de venta importadas para {vend_mg}.")
                        st.rerun(scope="app")

        # ── Importar cartera genérica ───────────────────────────────────────
        st.markdown("---")
        with st.expander("📥 Importar Cartera desde Excel (formato propio)"):
            st.caption("El archivo debe tener columnas: `vendedor`, `cliente`, `tipo`, `superficie_ha`, `potencial_facturacion`, `field_view` (0/1), `ultima_compra`, `observaciones`")
            arch_cart = st.file_uploader("Archivo cartera (.xlsx/.csv)", type=["xlsx","csv"], key="up_cart")
            if arch_cart and st.button("🚀 Importar Cartera", key="imp_cart"):
                try:
                    df_ci = pd.read_csv(arch_cart) if arch_cart.name.endswith(".csv") else pd.read_excel(arch_cart)
                    df_ci.columns = [c.strip().lower() for c in df_ci.columns]
                    ci_batch = [
                        (safe_str(r.get("vendedor","")), safe_str(r.get("cliente","")),
                         safe_str(r.get("tipo","activo")),
                         safe_float(r.get("superficie_ha",0)),
                         safe_float(r.get("potencial_facturacion",0)),
                         int(safe_float(r.get("field_view",0))),
                         safe_str(r.get("ultima_compra","")),
                         "activo", safe_str(r.get("observaciones","")), CAMPANA_ACTUAL)
                        for _, r in df_ci.iterrows() if safe_str(r.get("cliente",""))
                    ]
                    conn = conectar_db()
                    conn.cursor().executemany("""INSERT OR REPLACE INTO cartera_clientes
                        (vendedor,cliente,tipo,superficie_ha,potencial_facturacion,
                         field_view,ultima_compra,estado,observaciones,campana)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""", ci_batch)
                    conn.commit(); conn.close()
                    limpiar_cache()
                    st.success(f"✅ {len(ci_batch)} clientes importados.")
                    st.rerun(scope="app")
                except Exception as ex:
                    st.error(f"Error: {ex}")

    # ── SUBTAB 5: REPORTES SEMANALES ──────────────────────────────────────────
    with pc5:
        st.write("### 📝 Registro de Reportes Semanales")

        ent_v3 = obtener_entregas()
        vendedores_r = sorted(ent_v3["vendedor"].dropna().replace("","S/V").unique().tolist()) \
                       if not ent_v3.empty else ["Vendedor 1"]

        col_rp1, col_rp2 = st.columns([2,1])
        with col_rp1:
            vend_r  = st.selectbox("Vendedor", vendedores_r, key="vend_rep")
        with col_rp2:
            ver_todos = st.toggle("Ver todos los vendedores", value=False, key="rep_todos")

        # Formulario nuevo reporte
        with st.expander("➕ Cargar Reporte Semanal", expanded=True):
            rp1, rp2, rp3 = st.columns(3)
            with rp1:
                fecha_rep = st.date_input("Semana del", value=now_ar().date(), key="rep_fecha")
                fact_rep  = st.number_input("Facturación de la semana $", min_value=0.0, step=1000.0, key="rep_fact")
            with rp2:
                nuev_rep   = st.number_input("Nuevos clientes", min_value=0, step=1, key="rep_nuev")
                visit_rep  = st.number_input("Visitas realizadas", min_value=0, step=1, key="rep_visit")
            with rp3:
                st.write("Campo libre")
            av_rep  = st.text_area("✅ Avances / logros de la semana", height=80, key="rep_av")
            ob_rep  = st.text_area("⚠️ Obstáculos / dificultades",     height=80, key="rep_ob")
            op_rep  = st.text_area("💡 Oportunidades detectadas",       height=80, key="rep_op")
            pa_rep  = st.text_area("📋 Plan de acción semana siguiente", height=80, key="rep_pa")

            if st.button("💾 Guardar Reporte", type="primary", key="save_rep"):
                try:
                    conn = conectar_db()
                    conn.execute("""INSERT INTO reportes_semanales
                        (vendedor,fecha_semana,facturacion,nuevos_clientes,visitas,
                         avances,obstaculos,oportunidades,plan_accion,campana)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (vend_r, fecha_rep.strftime("%d/%m/%Y"),
                         fact_rep, nuev_rep, visit_rep,
                         av_rep, ob_rep, op_rep, pa_rep, CAMPANA_ACTUAL))
                    conn.commit(); conn.close()
                    limpiar_cache()
                    st.session_state["rep_ok"] = f"✅ Reporte de {vend_r} ({fecha_rep.strftime('%d/%m/%Y')}) guardado correctamente."
                    st.rerun(scope="app")
                except Exception as e:
                    st.error(f"❌ Error al guardar: {e}")

            if st.session_state.get("rep_ok"):
                st.success(st.session_state.pop("rep_ok"))

        st.markdown("---")
        st.write("#### Historial de Reportes")
        df_rep_h = obtener_reportes(None if ver_todos else vend_r)
        if df_rep_h.empty:
            st.info("Sin reportes cargados todavía.")
        else:
            # KPIs del vendedor
            if not ver_todos:
                kr1, kr2, kr3, kr4 = st.columns(4)
                with kr1: st.metric("Reportes cargados",  len(df_rep_h))
                with kr2: st.metric("Facturación total",  f"${df_rep_h['facturacion'].sum():,.0f}")
                with kr3: st.metric("Nuevos clientes",    int(df_rep_h['nuevos_clientes'].sum()))
                with kr4: st.metric("Total visitas",      int(df_rep_h['visitas'].sum()))

                if len(df_rep_h) > 1:
                    df_evo_r = df_rep_h.sort_values("fecha_semana")[["fecha_semana","facturacion"]].copy()
                    df_evo_r["Acumulado"] = df_evo_r["facturacion"].cumsum()
                    fig_er = px.bar(df_evo_r, x="fecha_semana", y="facturacion",
                                    title=f"Facturación semanal — {vend_r}",
                                    color_discrete_sequence=["#007bff"])
                    fig_er.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig_er, use_container_width=True)

            cols_rep = ["vendedor","fecha_semana","facturacion","nuevos_clientes","visitas",
                        "avances","obstaculos","oportunidades","plan_accion"] \
                        if ver_todos else \
                       ["fecha_semana","facturacion","nuevos_clientes","visitas",
                        "avances","obstaculos","oportunidades","plan_accion"]
            cols_rep = [c for c in cols_rep if c in df_rep_h.columns]
            st.dataframe(
                df_rep_h[cols_rep].rename(columns={
                    "vendedor":"Vendedor","fecha_semana":"Semana","facturacion":"Facturación $",
                    "nuevos_clientes":"Nuevos","visitas":"Visitas",
                    "avances":"Avances","obstaculos":"Obstáculos",
                    "oportunidades":"Oportunidades","plan_accion":"Plan Próx."
                }),
                use_container_width=True, hide_index=True
            )
            st.download_button("📥 Exportar Reportes",
                               data=to_excel_bytes(df_rep_h, "Reportes"),
                               file_name=f"reportes_{vend_r.replace(' ','_')}.xlsx")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 11 — SIN ENTREGAR MACROGEST
# ═══════════════════════════════════════════════════════════════════════════════
@st.fragment
def _render_tab11():
    st.subheader("🔄 Pedidos Sin Entregar — MacroGest")
    st.caption("Importá el reporte de MacroGest con los pedidos pendientes de entrega. Los datos quedan guardados y se actualizan con cada importación.")

    with st.expander("📂 Importar archivo Sin Entregar", expanded=False):
        mg_col1, mg_col2 = st.columns(2)
        with mg_col1:
            mg_vendedor = st.text_input(
                "Vendedor (opcional)",
                value="",
                key="mg_vend_se",
                placeholder="ej: Juan Perez",
            )
        with mg_col2:
            mg_reemplazar = st.toggle(
                "Reemplazar datos MacroGest previos",
                value=True,
                key="mg_reempl_se",
            )
        arch_mg_se = st.file_uploader(
            "Archivo MacroGest (.xlsx / .csv)",
            type=["xlsx", "xls", "csv"],
            key="up_mg_se",
        )
        if arch_mg_se:
            try:
                arch_mg_se.seek(0)
                df_prev_mg = parsear_sin_entregar_macrogest(arch_mg_se, mg_vendedor)
            except Exception as ex:
                df_prev_mg = pd.DataFrame()
                st.error(f"Error leyendo archivo: {ex}")

            if not df_prev_mg.empty:
                tc_mg = df_prev_mg["cantidad_comprada"].sum()
                te_mg = df_prev_mg["cant_entregada"].sum()
                tp_mg = df_prev_mg["pendiente"].sum()
                st.markdown(
                    f"**{len(df_prev_mg)} renglones** · "
                    f"{df_prev_mg['cliente'].nunique()} clientes · "
                    f"{df_prev_mg['producto'].nunique()} productos"
                )
                km1, km2, km3 = st.columns(3)
                with km1: st.metric("Comprado total",  f"{tc_mg:,.0f}")
                with km2: st.metric("Entregado total", f"{te_mg:,.0f}")
                with km3: st.metric("Pendiente total", f"{tp_mg:,.0f}")
                st.dataframe(
                    df_prev_mg[["cliente","producto","cantidad_comprada",
                                "cant_entregada","pendiente","estado",
                                "dia_recibido","vendedor"]].head(20),
                    use_container_width=True, hide_index=True,
                )
                st.caption("Preview — primeros 20 registros.")
                if st.button("✅ Confirmar importación", type="primary", key="confirm_mg_se"):
                    conn = conectar_db()
                    if mg_reemplazar:
                        _del_sql = "DELETE FROM entregas WHERE hoja=%s" if IS_POSTGRES else "DELETE FROM entregas WHERE hoja=?"
                        conn.execute(_del_sql, ("MACROGEST",))
                    # Construir batch sin iterrows (vectorizado)
                    _cols = ["rto","dia_recibido","cliente","deposito","cantidad_comprada",
                             "producto","lote","cant_entregada","pendiente","estado","vendedor"]
                    mg_batch = [
                        ("MACROGEST", row[0], row[1], row[2], row[3],
                         row[4], row[5], row[6], row[7], row[8], row[9], row[10])
                        for row in df_prev_mg[_cols].itertuples(index=False, name=None)
                    ]
                    _assert_pg(conn)
                    if conn._pg:
                        from psycopg2.extras import execute_values as _ev
                        _rc_mg = conn._raw.cursor()
                        _ev(_rc_mg, """INSERT INTO entregas
                            (hoja,rto,dia_recibido,cliente,deposito,cantidad_comprada,
                             producto,lote,cant_entregada,pendiente,estado,vendedor)
                            VALUES %s""", mg_batch)
                    else:
                        conn.cursor().executemany("""INSERT INTO entregas
                            (hoja,rto,dia_recibido,cliente,deposito,cantidad_comprada,
                             producto,lote,cant_entregada,pendiente,estado,vendedor)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", mg_batch)
                    ok_mg = len(mg_batch)
                    conn.commit(); conn.close()
                    guardar_metadata("ultima_importacion_mg",
                                     now_ar().strftime("%d/%m/%Y %H:%M"))
                    registrar_importacion_log("Sin Entregar MG", arch_mg_se.name, ok_mg)
                    limpiar_cache_entregas()  # sólo limpia caché de entregas, no todo
                    st.success(f"✅ {ok_mg} registros importados.")
                    st.rerun(scope="app")

    st.markdown("---")
    ultima_mg = obtener_metadata("ultima_importacion_mg")
    if ultima_mg:
        st.caption(f"Última importación MacroGest: **{ultima_mg}**")

    # ── Cache en session_state para velocidad máxima de filtrado ─────────────
    if "df_mg_cache" not in st.session_state or st.session_state.get("df_mg_cache") is None:
        st.session_state["df_mg_cache"] = obtener_entregas("MACROGEST")
    df_mg_stored = st.session_state["df_mg_cache"]

    _rc1, _rc2 = st.columns([8, 1])
    with _rc2:
        if st.button("🔄", key="mg_refresh", help="Actualizar datos desde la base"):
            st.session_state["df_mg_cache"] = obtener_entregas("MACROGEST")
            df_mg_stored = st.session_state["df_mg_cache"]
            st.rerun(scope="app")

    if df_mg_stored is None or df_mg_stored.empty:
        st.info("Sin datos. Importá un archivo arriba.")
    else:
        tc2 = df_mg_stored["cantidad_comprada"].sum()
        te2 = df_mg_stored["cant_entregada"].sum()
        tp2 = df_mg_stored["pendiente"].sum()
        pct2 = te2 / tc2 * 100 if tc2 > 0 else 0
        k1,k2,k3,k4,k5 = st.columns(5)
        with k1: st.metric("Registros",  len(df_mg_stored))
        with k2: st.metric("Clientes",   df_mg_stored["cliente"].nunique())
        with k3: st.metric("Comprado",   f"{tc2:,.0f}")
        with k4: st.metric("Entregado",  f"{te2:,.0f}", delta=f"{pct2:.1f}%")
        with k5: st.metric("Pendiente",  f"{tp2:,.0f}",
                            delta=f"-{tp2:,.0f}" if tp2>0 else "0",
                            delta_color="inverse")
        st.markdown("---")
        mf1, mf2, mf3, mf4, mf5 = st.columns(5)
        with mf1:
            f_cli_mg = st.text_input("🔍 Cliente", key="mg_fcli")
        with mf2:
            prods_mg = ["Todos"] + sorted(df_mg_stored["producto"].dropna().unique().tolist())
            f_prod_mg = st.selectbox("Producto", prods_mg, key="mg_fprod")
        with mf3:
            vends_mg = ["Todos"] + sorted(df_mg_stored["vendedor"].replace("","S/V").dropna().unique().tolist())
            f_vend_mg = st.selectbox("Vendedor", vends_mg, key="mg_fvend")
        with mf4:
            solo_pend_mg = st.toggle("Solo pendientes > 0", value=True, key="mg_fpend")
        with mf5:
            f_edad_mg = st.selectbox(
                "Antigüedad",
                ["Todos", "Reciente (≤30d)", "Demorado (30-60d)", "Crítico (>60d)"],
                key="mg_fedad",
                help="Días desde la fecha de recibo del pedido"
            )

        # Filtrado ultra-rápido: máscara booleana sobre columna pre-lowercase
        if "df_mg_cli_lower" not in st.session_state or st.session_state.get("df_mg_cache_id") != id(df_mg_stored):
            st.session_state["df_mg_cli_lower"] = df_mg_stored["cliente"].fillna("").str.lower()
            st.session_state["df_mg_cache_id"]  = id(df_mg_stored)
        _cli_lower = st.session_state["df_mg_cli_lower"]

        _mask = pd.Series([True] * len(df_mg_stored), index=df_mg_stored.index)
        if f_cli_mg:
            _mask &= _filtro_fonetico(df_mg_stored["cliente"], f_cli_mg)
        if f_prod_mg != "Todos":
            _mask &= df_mg_stored["producto"] == f_prod_mg
        if f_vend_mg != "Todos":
            _mask &= df_mg_stored["vendedor"].replace("","S/V") == f_vend_mg
        if solo_pend_mg:
            _mask &= df_mg_stored["pendiente"] > 0

        df_f_mg = df_mg_stored[_mask].copy()

        if f_edad_mg != "Todos":
            df_f_mg["_dias"] = df_f_mg["dia_recibido"].apply(dias_desde)
            if f_edad_mg == "Reciente (≤30d)":      df_f_mg = df_f_mg[df_f_mg["_dias"] <= 30]
            elif f_edad_mg == "Demorado (30-60d)":  df_f_mg = df_f_mg[(df_f_mg["_dias"] > 30) & (df_f_mg["_dias"] <= 60)]
            elif f_edad_mg == "Crítico (>60d)":     df_f_mg = df_f_mg[df_f_mg["_dias"] > 60]
            df_f_mg = df_f_mg.drop(columns=["_dias"], errors="ignore")

        if not df_f_mg.empty:
            # Si hay un único cliente filtrado → vista detallada de ese cliente
            _clientes_filtrados = df_f_mg["cliente"].dropna().unique()
            _vista_cliente = len(_clientes_filtrados) == 1

            if _vista_cliente:
                _nom_cli = _clientes_filtrados[0]
                st.markdown(f"#### 👤 Pendientes de **{_nom_cli}**")

                # Gauge de % entregado
                _gc_tot = df_f_mg["cantidad_comprada"].sum()
                _ge_tot = df_f_mg["cant_entregada"].sum()
                _gp_tot = df_f_mg["pendiente"].sum()
                _gpct   = round(_ge_tot / _gc_tot * 100, 1) if _gc_tot > 0 else 0
                _fig_gauge = go.Figure(go.Indicator(
                    mode="gauge+number+delta",
                    value=_gpct,
                    delta={"reference": 100, "suffix": "%"},
                    number={"suffix": "%", "font": {"size": 36}},
                    title={"text": "% Entregado", "font": {"size": 14}},
                    gauge={
                        "axis": {"range": [0, 100], "tickwidth": 1},
                        "bar":  {"color": "#38a169" if _gpct >= 80 else (_LC_YELLOW if _gpct >= 50 else "#e53e3e")},
                        "steps": [
                            {"range": [0,  50], "color": "#2a1010"},
                            {"range": [50, 80], "color": "#2a2010"},
                            {"range": [80,100], "color": "#1a2a1a"},
                        ],
                        "threshold": {"line": {"color": "white", "width": 3}, "thickness": .75, "value": 100}
                    }
                ))
                _fig_gauge.update_layout(
                    height=220, margin=dict(l=20,r=20,t=40,b=10),
                    paper_bgcolor="rgba(0,0,0,0)", font_color="#FAFAFA"
                )
                _gcol1, _gcol2, _gcol3, _gcol4 = st.columns([2,1,1,1])
                with _gcol1:
                    st.plotly_chart(_fig_gauge, use_container_width=True)
                with _gcol2:
                    st.metric("Comprado", f"{_gc_tot:,.0f}")
                with _gcol3:
                    st.metric("Entregado", f"{_ge_tot:,.0f}")
                with _gcol4:
                    st.metric("Pendiente", f"{_gp_tot:,.0f}", delta=f"-{_gp_tot:,.0f}" if _gp_tot > 0 else "✓", delta_color="inverse")
                resumen_mg = (
                    df_f_mg.groupby("producto")
                    .agg(
                        Depósitos=("deposito",        lambda x: ", ".join(sorted(x.dropna().astype(str).unique()))),
                        Comprado =("cantidad_comprada","sum"),
                        Entregado=("cant_entregada",   "sum"),
                        Pendiente=("pendiente",         "sum"),
                    )
                    .reset_index()
                    .rename(columns={"producto":"Producto"})
                    .sort_values("Pendiente", ascending=False)
                )
            else:
                resumen_mg = (
                    df_f_mg.groupby("producto")
                    .agg(
                        Clientes =("cliente",          "nunique"),
                        Depósitos=("deposito",          lambda x: ", ".join(sorted(x.dropna().astype(str).unique()))),
                        Comprado =("cantidad_comprada", "sum"),
                        Entregado=("cant_entregada",    "sum"),
                        Pendiente=("pendiente",          "sum"),
                    )
                    .reset_index()
                    .rename(columns={"producto":"Producto"})
                    .sort_values("Pendiente", ascending=False)
                )

            resumen_mg["% Entregado"] = (
                resumen_mg["Entregado"] / resumen_mg["Comprado"].replace(0,1) * 100
            ).round(1).astype(str) + "%"
            # Cruzar con ventas_detalle para calcular valor $ pendiente
            df_vd_mg = obtener_ventas_detalle()
            if not df_vd_mg.empty:
                precio_prom = (df_vd_mg.groupby("descripcion")["precio"]
                               .mean().reset_index()
                               .rename(columns={"descripcion":"Producto","precio":"Precio Prom"}))
                resumen_mg = resumen_mg.merge(precio_prom, on="Producto", how="left")
                resumen_mg["Precio Prom"] = resumen_mg["Precio Prom"].fillna(0)
                resumen_mg["Importe Pend. $"] = (resumen_mg["Pendiente"] * resumen_mg["Precio Prom"]).round(0)
                total_imp_mg = resumen_mg["Importe Pend. $"].sum()
                st.metric("💰 Valor total pendiente de entrega (estimado)",
                          f"USD {total_imp_mg:,.0f}",
                          help="Calculado usando precio promedio de ventas MacroGest importadas")
            else:
                st.info("💡 Para ver el valor monetario pendiente, importá ventas desde "
                        "**Plan Comercial → Cartera de Clientes → Importar desde MacroGest**.")
            # ── Semáforo de antigüedad en el resumen ──────────────────────────
            _dias_por_prod = (
                df_f_mg.groupby("producto")["dia_recibido"]
                .apply(lambda x: max(((dias_desde(v) or 0) for v in x), default=0))
                .reset_index()
            )
            _dias_por_prod.columns = ["Producto", "_dias_max"]
            resumen_mg = resumen_mg.merge(_dias_por_prod, on="Producto", how="left")
            resumen_mg["_dias_max"] = resumen_mg["_dias_max"].fillna(0).astype(int)
            resumen_mg["Estado"] = resumen_mg["_dias_max"].apply(
                lambda d: "🔴 Crítico" if d > 90 else ("🟡 Demorado" if d > 30 else "🟢 OK")
            )
            _resumen_display = resumen_mg.drop(columns=["_dias_max"], errors="ignore").reset_index(drop=True)
            # Reordenar para que Estado quede primero
            _cols_ord = ["Estado"] + [c for c in _resumen_display.columns if c != "Estado"]
            st.dataframe(_resumen_display[_cols_ord], use_container_width=True, hide_index=True)
            st.caption("🔴 Crítico >90 días · 🟡 Demorado >30 días · 🟢 OK ≤30 días")

            # ── Ranking top 10 clientes con más pendiente ─────────────────────
            with st.expander("🏆 Ranking — Clientes con más pendiente", expanded=False):
                _rank_df = (df_f_mg.groupby("cliente")["pendiente"].sum()
                            .reset_index().rename(columns={"cliente":"Cliente","pendiente":"Pendiente"})
                            .sort_values("Pendiente", ascending=False).head(10))
                if not _rank_df.empty:
                    _fig_rank = px.bar(_rank_df, x="Pendiente", y="Cliente", orientation="h",
                                       color="Pendiente", color_continuous_scale=["#F5A800","#3D4E6B"],
                                       title="Top 10 Clientes — Unidades Pendientes",
                                       text="Pendiente")
                    _fig_rank.update_traces(texttemplate="%{text:,.0f}", textposition="outside")
                    _fig_rank.update_layout(yaxis={"categoryorder":"total ascending"},
                                            height=350, margin=dict(l=10,r=10,t=40,b=10),
                                            coloraxis_showscale=False)
                    st.plotly_chart(_fig_rank, use_container_width=True)

            # ── Gráficos: torta distribución + evolución mensual ──────────────
            with st.expander("📊 Gráficos — Distribución y evolución", expanded=False):
                _gc1, _gc2 = st.columns(2)
                with _gc1:
                    _dist_prod = (df_f_mg.groupby("producto")["pendiente"].sum()
                                  .reset_index().sort_values("pendiente", ascending=False).head(8))
                    if not _dist_prod.empty:
                        _fig_pie = px.pie(_dist_prod, values="pendiente", names="producto",
                                          title="Pendiente por Producto (top 8)",
                                          color_discrete_sequence=px.colors.sequential.Blues_r)
                        _fig_pie.update_traces(textposition="inside", textinfo="percent+label")
                        _fig_pie.update_layout(height=350, showlegend=False,
                                               margin=dict(l=10,r=10,t=40,b=10))
                        st.plotly_chart(_fig_pie, use_container_width=True)
                with _gc2:
                    _evo_df = df_f_mg.copy()
                    _evo_df["_mes"] = pd.to_datetime(_evo_df["dia_recibido"], dayfirst=True, errors="coerce").dt.to_period("M").astype(str)
                    _evo_mes = (_evo_df.groupby("_mes").agg(
                        Comprado=("cantidad_comprada","sum"),
                        Entregado=("cant_entregada","sum"),
                        Pendiente=("pendiente","sum")
                    ).reset_index().rename(columns={"_mes":"Mes"}))
                    if not _evo_mes.empty and _evo_mes["Mes"].notna().any():
                        _evo_mes = _evo_mes[_evo_mes["Mes"] != "NaT"].sort_values("Mes")
                        _fig_evo = px.bar(_evo_mes, x="Mes", y=["Comprado","Entregado","Pendiente"],
                                          barmode="group", title="Evolución Mensual",
                                          color_discrete_map={"Comprado":"#3D4E6B","Entregado":"#2E7D32","Pendiente":"#F5A800"})
                        _fig_evo.update_layout(height=350, margin=dict(l=10,r=10,t=40,b=10),
                                               legend=dict(orientation="h", y=-0.2))
                        st.plotly_chart(_fig_evo, use_container_width=True)

            # ── Exportar Excel ────────────────────────────────────────────────
            with st.expander("📥 Exportar datos filtrados", expanded=False):
                _exc1, _exc2 = st.columns(2)
                with _exc1:
                    _buf_xl = io.BytesIO()
                    _df_export = df_f_mg.drop(columns=["_dias_sem"], errors="ignore").copy()
                    with pd.ExcelWriter(_buf_xl, engine="openpyxl") as _xw:
                        _df_export.to_excel(_xw, index=False, sheet_name="Sin Entregar MG")
                    st.download_button(
                        "⬇️ Descargar Excel (.xlsx)",
                        data=_buf_xl.getvalue(),
                        file_name=f"sin_entregar_mg_{now_ar().strftime('%Y%m%d_%H%M')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="dl_mg_excel"
                    )
                with _exc2:
                    _csv_data = _df_export.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "⬇️ Descargar CSV",
                        data=_csv_data,
                        file_name=f"sin_entregar_mg_{now_ar().strftime('%Y%m%d_%H%M')}.csv",
                        mime="text/csv",
                        key="dl_mg_csv"
                    )

            # ── Pedidos por vencer (próximos 30 días) ─────────────────────────
            with st.expander("⏰ Pedidos por vencer — próximos 30 días", expanded=False):
                _venc_df = df_f_mg.copy()
                _venc_df["_dias_ant"] = _venc_df["dia_recibido"].apply(dias_desde)
                _venc_prox = _venc_df[
                    (_venc_df["_dias_ant"] >= 25) & (_venc_df["_dias_ant"] <= 45) &
                    (_venc_df["pendiente"] > 0)
                ].copy()
                _venc_crit = _venc_df[(_venc_df["_dias_ant"] > 60) & (_venc_df["pendiente"] > 0)].copy()
                if not _venc_crit.empty:
                    st.warning(f"🔴 {len(_venc_crit)} registros con más de 60 días sin entregar")
                    _cols_vc = [c for c in ["cliente","producto","deposito","pendiente","dia_recibido","_dias_ant"] if c in _venc_crit.columns]
                    st.dataframe(_venc_crit[_cols_vc].rename(columns={"_dias_ant":"Días"}).sort_values("Días", ascending=False),
                                 use_container_width=True, hide_index=True)
                if not _venc_prox.empty:
                    st.info(f"🟡 {len(_venc_prox)} registros con 25-45 días de antigüedad")
                    _cols_vp = [c for c in ["cliente","producto","deposito","pendiente","dia_recibido","_dias_ant"] if c in _venc_prox.columns]
                    st.dataframe(_venc_prox[_cols_vp].rename(columns={"_dias_ant":"Días"}).sort_values("Días", ascending=False),
                                 use_container_width=True, hide_index=True)
                if _venc_crit.empty and _venc_prox.empty:
                    st.success("No hay pedidos críticos pendientes.")

            # ── Clientes sin actividad reciente ───────────────────────────────
            with st.expander("😴 Clientes sin actividad reciente (>60 días)", expanded=False):
                _act_df = df_mg_stored.copy()
                _act_df["_dias_act"] = _act_df["dia_recibido"].apply(dias_desde)
                _ultima_act = _act_df.groupby("cliente")["_dias_act"].min().reset_index()
                _ultima_act.columns = ["Cliente", "Días desde último pedido"]
                _sin_act = _ultima_act[_ultima_act["Días desde último pedido"] > 60].sort_values("Días desde último pedido", ascending=False)
                if not _sin_act.empty:
                    st.dataframe(_sin_act, use_container_width=True, hide_index=True)
                    st.caption(f"Total: {len(_sin_act)} clientes sin pedidos nuevos en más de 60 días.")
                else:
                    st.success("Todos los clientes tuvieron actividad en los últimos 60 días.")

            # ── Entregas de otras hojas para el cliente filtrado ──────────────
            if _vista_cliente and f_cli_mg:
                st.markdown("---")
                st.markdown(f"#### 📋 Entregas en otras hojas — **{_nom_cli}**")
                st.caption("Pedidos del mismo cliente en LC/LCAGRO, Bayer DEP55 y Bayer Directa.")

                _hojas_extra = [
                    ("LA CLEMENTINA S.A", "📦 LC / LCAGRO"),
                    ("BAYER DEP55",       "🌿 Bayer DEP55"),
                    ("BAYER DIRECTA",     "🚚 Bayer Directa"),
                ]
                _hay_extra = False
                for _hoja_key, _hoja_label in _hojas_extra:
                    _cache_key = f"df_ent_cache_{_hoja_key}"
                    _df_hoja = st.session_state.get(_cache_key)
                    if _df_hoja is None:
                        _df_hoja = obtener_entregas(_hoja_key)
                        st.session_state[_cache_key] = _df_hoja
                    if _df_hoja is None or _df_hoja.empty:
                        continue
                    # Filtrar por cliente (exacto + fonético)
                    _mask_h = _filtro_fonetico(_df_hoja["cliente"], f_cli_mg)
                    _df_cli_h = _df_hoja[_mask_h].copy()
                    if _df_cli_h.empty:
                        continue
                    _hay_extra = True
                    with st.expander(f"{_hoja_label} — {len(_df_cli_h)} registros", expanded=True):
                        _res_h = (
                            _df_cli_h.groupby("producto")
                            .agg(
                                Depósitos=("deposito",         lambda x: ", ".join(sorted(x.dropna().astype(str).unique()))),
                                Comprado =("cantidad_comprada","sum"),
                                Entregado=("cant_entregada",   "sum"),
                                Pendiente=("pendiente",         "sum"),
                                Estado   =("estado",           lambda x: x.mode()[0] if not x.empty else ""),
                            )
                            .reset_index()
                            .rename(columns={"producto": "Producto"})
                            .sort_values("Pendiente", ascending=False)
                        )
                        _res_h["% Entregado"] = (
                            _res_h["Entregado"] / _res_h["Comprado"].replace(0, 1) * 100
                        ).round(1).astype(str) + "%"
                        st.dataframe(_res_h, use_container_width=True, hide_index=True)

                if not _hay_extra:
                    st.info("No se encontraron registros para este cliente en las otras hojas.")

            # ── Notas por cliente ─────────────────────────────────────────────
            if _vista_cliente:
                st.markdown("---")
                st.markdown(f"#### 📝 Notas — **{_nom_cli}**")
                _notas_existentes = obtener_notas_cliente(_nom_cli)
                if _notas_existentes:
                    for _nid, _ntxt, _nusr, _nfch, _ndest in _notas_existentes:
                        _ncols = st.columns([0.05, 0.85, 0.1])
                        with _ncols[0]:
                            st.markdown("⭐" if _ndest else "•")
                        with _ncols[1]:
                            st.markdown(f"**{_ntxt}**" if _ndest else _ntxt)
                            st.caption(f"{_nusr} · {_nfch}")
                        with _ncols[2]:
                            if st.button("🗑️", key=f"del_nota_{_nid}", help="Eliminar nota"):
                                eliminar_nota_cliente(_nid)
                                st.rerun(scope="app")
                else:
                    st.caption("Sin notas para este cliente.")

                with st.expander("➕ Agregar nota", expanded=False):
                    _nota_txt = st.text_area("Nota", key="nueva_nota_txt", placeholder="Acuerdo comercial, condición especial, contacto...")
                    _nota_dest = st.checkbox("⭐ Destacada", key="nueva_nota_dest")
                    if st.button("💾 Guardar nota", key="btn_guardar_nota", type="primary"):
                        if _nota_txt.strip():
                            guardar_nota_cliente(_nom_cli, _nota_txt.strip(),
                                                  usuario_actual() or "Admin", _nota_dest)
                            st.success("Nota guardada.")
                            st.rerun(scope="app")
                        else:
                            st.warning("Escribí algo antes de guardar.")

            # ── Remito PDF por Cliente (completo) ────────────────────────────
            st.markdown("---")
            st.markdown("#### 📄 Resumen Completo PDF por Cliente")
            _clientes_pdf = sorted(df_f_mg["cliente"].dropna().unique().tolist()) if not df_f_mg.empty else []
            if _clientes_pdf:
                _cli_pdf = st.selectbox("Cliente para remito", _clientes_pdf, key="mg_cli_pdf")
                _generado_por = st.text_input("Generado por", value=usuario_actual() or "Ignacio", key="mg_pdf_autor")
                if st.button("📄 Generar PDF Completo", key="mg_btn_pdf", type="primary"):
                    if not PDF_AVAILABLE:
                        st.warning("reportlab no está instalado. Ejecutá: pip install reportlab")
                    else:
                        _buf_r = io.BytesIO()
                        _doc_r = SimpleDocTemplate(_buf_r, pagesize=landscape(A4),
                                                   rightMargin=1.2*cm, leftMargin=1.2*cm,
                                                   topMargin=1.5*cm, bottomMargin=1.5*cm)
                        _sty_r = getSampleStyleSheet()
                        _el_r  = []

                        # ── Estilos personalizados ──
                        from reportlab.lib.styles import ParagraphStyle
                        from reportlab.lib.enums import TA_CENTER, TA_LEFT
                        _sty_titulo = ParagraphStyle("titulo_lc", parent=_sty_r["Title"],
                                                     textColor=rl_colors.HexColor("#3D4E6B"),
                                                     fontSize=16, spaceAfter=4)
                        _sty_sub    = ParagraphStyle("sub_lc", parent=_sty_r["Normal"],
                                                     textColor=rl_colors.HexColor("#3D4E6B"),
                                                     fontSize=10, spaceAfter=2)
                        _sty_sec    = ParagraphStyle("sec_lc", parent=_sty_r["Heading2"],
                                                     textColor=rl_colors.HexColor("#F5A800"),
                                                     fontSize=11, spaceBefore=12, spaceAfter=4)

                        def _sec_header(label, bg_hex, fg_hex="#FFFFFF"):
                            """Barra de sección con color diferenciado por origen."""
                            _t = Table([[Paragraph(f"<b>{label}</b>",
                                        ParagraphStyle("sh", parent=_sty_r["Normal"],
                                                       textColor=rl_colors.HexColor(fg_hex),
                                                       fontSize=11))]],
                                       colWidths=[26.7*cm])
                            _t.setStyle(TableStyle([
                                ("BACKGROUND",    (0,0),(-1,-1), rl_colors.HexColor(bg_hex)),
                                ("TOPPADDING",    (0,0),(-1,-1), 6),
                                ("BOTTOMPADDING", (0,0),(-1,-1), 6),
                                ("LEFTPADDING",   (0,0),(-1,-1), 10),
                            ]))
                            return _t
                        _sty_small  = ParagraphStyle("small_lc", parent=_sty_r["Normal"],
                                                     fontSize=7, textColor=rl_colors.grey)

                        def _tabla(header, rows, col_widths=None):
                            _t = Table([header] + rows, repeatRows=1, colWidths=col_widths)
                            _t.setStyle(TableStyle([
                                ("BACKGROUND",    (0,0), (-1,0),  rl_colors.HexColor("#3D4E6B")),
                                ("TEXTCOLOR",     (0,0), (-1,0),  rl_colors.white),
                                ("FONTNAME",      (0,0), (-1,0),  "Helvetica-Bold"),
                                ("FONTNAME",      (0,1), (-1,-1), "Helvetica"),
                                ("FONTSIZE",      (0,0), (-1,0),  9),
                                ("FONTSIZE",      (0,1), (-1,-1), 8),
                                ("ROWBACKGROUNDS",(0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#FFF8E7")]),
                                ("GRID",          (0,0), (-1,-1), 0.4, rl_colors.HexColor("#cccccc")),
                                ("ALIGN",         (1,0), (-1,-1), "RIGHT"),
                                ("ALIGN",         (0,0), (0,-1),  "LEFT"),
                                ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
                                ("TOPPADDING",    (0,0), (-1,-1), 4),
                                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
                                ("LEFTPADDING",   (0,0), (-1,-1), 4),
                                ("RIGHTPADDING",  (0,0), (-1,-1), 4),
                            ]))
                            return _t

                        # ── Encabezado ──
                        if _logo_b64:
                            from reportlab.platypus import Image as RLImage
                            import base64
                            _logo_bytes = base64.b64decode(_logo_b64)
                            _logo_buf   = io.BytesIO(_logo_bytes)
                            _el_r.append(RLImage(_logo_buf, width=3*cm, height=1.2*cm))
                        _el_r.append(Paragraph("La Clementina S.A.", _sty_titulo))
                        _el_r.append(Paragraph("Insumos Agropecuarios · Bayer CropScience / Monsanto-Bayer · San Jorge, Santa Fe", _sty_sub))
                        _el_r.append(Spacer(1, 0.3*cm))

                        # Info cliente y fecha
                        _info_tbl = Table([[
                            Paragraph(f"<b>Cliente:</b> {_cli_pdf}", _sty_r["Normal"]),
                            Paragraph(f"<b>Fecha:</b> {now_ar().strftime('%d/%m/%Y %H:%M')}", _sty_r["Normal"]),
                            Paragraph(f"<b>Generado por:</b> {_generado_por}", _sty_r["Normal"]),
                        ]], colWidths=[7*cm, 5*cm, 5*cm])
                        _info_tbl.setStyle(TableStyle([
                            ("BACKGROUND", (0,0), (-1,-1), rl_colors.HexColor("#EEF2F7")),
                            ("BOX",        (0,0), (-1,-1), 0.5, rl_colors.HexColor("#3D4E6B")),
                            ("FONTSIZE",   (0,0), (-1,-1), 9),
                            ("TOPPADDING", (0,0), (-1,-1), 5),
                            ("BOTTOMPADDING",(0,0),(-1,-1),5),
                        ]))
                        _el_r.append(_info_tbl)
                        _el_r.append(Spacer(1, 0.5*cm))

                        # ── RESUMEN EJECUTIVO ──────────────────────────────────
                        _all_hojas_resumen = []
                        _df_mg_ej = df_mg_stored[df_mg_stored["cliente"] == _cli_pdf]
                        if not _df_mg_ej.empty:
                            _all_hojas_resumen.append(("MacroGest", _df_mg_ej))
                        for _hk_ej, _hl_ej, _ in [
                            ("LA CLEMENTINA S.A", "LC / LCAGRO", ""),
                            ("BAYER DEP55",       "Bayer DEP55", ""),
                            ("BAYER DIRECTA",     "Bayer Directa", ""),
                        ]:
                            _ck_ej = f"df_ent_cache_{_hk_ej}"
                            _dh_ej_cached = st.session_state.get(_ck_ej)
                            _dh_ej = _dh_ej_cached if _dh_ej_cached is not None else obtener_entregas(_hk_ej)
                            if _dh_ej is not None and not _dh_ej.empty:
                                _dh_ej_cli = _dh_ej[_dh_ej["cliente"] == _cli_pdf]
                                if not _dh_ej_cli.empty:
                                    _all_hojas_resumen.append((_hl_ej, _dh_ej_cli))

                        if _all_hojas_resumen:
                            _el_r.append(_sec_header("RESUMEN EJECUTIVO", "#1A1A2E"))
                            _el_r.append(Spacer(1, 0.2*cm))
                            _rej_rows = [["Origen", "Comprado", "Entregado", "Pendiente", "% Ent."]]
                            _tot_c = _tot_e = _tot_p = 0
                            for _hnm, _hdf in _all_hojas_resumen:
                                _hc = _hdf["cantidad_comprada"].sum()
                                _he = _hdf["cant_entregada"].sum()
                                _hp = _hdf["pendiente"].sum()
                                _hpct = f"{_he/_hc*100:.1f}%" if _hc > 0 else "0%"
                                _rej_rows.append([_hnm, f"{_hc:,.0f}", f"{_he:,.0f}", f"{_hp:,.0f}", _hpct])
                                _tot_c += _hc; _tot_e += _he; _tot_p += _hp
                            _rej_rows.append(["TOTAL", f"{_tot_c:,.0f}", f"{_tot_e:,.0f}", f"{_tot_p:,.0f}",
                                              f"{_tot_e/_tot_c*100:.1f}%" if _tot_c > 0 else "0%"])
                            _rej_tbl = Table(_rej_rows, colWidths=[6*cm, 3.5*cm, 3.5*cm, 3.5*cm, 3*cm])
                            _rej_tbl.setStyle(TableStyle([
                                ("BACKGROUND",    (0,0),  (-1,0),  rl_colors.HexColor("#3D4E6B")),
                                ("TEXTCOLOR",     (0,0),  (-1,0),  rl_colors.white),
                                ("BACKGROUND",    (0,-1), (-1,-1), rl_colors.HexColor("#F5A800")),
                                ("FONTNAME",      (0,0),  (-1,0),  "Helvetica-Bold"),
                                ("FONTNAME",      (0,-1), (-1,-1), "Helvetica-Bold"),
                                ("FONTSIZE",      (0,0),  (-1,-1), 9),
                                ("ALIGN",         (1,0),  (-1,-1), "RIGHT"),
                                ("ROWBACKGROUNDS",(0,1),  (-1,-2), [rl_colors.white, rl_colors.HexColor("#F0F4FF")]),
                                ("GRID",          (0,0),  (-1,-1), 0.3, rl_colors.HexColor("#CCCCCC")),
                                ("TOPPADDING",    (0,0),  (-1,-1), 4),
                                ("BOTTOMPADDING", (0,0),  (-1,-1), 4),
                            ]))
                            _el_r.append(_rej_tbl)
                            _el_r.append(Spacer(1, 0.4*cm))

                        # ── SECCIÓN 1: MacroGest ──
                        _df_mg_pdf = df_mg_stored[df_mg_stored["cliente"] == _cli_pdf].copy()
                        if not _df_mg_pdf.empty:
                            _el_r.append(Spacer(1, 0.3*cm))
                            _el_r.append(_sec_header("📋  MacroGest — Pedidos Sin Entregar", "#3D4E6B"))
                            # KPIs
                            _tc_p = _df_mg_pdf["cantidad_comprada"].sum()
                            _te_p = _df_mg_pdf["cant_entregada"].sum()
                            _tp_p = _df_mg_pdf["pendiente"].sum()
                            _kpi_tbl = Table([[
                                Paragraph(f"<b>Comprado:</b> {_tc_p:,.0f}", _sty_r["Normal"]),
                                Paragraph(f"<b>Entregado:</b> {_te_p:,.0f}", _sty_r["Normal"]),
                                Paragraph(f"<b>Pendiente:</b> {_tp_p:,.0f}", _sty_r["Normal"]),
                                Paragraph(f"<b>% Entregado:</b> {(_te_p/_tc_p*100 if _tc_p>0 else 0):.1f}%", _sty_r["Normal"]),
                            ]], colWidths=[4.25*cm]*4)
                            _kpi_tbl.setStyle(TableStyle([
                                ("BACKGROUND", (0,0),(-1,-1), rl_colors.HexColor("#FFF8E7")),
                                ("FONTSIZE",   (0,0),(-1,-1), 9),
                                ("TOPPADDING", (0,0),(-1,-1), 4),
                                ("BOTTOMPADDING",(0,0),(-1,-1),4),
                                ("BOX",        (0,0),(-1,-1), 0.4, rl_colors.HexColor("#F5A800")),
                            ]))
                            _el_r.append(_kpi_tbl)
                            _el_r.append(Spacer(1, 0.2*cm))

                            # Detalle completo fila por fila con TODOS los campos
                            _hdr_mg = ["Producto", "Lote", "Depósito", "Vendedor",
                                       "Pedido", "Comprado", "Entregado", "Pendiente", "% Ent.", "Fecha Pedido"]
                            _rows_mg = []
                            for _, _rr in _df_mg_pdf.sort_values("pendiente", ascending=False).iterrows():
                                _pct = round(_rr.get("cant_entregada",0) / _rr.get("cantidad_comprada",1) * 100, 1) if _rr.get("cantidad_comprada",0) > 0 else 0
                                _rows_mg.append([
                                    Paragraph(str(_rr.get("producto","")), _sty_r["Normal"]),
                                    str(_rr.get("lote","") or "S/L"),
                                    str(_rr.get("deposito","") or ""),
                                    str(_rr.get("vendedor","") or ""),
                                    str(_rr.get("hoja","") or _rr.get("nro_pedido","") or ""),
                                    f'{_rr.get("cantidad_comprada",0):,.0f}',
                                    f'{_rr.get("cant_entregada",0):,.0f}',
                                    f'{_rr.get("pendiente",0):,.0f}',
                                    f'{_pct}%',
                                    str(_rr.get("dia_recibido","") or ""),
                                ])
                            _cw_mg = [5.5*cm, 1.8*cm, 2.5*cm, 2.5*cm, 1.8*cm, 2*cm, 2*cm, 2*cm, 1.2*cm, 2.5*cm]
                            _el_r.append(_tabla(_hdr_mg, _rows_mg, _cw_mg))

                        # ── SECCIONES: otras hojas ──
                        _hojas_pdf = [
                            ("LA CLEMENTINA S.A", "📦  LC / LCAGRO — Entregas",       "#1A6B3C"),
                            ("BAYER DEP55",       "🌿  Bayer DEP55 — Entregas",        "#2E7D32"),
                            ("BAYER DIRECTA",     "🚚  Bayer Directa — Entregas",      "#0277BD"),
                        ]
                        for _hk, _hl, _hcolor in _hojas_pdf:
                            _ck = f"df_ent_cache_{_hk}"
                            _dfh = st.session_state.get(_ck)
                            if _dfh is None:
                                _dfh = obtener_entregas(_hk)
                            if _dfh is None or _dfh.empty:
                                continue
                            _dfh_cli = _dfh[_dfh["cliente"] == _cli_pdf].copy()
                            if _dfh_cli.empty:
                                continue
                            _el_r.append(Spacer(1, 0.3*cm))
                            _el_r.append(_sec_header(_hl, _hcolor))
                            _hdr_h = ["Producto", "Lote", "Depósito", "Vendedor",
                                      "Estado", "Comprado", "Entregado", "Pendiente", "% Ent.", "Fecha"]
                            _rows_h = []
                            for _, _rh in _dfh_cli.sort_values("pendiente", ascending=False).iterrows():
                                _ph = round(_rh.get("cant_entregada",0) / _rh.get("cantidad_comprada",1) * 100, 1) if _rh.get("cantidad_comprada",0) > 0 else 0
                                _rows_h.append([
                                    Paragraph(str(_rh.get("producto","")), _sty_r["Normal"]),
                                    str(_rh.get("lote","") or "S/L"),
                                    str(_rh.get("deposito","") or ""),
                                    str(_rh.get("vendedor","") or ""),
                                    str(_rh.get("estado","") or ""),
                                    f'{_rh.get("cantidad_comprada",0):,.0f}',
                                    f'{_rh.get("cant_entregada",0):,.0f}',
                                    f'{_rh.get("pendiente",0):,.0f}',
                                    f'{_ph}%',
                                    str(_rh.get("dia_recibido","") or ""),
                                ])
                            _cw_h = [5.5*cm, 1.8*cm, 2.5*cm, 2.5*cm, 1.8*cm, 2*cm, 2*cm, 2*cm, 1.2*cm, 2.5*cm]
                            _el_r.append(_tabla(_hdr_h, _rows_h, _cw_h))

                        # ── Footer ──
                        _el_r.append(Spacer(1, 0.8*cm))
                        _el_r.append(Paragraph(
                            f"La Clementina S.A. · San Jorge, Santa Fe · "
                            f"Generado: {now_ar().strftime('%d/%m/%Y %H:%M')} · "
                            f"Sistema de Control de Depósito",
                            _sty_small
                        ))

                        _doc_r.build(_el_r)
                        st.download_button(
                            "⬇️ Descargar PDF Completo",
                            data=_buf_r.getvalue(),
                            file_name=f"resumen_{_cli_pdf.replace(' ','_')}_{now_ar().strftime('%Y%m%d')}.pdf",
                            mime="application/pdf",
                            key="dl_rem_cli_pdf"
                        )

            # ── Comparativa por Vendedor ──────────────────────────────────────
            st.markdown("---")
            st.markdown("#### 👤 Comparativa por Vendedor")
            st.caption("Entregado vs pendiente para cada vendedor según los filtros activos.")
            _vend_mg = df_f_mg.groupby("vendedor").agg(
                Clientes=("cliente","nunique"),
                Comprado=("cantidad_comprada","sum"),
                Entregado=("cant_entregada","sum"),
                Pendiente=("pendiente","sum"),
            ).reset_index().rename(columns={"vendedor":"Vendedor"})
            _vend_mg["% Entregado"] = (_vend_mg["Entregado"] / _vend_mg["Comprado"].replace(0,1) * 100).round(1)
            _vend_mg = _vend_mg.sort_values("Pendiente", ascending=False)
            _vg1, _vg2 = st.columns(2)
            with _vg1:
                st.dataframe(_vend_mg, use_container_width=True, hide_index=True)
            with _vg2:
                if len(_vend_mg) > 0:
                    fig_vm = px.bar(_vend_mg, x="Vendedor", y=["Entregado","Pendiente"],
                                    barmode="stack", title="Entregado vs Pendiente",
                                    color_discrete_map={"Entregado":"#28a745","Pendiente":"#dc3545"},
                                    labels={"value":"Unidades","variable":""})
                    fig_vm.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                    st.plotly_chart(fig_vm, use_container_width=True)

            # ── Tabla cruzada Cliente × Producto ─────────────────────────────
            st.markdown("---")
            with st.expander("🗂️ Tabla cruzada: Cliente × Producto (pendiente)", expanded=False):
                st.caption("Muestra cuánto le falta entregar a cada cliente por producto. Útil para planificar despachos.")
                _cross = df_f_mg[df_f_mg["pendiente"] > 0].pivot_table(
                    index="cliente", columns="producto", values="pendiente",
                    aggfunc="sum", fill_value=0
                )
                if _cross.empty:
                    st.info("Sin pendientes con los filtros actuales.")
                else:
                    _cross["TOTAL"] = _cross.sum(axis=1)
                    _cross = _cross.sort_values("TOTAL", ascending=False)
                    # Semáforo de antigüedad por cliente
                    if "dia_recibido" in df_f_mg.columns:
                        _df_pend_sem = df_f_mg[df_f_mg["pendiente"] > 0].copy()
                        _df_pend_sem["_dias_sem"] = _df_pend_sem["dia_recibido"].apply(dias_desde)
                        _max_dias = _df_pend_sem.groupby("cliente")["_dias_sem"].max()
                        def _sem_cross(d):
                            if d > 60:  return "🔴 >60d"
                            if d > 30:  return "🟡 30-60d"
                            return "🟢 ≤30d"
                        _cross["Estado"] = _cross.index.map(lambda c: _sem_cross(_max_dias.get(c, 0)))
                    st.dataframe(_cross.style.format("{:,.0f}", subset=[c for c in _cross.columns if c not in ("TOTAL","Estado")]).background_gradient(
                        cmap="Reds", subset=[c for c in _cross.columns if c not in ("TOTAL","Estado")]),
                        use_container_width=True)
                    st.download_button("📥 Exportar tabla cruzada",
                                       data=to_excel_bytes(_cross.reset_index(), "Cliente_x_Producto"),
                                       file_name=f"cruzada_{now_ar().strftime('%Y%m%d')}.xlsx")

            st.markdown("---")
            cols_mg = ["dia_recibido","cliente","deposito","producto","cantidad_comprada",
                       "cant_entregada","pendiente","estado","vendedor","rto"]
            cols_mg = [c for c in cols_mg if c in df_f_mg.columns]
            df_show_mg = df_f_mg[cols_mg].rename(columns={
                "dia_recibido":"Fecha","cliente":"Cliente","deposito":"Depósito",
                "producto":"Producto",
                "cantidad_comprada":"Comprado","cant_entregada":"Entregado",
                "pendiente":"Pendiente","estado":"Estado",
                "vendedor":"Vendedor","rto":"N° Pedido",
            })
            st.dataframe(df_show_mg, use_container_width=True, hide_index=True)
            out_mg = io.BytesIO()
            with pd.ExcelWriter(out_mg, engine="openpyxl") as w:
                resumen_mg.to_excel(w, index=False, sheet_name="Resumen_Producto")
                df_show_mg.to_excel(w, index=False, sheet_name="Detalle")
            st.download_button(
                "📥 Exportar Sin Entregar (.xlsx)",
                data=out_mg.getvalue(),
                file_name=f"sin_entregar_mg_{now_ar().strftime('%Y%m%d')}.xlsx",
            )
            st.markdown("---")
            with st.expander("✏️ Registrar entrega o marcar como completado", expanded=False):
                st.caption("Actualizá el estado de un pedido directamente desde acá.")
                if df_f_mg.empty:
                    st.info("No hay registros con los filtros actuales.")
                else:
                    pedidos_disp = df_f_mg[df_f_mg["rto"].replace("","").notna()]["rto"].unique().tolist()
                    pedidos_disp = [p for p in pedidos_disp if p and str(p).strip()]
                    if pedidos_disp:
                        rto_sel = st.selectbox("N° Pedido a actualizar", pedidos_disp, key="mg_rto_sel",
                                               help="Seleccioná el número de pedido a modificar")
                        row_sel = df_f_mg[df_f_mg["rto"] == rto_sel]
                        if not row_sel.empty:
                            r0 = row_sel.iloc[0]
                            st.write(f"**Cliente:** {r0['cliente']} | **Producto:** {r0['producto']} | "
                                     f"**Pendiente actual:** {r0['pendiente']:,.1f}")
                            ua1, ua2 = st.columns(2)
                            with ua1:
                                nueva_entrega = st.number_input(
                                    "Cantidad entregada ahora", min_value=0.0,
                                    max_value=float(r0["pendiente"]) if r0["pendiente"] > 0 else 9999.0,
                                    step=1.0, key="mg_nueva_ent",
                                    help="Ingresá la cantidad que se acaba de entregar"
                                )
                                if st.button("📦 Registrar entrega parcial", key="mg_btn_parcial",
                                             help="Descuenta la cantidad del pendiente y genera movimiento en stock"):
                                    if nueva_entrega > 0:
                                        conn = conectar_db()
                                        conn.execute("""
                                            UPDATE entregas SET
                                                cant_entregada = cant_entregada + ?,
                                                pendiente = MAX(0, pendiente - ?),
                                                confirmada = 1,
                                                fecha_confirmacion = ?,
                                                usuario_confirmacion = ?
                                            WHERE hoja='MACROGEST' AND rto=?
                                        """, (nueva_entrega, nueva_entrega,
                                              now_ar().strftime("%d/%m/%Y %H:%M"),
                                              usuario_actual(), rto_sel))
                                        # Descontar del stock
                                        _id_prod_mg = conn.execute(
                                            "SELECT id_producto FROM productos WHERE nombre=?",
                                            (r0["producto"],)
                                        ).fetchone()
                                        if _id_prod_mg:
                                            conn.execute("""INSERT INTO movimientos
                                                (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                                 referencia,deposito,origen,usuario,observaciones)
                                                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                                (now_ar().strftime("%d/%m/%Y %H:%M"), "Salida",
                                                 _id_prod_mg[0], nueva_entrega,
                                                 safe_str(r0.get("lote","S/L")) or "S/L",
                                                 f"Entrega MG pedido {rto_sel}",
                                                 safe_str(r0.get("deposito","")) or "",
                                                 "entrega_mg", usuario_actual(),
                                                 f"Cliente: {r0['cliente']}"))
                                        conn.commit()
                                        # Remito PDF
                                        _rem_mg = b""
                                        if PDF_AVAILABLE:
                                            _prod_mg_list = obtener_productos_completo()
                                            _uni_mg = ""
                                            if not _prod_mg_list.empty:
                                                _row_mg = _prod_mg_list[_prod_mg_list["nombre"]==r0["producto"]]
                                                _uni_mg = _row_mg.iloc[0]["unidad"] if not _row_mg.empty else ""
                                            _rem_mg = generar_remito_pdf(
                                                numero=f"MG-{rto_sel}",
                                                cliente=r0["cliente"],
                                                deposito=safe_str(r0.get("deposito","")),
                                                items=[{"producto":r0["producto"],"lote":safe_str(r0.get("lote","S/L")),
                                                        "cantidad":nueva_entrega,"unidad":_uni_mg}],
                                                usuario=usuario_actual(),
                                                observaciones=f"Pedido MacroGest {rto_sel}"
                                            )
                                        conn.close()
                                        limpiar_cache()
                                        st.toast(f"✅ {nueva_entrega:,.1f} unidades registradas y descontadas del stock.")
                                        if _rem_mg:
                                            st.download_button("🖨️ Descargar Remito PDF",
                                                               data=_rem_mg,
                                                               file_name=f"remito_mg_{rto_sel}.pdf",
                                                               mime="application/pdf",
                                                               key="dl_rem_mg")
                                        st.rerun(scope="app")
                                    else:
                                        st.warning("Ingresá una cantidad mayor a cero.")
                            with ua2:
                                st.write("")  # spacer
                                if st.button("✅ Marcar pedido como COMPLETADO", key="mg_btn_comp",
                                             type="primary",
                                             help="Cierra el pedido poniendo pendiente=0 y estado=ENTREGADO"):
                                    conn = conectar_db()
                                    _pend_comp = float(r0.get("pendiente", 0))
                                    conn.execute("""
                                        UPDATE entregas SET pendiente=0, estado='ENTREGADO',
                                            cant_entregada=cantidad_comprada,
                                            confirmada=1, fecha_confirmacion=?, usuario_confirmacion=?
                                        WHERE hoja='MACROGEST' AND rto=?
                                    """, (now_ar().strftime("%d/%m/%Y %H:%M"), usuario_actual(), rto_sel))
                                    # Descontar pendiente restante del stock
                                    if _pend_comp > 0:
                                        _id_pc = conn.execute(
                                            "SELECT id_producto FROM productos WHERE nombre=?",
                                            (r0["producto"],)
                                        ).fetchone()
                                        if _id_pc:
                                            conn.execute("""INSERT INTO movimientos
                                                (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                                 referencia,deposito,origen,usuario,observaciones)
                                                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                                (now_ar().strftime("%d/%m/%Y %H:%M"), "Salida",
                                                 _id_pc[0], _pend_comp,
                                                 safe_str(r0.get("lote","S/L")) or "S/L",
                                                 f"Completar MG pedido {rto_sel}",
                                                 safe_str(r0.get("deposito","")) or "",
                                                 "entrega_mg", usuario_actual(),
                                                 f"Completar entrega — Cliente: {r0['cliente']}"))
                                    conn.commit(); conn.close()
                                    limpiar_cache()
                                    st.toast(f"✅ Pedido {rto_sel} marcado como completado y stock descontado.")
                                    st.rerun(scope="app")
                    else:
                        st.info("Los registros filtrados no tienen N° de pedido asignado. "
                                "Podés usar 'cliente+producto' para identificarlos.")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 12 — LISTA DE PRECIOS
# ═══════════════════════════════════════════════════════════════════════════════
@st.fragment
def _render_tab12():
    st.subheader("🏷️ Lista de Precios 2026")
    st.caption("Importá la lista de precios de MacroGest. Los precios quedan guardados y se pueden mapear automáticamente al stock para valorizar el inventario.")

    # ── Importar ──────────────────────────────────────────────────────────────
    with st.expander("📂 Importar Lista de Precios (.xlsx)", expanded=False):
        arch_lp = st.file_uploader("Archivo lista de precios", type=["xlsx","xls","csv"], key="up_lista_precios")
        if arch_lp:
            try:
                _df_lp = pd.read_excel(arch_lp) if not arch_lp.name.endswith(".csv") else pd.read_csv(arch_lp)
                _df_lp.columns = [str(c).strip() for c in _df_lp.columns]
                _col_map_lp = {
                    "Rubro":"rubro","RUBRO":"rubro",
                    "Producto":"producto","PRODUCTO":"producto","Descripcion":"producto",
                    "UM":"um","Unidad":"um","U.M.":"um",
                    "Contado":"precio_contado","CONTADO":"precio_contado","Precio Contado":"precio_contado",
                    "P Vta":"precio_vta","Precio Vta":"precio_vta","P. VTA":"precio_vta","PVta":"precio_vta",
                    "Financiación":"financiacion","Financiacion":"financiacion","FINANCIACION":"financiacion",
                }
                _df_lp.rename(columns={k:v for k,v in _col_map_lp.items() if k in _df_lp.columns}, inplace=True)
                for _req in ["producto","precio_contado"]:
                    if _req not in _df_lp.columns:
                        st.error(f"Columna requerida no encontrada: `{_req}`. Columnas disponibles: {list(_df_lp.columns)}")
                        st.stop()
                _df_lp = _df_lp[_df_lp["producto"].apply(lambda x: bool(safe_str(x)))]
                _n_rub = _df_lp["rubro"].nunique() if "rubro" in _df_lp.columns else "?"
                st.markdown(f"**{len(_df_lp)} productos** · {_n_rub} rubros detectados")
                st.dataframe(_df_lp.head(15), use_container_width=True, hide_index=True)
                st.caption("Preview — primeros 15 registros")
                if st.button("✅ Confirmar importación", type="primary", key="conf_lp"):
                    _ts_lp = now_ar().strftime("%d/%m/%Y %H:%M")
                    lp_batch = [
                        (safe_str(r.get("rubro","")), safe_str(r.get("producto","")),
                         safe_str(r.get("um","")), safe_float(r.get("precio_contado",0)),
                         safe_float(r.get("precio_vta",0)), safe_str(r.get("financiacion","")), _ts_lp)
                        for _, r in _df_lp.iterrows() if safe_str(r.get("producto",""))
                    ]
                    conn = conectar_db()
                    conn.execute("DELETE FROM lista_precios")
                    conn.cursor().executemany("""INSERT INTO lista_precios
                        (rubro,producto,um,precio_contado,precio_vta,financiacion,fecha_carga)
                        VALUES (?,?,?,?,?,?,?)""", lp_batch)
                    conn.commit(); conn.close()
                    # Registrar historial de precios
                    for _item_lp in lp_batch:
                        if _item_lp[3] > 0:  # precio_contado
                            registrar_cambio_precio(_item_lp[1], _item_lp[3], "USD", usuario_actual())
                    limpiar_cache()
                    st.success(f"✅ {len(lp_batch)} precios importados.")
                    st.rerun(scope="app")
            except Exception as _ex_lp:
                st.error(f"Error: {_ex_lp}")

    # ── Datos cargados ────────────────────────────────────────────────────────
    df_lp = obtener_lista_precios()

    if df_lp.empty:
        st.info("Sin datos. Importá un archivo arriba.")
    else:
        _lp_ult = df_lp["fecha_carga"].iloc[0] if ("fecha_carga" in df_lp.columns and not df_lp.empty) else ""
        if _lp_ult: st.caption(f"🕐 Última carga: **{_lp_ult}**")

        # KPIs
        _lk1, _lk2, _lk3, _lk4 = st.columns(4)
        with _lk1: st.metric("Productos",       len(df_lp))
        with _lk2: st.metric("Rubros",          df_lp["rubro"].nunique())
        with _lk3: st.metric("Precio mín. USD", f"{df_lp['precio_contado'].min():.2f}")
        with _lk4: st.metric("Precio máx. USD", f"{df_lp['precio_contado'].max():.2f}")

        st.markdown("---")

        # Filtros
        _lf1, _lf2, _lf3 = st.columns(3)
        with _lf1:
            rubros_lp = ["Todos"] + sorted(df_lp["rubro"].dropna().unique().tolist())
            f_rubro_lp = st.selectbox("Rubro", rubros_lp, key="f_rubro_lp")
        with _lf2:
            busq_lp = st.text_input("🔍 Buscar producto", key="busq_lp")
        with _lf3:
            orden_lp = st.selectbox("Ordenar por", ["Rubro / Producto","Mayor precio","Menor precio"], key="ord_lp")

        _lp_mask = pd.Series([True] * len(df_lp), index=df_lp.index)
        if f_rubro_lp != "Todos": _lp_mask &= df_lp["rubro"] == f_rubro_lp
        if busq_lp: _lp_mask &= df_lp["producto"].fillna("").str.lower().str.contains(busq_lp.lower(), na=False)
        df_lp_f = df_lp[_lp_mask].copy()
        if orden_lp == "Mayor precio":   df_lp_f = df_lp_f.sort_values("precio_contado", ascending=False)
        elif orden_lp == "Menor precio": df_lp_f = df_lp_f.sort_values("precio_contado", ascending=True)

        st.dataframe(
            df_lp_f[["rubro","producto","um","precio_contado","precio_vta","financiacion"]]
            .rename(columns={
                "rubro":"Rubro","producto":"Producto","um":"UM",
                "precio_contado":"Contado USD","precio_vta":"P.Vta USD","financiacion":"Financiación"
            }),
            use_container_width=True, hide_index=True
        )
        st.caption(f"Mostrando {len(df_lp_f)} de {len(df_lp)} productos")

        # Gráfico por rubro
        with st.expander("📊 Gráfico de precios por rubro", expanded=False):
            _fig_rub = px.box(
                df_lp[df_lp["precio_contado"] > 0],
                x="rubro", y="precio_contado",
                title="Distribución de precios por rubro (USD Contado)",
                color="rubro", labels={"precio_contado":"Precio USD","rubro":"Rubro"}
            )
            _fig_rub.update_layout(height=380, showlegend=False, margin=dict(l=0,r=0,t=40,b=80))
            _fig_rub.update_xaxes(tickangle=30)
            st.plotly_chart(_fig_rub, use_container_width=True)

        st.download_button("📥 Exportar lista filtrada (.xlsx)",
                           data=to_excel_bytes(
                               df_lp_f[["rubro","producto","um","precio_contado","precio_vta","financiacion"]]
                               .rename(columns={"rubro":"Rubro","producto":"Producto","um":"UM",
                                                "precio_contado":"Contado USD","precio_vta":"P.Vta USD",
                                                "financiacion":"Financiación"}),
                               "Lista_Precios"),
                           file_name=f"lista_precios_{now_ar().strftime('%Y%m%d')}.xlsx")

        # ── Mapeo automático al stock ─────────────────────────────────────────
        st.markdown("---")
        st.write("### 🔗 Mapear precios al stock")
        st.caption("Cruza los nombres de la lista de precios con los productos en stock y actualiza el precio unitario en Valorización.")

        _mc1, _mc2 = st.columns([2,1])
        with _mc1:
            st.info("El mapeo busca primero coincidencia **exacta** y luego **parcial** (primeros 15 caracteres). "
                    "Después del mapeo, los precios aparecen automáticamente en **💲 Valorización**.")
        with _mc2:
            if st.button("🔗 Ejecutar mapeo automático", type="primary", key="btn_mapeo_lp"):
                prod_db = obtener_productos_completo()
                if prod_db.empty:
                    st.warning("Sin productos en stock para mapear.")
                else:
                    conn = conectar_db()
                    mapeados = sin_match = 0
                    no_match_list = []
                    for _, lp_row in df_lp.iterrows():
                        nom_lp = safe_str(lp_row["producto"]).upper().strip()
                        match = prod_db[prod_db["nombre"].str.upper().str.strip() == nom_lp]
                        if match.empty and len(nom_lp) >= 5:
                            match = prod_db[prod_db["nombre"].str.upper().str.contains(nom_lp[:15], na=False)]
                        if not match.empty:
                            conn.execute("UPDATE productos SET precio_unitario=?, moneda_precio='USD' WHERE nombre=?",
                                         (float(lp_row["precio_contado"]), match.iloc[0]["nombre"]))
                            mapeados += 1
                        else:
                            sin_match += 1
                            no_match_list.append(safe_str(lp_row["producto"]))
                    conn.commit(); conn.close()
                    limpiar_cache()
                    st.success(f"✅ {mapeados} productos mapeados correctamente.")
                    if sin_match > 0:
                        st.warning(f"⚠️ {sin_match} productos sin coincidencia en stock.")
                        with st.expander("Ver productos sin match"):
                            st.write(no_match_list)
                    st.rerun(scope="app")

        # ── Historial de Precios ──────────────────────────────────────────────
        st.markdown("---")
        with st.expander("📈 Historial de cambios de precio por producto", expanded=False):
            _hp_prod = st.selectbox("Producto", ["Todos"] + sorted(df_lp["producto"].dropna().unique().tolist()),
                                    key="hp_prod_sel")
            _df_hp = obtener_historial_precios(_hp_prod if _hp_prod != "Todos" else "")
            if _df_hp.empty:
                st.info("Sin historial aún. Los cambios se registran cada vez que se importa una lista.")
            else:
                _fig_hp = px.line(
                    _df_hp.sort_values("fecha_hora"),
                    x="fecha_hora", y="precio",
                    color="producto" if _hp_prod == "Todos" else None,
                    markers=True, title="Evolución de precio",
                    labels={"precio":"Precio","fecha_hora":"Fecha"}
                )
                _fig_hp.update_layout(height=280, margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(_fig_hp, use_container_width=True)
                st.dataframe(_df_hp.rename(columns={
                    "fecha_hora":"Fecha","producto":"Producto",
                    "precio":"Precio","moneda":"Moneda","usuario":"Usuario"
                }), use_container_width=True, hide_index=True)

        # ── Presupuestador ────────────────────────────────────────────────────
        st.markdown("---")
        st.write("### 💼 Presupuestador")
        st.caption("Armá un presupuesto para un cliente con productos y precios de lista. Generá el PDF listo para enviar.")
        _pres_lp = obtener_lista_precios()
        _pres_pf = obtener_productos_completo()
        _src_prods_p = sorted(_pres_lp["producto"].dropna().unique().tolist() if not _pres_lp.empty
                              else _pres_pf["nombre"].dropna().unique().tolist())

        _pp1, _pp2 = st.columns(2)
        with _pp1: _pres_cliente = st.text_input("Cliente", key="pres_cliente")
        with _pp2: _pres_obs     = st.text_input("Observaciones (opcional)", key="pres_obs")

        _pit1, _pit2, _pit3 = st.columns([3, 1, 1])
        with _pit1:
            _p_sel = st.selectbox("Producto", _src_prods_p, key="pres_item_prod")
        with _pit2:
            _p_cant = st.number_input("Cantidad", min_value=0.01, value=1.0, step=1.0, key="pres_item_cant")
        with _pit3:
            _p_sug = 0.0
            if not _pres_lp.empty:
                _lpm = _pres_lp[_pres_lp["producto"] == _p_sel]
                if not _lpm.empty: _p_sug = float(_lpm.iloc[0].get("precio_contado", 0))
            _p_precio = st.number_input("Precio USD", min_value=0.0, value=_p_sug, step=0.01, key="pres_item_precio")

        if "pres_items" not in st.session_state:
            st.session_state["pres_items"] = []

        _bc1, _bc2 = st.columns(2)
        with _bc1:
            if st.button("➕ Agregar ítem", key="btn_pres_add"):
                st.session_state["pres_items"].append(
                    {"producto": _p_sel, "cantidad": _p_cant, "precio": _p_precio, "moneda": "USD"}
                )
                st.rerun(scope="app")
        with _bc2:
            if st.button("🗑️ Limpiar", key="btn_pres_clear"):
                st.session_state["pres_items"] = []
                st.rerun(scope="app")

        _items_now = st.session_state.get("pres_items", [])
        if _items_now:
            _df_it = pd.DataFrame(_items_now)
            _df_it["Subtotal"] = _df_it["cantidad"] * _df_it["precio"]
            st.dataframe(_df_it.rename(columns={"producto":"Producto","cantidad":"Cantidad",
                                                 "precio":"Precio","moneda":"Moneda","Subtotal":"Subtotal USD"}),
                         use_container_width=True, hide_index=True)
            st.metric("Total presupuesto (USD)", f"${_df_it['Subtotal'].sum():,.2f}")
            if PDF_AVAILABLE:
                if st.button("📄 Generar PDF", type="primary", key="btn_pres_pdf"):
                    _pbytes = generar_presupuesto_pdf(_pres_cliente, _items_now, usuario_actual(), _pres_obs)
                    if _pbytes:
                        st.download_button("⬇️ Descargar Presupuesto PDF", data=_pbytes,
                                           file_name=f"presupuesto_{now_ar().strftime('%Y%m%d')}.pdf",
                                           mime="application/pdf")
            else:
                st.caption("PDF: `pip install reportlab`")
        else:
            st.caption("Agregá productos para armar el presupuesto.")

with tab10:
    if _tab_abierta(tab10): _render_tab10()

with tab11:
    if _tab_abierta(tab11): _render_tab11()

with tab12:
    if _tab_abierta(tab12): _render_tab12()

# ── Función global cacheada para trazabilidad ─────────────────────────────────
@st.cache_data(ttl=1800, show_spinner=False)
def obtener_trazabilidad_completa():
    conn = conectar_db()
    df = _rsql("""
        SELECT m.id_movimiento, m.fecha_hora, m.tipo_movimiento,
               p.nombre producto, p.codigo, p.unidad,
               m.cantidad, m.lote, m.deposito,
               m.referencia, m.origen, m.usuario,
               COALESCE(m.anulado,0) anulado
        FROM movimientos m
        JOIN productos p ON m.id_producto = p.id_producto
        ORDER BY m.fecha_hora DESC
    """, conn)
    conn.close()
    if df.empty:
        return df
    df["lote"] = df["lote"].fillna("S/L").astype(str).str.strip()
    df["lote"] = df["lote"].replace({"": "S/L", "nan": "S/L"})
    df["cantidad"] = pd.to_numeric(df["cantidad"], errors="coerce").fillna(0)
    df["neta"] = df.apply(
        lambda r: r["cantidad"] if r["tipo_movimiento"] == "Entrada" else -r["cantidad"], axis=1
    )
    return df

# ═══════════════════════════════════════════════════════════════════════════════
# TAB TRAZABILIDAD
# ═══════════════════════════════════════════════════════════════════════════════

@st.fragment
def _render_tab_traz():
    st.subheader("🔍 Trazabilidad de Lotes y Movimientos")

    # ── Importar ventas MacroGest para trazabilidad ───────────────────────────
    with st.expander("📂 Importar ventas MacroGest (trazabilidad por lote/serie)", expanded=False):
        st.caption("Subí el reporte de ventas de MacroGest. La columna **serie** se usa como número de lote.")
        _arch_traza = st.file_uploader("Archivo MacroGest (.xlsx/.csv)", type=["xlsx","xls","csv"], key="up_traza_mg")
        if _arch_traza:
            try:
                _arch_traza.seek(0)
                _df_traza_raw = pd.read_excel(_arch_traza) if _arch_traza.name.endswith(("xlsx","xls")) else pd.read_csv(_arch_traza)
                _df_traza_raw.columns = [str(c).strip().lower().replace(" ","_") for c in _df_traza_raw.columns]

                def _n(s): return pd.to_numeric(s, errors="coerce").fillna(0.0)

                _df_mg_traza = pd.DataFrame({
                    "fecha_hora":       pd.to_datetime(_df_traza_raw.get("fecha", pd.Series(dtype=str)), errors="coerce").dt.strftime("%Y-%m-%d").fillna(""),
                    "tipo_movimiento":  "Salida",
                    "producto":         _df_traza_raw.get("descripcion", pd.Series(dtype=str)).astype(str).str.strip(),
                    "cantidad":         _n(_df_traza_raw.get("cantidad", pd.Series(dtype=float))),
                    "lote":             _df_traza_raw.get("serie", pd.Series(dtype=str)).astype(str).str.strip().replace({"nan":"S/L","":"S/L"}),
                    "deposito":         _df_traza_raw.get("deposito", pd.Series(dtype=str)).astype(str).str.strip(),
                    "referencia":       _df_traza_raw.get("numero", pd.Series(dtype=str)).astype(str).str.strip()
                                        + " | " + _df_traza_raw.get("denominacion", pd.Series(dtype=str)).astype(str).str.strip(),
                    "origen":           "MacroGest",
                    "usuario":          _df_traza_raw.get("viajante", pd.Series(dtype=str)).astype(str).str.strip(),
                })
                _df_mg_traza = _df_mg_traza[_df_mg_traza["producto"].str.len() > 0].reset_index(drop=True)

                st.markdown(f"**{len(_df_mg_traza)} registros** · {_df_mg_traza['producto'].nunique()} productos · {_df_mg_traza['lote'].nunique()} lotes")
                st.dataframe(_df_mg_traza[["fecha_hora","tipo_movimiento","producto","lote","cantidad","deposito","referencia"]].head(20),
                             use_container_width=True, hide_index=True)
                st.caption("Preview — primeros 20 registros")

                if st.button("✅ Importar como movimientos de Salida", type="primary", key="btn_imp_traza"):
                    _conn_t = conectar_db()
                    # Buscar id_producto para cada producto
                    _prods_uniq = _df_mg_traza["producto"].unique().tolist()
                    _ph_list = ",".join(["%s" if IS_POSTGRES else "?"] * len(_prods_uniq))
                    _id_map_df = _rsql(f"SELECT id_producto, nombre FROM productos WHERE nombre IN ({_ph_list})",
                                       _conn_t, params=_prods_uniq)
                    _id_map = dict(zip(_id_map_df["nombre"], _id_map_df["id_producto"])) if not _id_map_df.empty else {}

                    _mov_batch = []
                    for _, _r in _df_mg_traza.iterrows():
                        _pid = _id_map.get(_r["producto"])
                        if _pid is None:
                            continue
                        _mov_batch.append((
                            _r["fecha_hora"], _r["tipo_movimiento"], _pid,
                            _r["cantidad"], _r["lote"], _r["referencia"],
                            str(_r["deposito"]), _r["origen"], _r["usuario"]
                        ))

                    if _mov_batch:
                        _assert_pg(_conn_t)
                        if _conn_t._pg:
                            from psycopg2.extras import execute_values as _ev
                            _ev(_conn_t._raw.cursor(),
                                """INSERT INTO movimientos
                                   (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                    referencia,deposito,origen,usuario)
                                   VALUES %s""", _mov_batch)
                        else:
                            _conn_t.cursor().executemany(
                                """INSERT INTO movimientos
                                   (fecha_hora,tipo_movimiento,id_producto,cantidad,lote,
                                    referencia,deposito,origen,usuario)
                                   VALUES (?,?,?,?,?,?,?,?,?)""", _mov_batch)
                        _conn_t.commit()
                        _conn_t.close()
                        _sin_prod = len(_df_mg_traza) - len(_mov_batch)
                        obtener_trazabilidad_completa.clear()
                        st.success(f"✅ {len(_mov_batch)} movimientos importados." +
                                   (f" ({_sin_prod} omitidos por producto no encontrado en stock)" if _sin_prod else ""))
                        st.rerun(scope="app")
                    else:
                        st.warning("Ningún producto del archivo coincide con los registrados en stock.")
            except Exception as _ex:
                st.error(f"Error leyendo archivo: {_ex}")

    st.markdown("---")

    # ── Cargar datos base (cacheado globalmente) ───────────────────────────────
    df_traz = obtener_trazabilidad_completa()

    if df_traz.empty:
        st.warning("Sin datos. Importá el stock primero.")
        st.stop()

    df_traz["neta"] = df_traz.apply(
        lambda r: r["cantidad"] if r["tipo_movimiento"] == "Entrada" else -r["cantidad"], axis=1
    )

    # ── Filtros de búsqueda ────────────────────────────────────────────────────
    st.markdown("### 🔎 Buscar")
    _tc1, _tc2 = st.columns(2)
    with _tc1:
        _t_prod = st.selectbox("Producto", ["Todos"] + sorted(df_traz["producto"].unique().tolist()), key="traz_prod")
    with _tc2:
        _lotes_disp = sorted(df_traz["lote"].unique().tolist())
        _t_lote = st.selectbox("Lote / Serie", ["Todos"] + _lotes_disp, key="traz_lote")

    # Extraer clientes únicos desde campo referencia (formato: "NROFACTURA | CLIENTE")
    try:
        _refs = df_traz["referencia"].astype(str).str.split("|", n=1, expand=True)
        if _refs.shape[1] > 1:
            _clientes_mg = sorted({x.strip() for x in _refs[1].dropna() if x.strip() and x.strip() != "nan"})
        else:
            _clientes_mg = []
    except Exception:
        _clientes_mg = []

    _tc3, _tc4, _tc5 = st.columns(3)
    with _tc3:
        _t_cli = st.selectbox("Cliente (MacroGest)", ["Todos"] + _clientes_mg, key="traz_cli")
    with _tc4:
        _t_dep = st.selectbox("Depósito", ["Todos"] + sorted(df_traz["deposito"].dropna().unique().tolist()), key="traz_dep")
    with _tc5:
        _t_texto = st.text_input("Texto libre (producto, lote, cliente...)", key="traz_texto")

    # ── Aplicar filtros ────────────────────────────────────────────────────────
    df_f = df_traz[df_traz["anulado"] == 0].copy()
    if _t_prod != "Todos":
        df_f = df_f[df_f["producto"] == _t_prod]
    if _t_lote != "Todos":
        df_f = df_f[df_f["lote"] == _t_lote]
    if _t_dep != "Todos":
        df_f = df_f[df_f["deposito"].astype(str) == str(_t_dep)]
    if _t_cli != "Todos":
        df_f = df_f[df_f["referencia"].astype(str).str.contains(_t_cli, case=False, na=False)]
    if _t_texto:
        _mask = (
            df_f["producto"].str.contains(_t_texto, case=False, na=False) |
            df_f["lote"].str.contains(_t_texto, case=False, na=False) |
            df_f["referencia"].astype(str).str.contains(_t_texto, case=False, na=False)
        )
        df_f = df_f[_mask]

    st.markdown(f"**{len(df_f)} movimientos encontrados**")

    # ── Resumen por producto+lote ──────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 📦 Stock actual por Producto / Lote / Depósito")
    if not df_f.empty:
        _resumen = (df_f.groupby(["producto", "lote", "deposito"])["neta"]
                    .sum().reset_index()
                    .rename(columns={"neta": "Stock Actual"}))
        _resumen = _resumen[_resumen["Stock Actual"] != 0].sort_values(
            ["producto", "lote", "deposito"]
        )
        if not _resumen.empty:
            st.dataframe(_resumen, use_container_width=True, hide_index=True)
        else:
            st.info("Stock neto cero para la selección.")

    # ── Timeline de movimientos ────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 📋 Línea de vida — Movimientos detallados")
    if not df_f.empty:
        _cols_show = ["fecha_hora", "tipo_movimiento", "producto", "lote",
                      "deposito", "cantidad", "referencia", "usuario"]
        _df_show = df_f[_cols_show].copy()
        _df_show.columns = ["Fecha", "Tipo", "Producto", "Lote",
                             "Depósito", "Cantidad", "Referencia", "Usuario"]
        _df_show = _df_show.sort_values("Fecha", ascending=False)

        st.dataframe(
            _df_show,
            use_container_width=True,
            hide_index=True,
            height=400,
            column_config={
                "Tipo": st.column_config.TextColumn("Tipo"),
            }
        )

    # ── Entregas por cliente (si hay filtro de producto o lote) ───────────────
    if _t_prod != "Todos" or _t_lote != "Todos":
        st.markdown("---")
        st.markdown("### 🚚 Entregas registradas a clientes")
        try:
            _conn_ent = conectar_db()
            _ent_sql = "SELECT fecha_pedido, cliente, producto, lote, cant_entregada, deposito FROM entregas WHERE 1=1"
            _ent_params = []
            if _t_prod != "Todos":
                _ent_sql += f" AND producto = {'%s' if IS_POSTGRES else '?'}"
                _ent_params.append(_t_prod)
            if _t_lote != "Todos":
                _ent_sql += f" AND lote = {'%s' if IS_POSTGRES else '?'}"
                _ent_params.append(_t_lote)
            _ent_sql += " ORDER BY fecha_pedido DESC"
            _df_ent = _rsql(_ent_sql, _conn_ent, params=_ent_params if _ent_params else None)
            _conn_ent.close()
            if not _df_ent.empty:
                st.dataframe(_df_ent, use_container_width=True, hide_index=True)
            else:
                st.info("Sin entregas registradas para este filtro.")
        except Exception as _e:
            st.info(f"No se pudieron cargar entregas: {_e}")

    # ── Exportar ───────────────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 📥 Exportar trazabilidad")
    _ec1, _ec2 = st.columns(2)
    with _ec1:
        if not df_f.empty:
            _xlsx_traz = to_excel_bytes(df_f[[
                "fecha_hora","tipo_movimiento","producto","codigo","lote",
                "deposito","cantidad","referencia","usuario"
            ]].rename(columns={
                "fecha_hora":"Fecha","tipo_movimiento":"Tipo","producto":"Producto",
                "codigo":"Código","lote":"Lote","deposito":"Depósito",
                "cantidad":"Cantidad","referencia":"Referencia","usuario":"Usuario"
            }), "Trazabilidad")
            st.download_button(
                "📊 Descargar Excel",
                data=_xlsx_traz,
                file_name=f"trazabilidad_{now_ar().strftime('%Y%m%d_%H%M')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_traz_xlsx"
            )
    with _ec2:
        if PDF_AVAILABLE and not df_f.empty:
            try:
                _buf_pdf = io.BytesIO()
                _doc = SimpleDocTemplate(_buf_pdf, pagesize=landscape(A4),
                                         leftMargin=1*cm, rightMargin=1*cm,
                                         topMargin=1.5*cm, bottomMargin=1*cm)
                _styles = getSampleStyleSheet()
                _elems = []
                _elems.append(Paragraph(
                    f"Trazabilidad — La Clementina S.A. — {now_ar().strftime('%d/%m/%Y %H:%M')}",
                    _styles["Heading2"]
                ))
                _elems.append(Spacer(1, 0.3*cm))
                _pdf_df = df_f[["fecha_hora","tipo_movimiento","producto","lote",
                                 "deposito","cantidad","referencia"]].head(500)
                _pdf_df.columns = ["Fecha","Tipo","Producto","Lote","Depósito","Cantidad","Referencia"]
                _data_pdf = [list(_pdf_df.columns)] + _pdf_df.values.tolist()
                _tbl = Table(_data_pdf, repeatRows=1)
                _tbl.setStyle(TableStyle([
                    ("BACKGROUND",  (0,0), (-1,0),  rl_colors.HexColor("#1B5E20")),
                    ("TEXTCOLOR",   (0,0), (-1,0),  rl_colors.white),
                    ("FONTSIZE",    (0,0), (-1,-1), 7),
                    ("GRID",        (0,0), (-1,-1), 0.3, rl_colors.grey),
                    ("ROWBACKGROUNDS", (0,1), (-1,-1), [rl_colors.white, rl_colors.HexColor("#F1F8E9")]),
                ]))
                _elems.append(_tbl)
                _doc.build(_elems)
                _buf_pdf.seek(0)
                st.download_button(
                    "📄 Descargar PDF",
                    data=_buf_pdf,
                    file_name=f"trazabilidad_{now_ar().strftime('%Y%m%d_%H%M')}.pdf",
                    mime="application/pdf",
                    key="dl_traz_pdf"
                )
            except Exception as _ep:
                st.caption(f"PDF no disponible: {_ep}")
        elif not PDF_AVAILABLE:
            st.caption("PDF no disponible (reportlab no instalado)")

with tab_traz:
    if _tab_abierta(tab_traz): _render_tab_traz()

# ═══════════════════════════════════════════════════════════════════════════════
# TAB FICHAS DE PRODUCTOS
# ═══════════════════════════════════════════════════════════════════════════════

# Datos iniciales para pre-cargar (principio_activo, para_que_sirve, cultivos, dosis)
_FICHAS_INICIALES = {
    "2 4  D ETHIL EXIL X 20 LTS (LV89 - TORNADO)":     ("2,4-D éster etilhexílico",    "Herbicida hormonal postemergente para control de latifoliadas",            "Soja, Maíz, Trigo, Girasol", "0,5-1,5 L/ha"),
    "2 4 D MICRO EMULSION 30% (PAMPA/BANDA AZUL)":      ("2,4-D microemulsión",          "Herbicida postemergente para latifoliadas en cereales",                   "Trigo, Maíz",                 "1,0-2,0 L/ha"),
    "2 4 D POWERSPRAY LV X 20 LTS":                     ("2,4-D LV",                     "Herbicida baja volatilidad para latifoliadas postemergentes",             "Soja, Maíz, Trigo",           "0,5-1,5 L/ha"),
    "2 4-D ENLIST CORTEVA X 20 LTS":                    ("2,4-D colina (Enlist)",        "Herbicida para soja Enlist, baja volatilidad y deriva reducida",          "Soja Enlist",                 "1,0-2,0 L/ha"),
    "2 4-D NO VOLATIL (DEDALO ELITE - RAMEX)":          ("2,4-D sal amina",              "Herbicida postemergente no volátil para latifoliadas",                   "Maíz, Trigo, Girasol",        "1,0-2,0 L/ha"),
    "ABAMECTINA 3.6% X 5":                              ("Abamectina 3,6%",              "Insecticida/acaricida para trips, arañuela y orugas en soja",            "Soja, Maíz",                  "200-300 cc/ha"),
    "ACCELERON CEREALES":                               ("Metalaxil + Fludioxonil + Tiametoxam", "Curasemilla fungicida + insecticida para cereales de invierno",  "Trigo",                       "Según dosis de semilla"),
    "ACTELLIC PLUS PACK 2x1":                           ("Pirimifós metil + Deltametrina", "Insecticida para control de plagas de granos almacenados",             "Almacenamiento",              "Según etiqueta"),
    "ADENGO X 5":                                       ("Isoxaflutol + Tiencarbazona",  "Herbicida preemergente para maíz, amplio espectro",                      "Maíz",                        "0,4-0,5 L/ha"),
    "ALQUIMIA X 10 LTS (COMPATIBILIZADOR)":             ("Compatibilizador",             "Coadyuvante para mejorar la mezcla de productos en el tanque",           "Todos los cultivos",          "200-300 cc/100L"),
    "AMISTAR X TRA (GENERICO)":                         ("Azoxistrobina + Ciproconazol", "Fungicida de amplio espectro para mancha marrón, roya y oidio",          "Soja, Maíz, Trigo",           "0,5-0,75 L/ha"),
    "AMPLIGO-ZARIVA  X 1":                              ("Clorantraniliprole + Lambda-cihalotrina", "Insecticida para orugas y trips en soja y maíz",             "Soja, Maíz",                  "200-300 cc/ha"),
    "ANTIDERIVA X 1 LT":                                ("Polímero antideriva",           "Coadyuvante reductor de deriva para aplicaciones aéreas y terrestres",  "Todos los cultivos",          "200-300 cc/100L"),
    "ATRANEX 90 WG X 15":                               ("Atrazina 90% WG",              "Herbicida preemergente y postemergente para maíz",                       "Maíz",                        "1,5-2,5 kg/ha"),
    "ATRAZINA GRANULADA  90 x 10":                      ("Atrazina 90% granulada",       "Herbicida preemergente para maíz y sorgo",                               "Maíz, Sorgo",                 "1,5-2,5 kg/ha"),
    "BELT 480 SC X 1LT":                                ("Flubendiamida 480 SC",         "Insecticida diamida para orugas en soja, maíz y otros cultivos",         "Soja, Maíz",                  "60-100 cc/ha"),
    "BENAZOLIN 50 % X 10 (DASEN SC)":                   ("Benazolin 50%",                "Herbicida postemergente selectivo para latifoliadas en soja",            "Soja",                        "Según etiqueta"),
    "BIFENTRIN 25% X 5":                                ("Bifentrina 25%",               "Insecticida piretroide para chinches, trips y orugas",                   "Soja, Maíz, Trigo",           "200-400 cc/ha"),
    "BIOZYME X 10 LTS":                                 ("Aminoácidos + fitohormonas",   "Bioestimulante para mejorar el arraigo y desarrollo vegetativo",         "Todos los cultivos",          "1-2 L/ha"),
    "BREAK THRU MSO - MAX X 10":                        ("Órganosilicón MSO",            "Coadyuvante penetrante tipo aceite metilado para mejorar eficacia",     "Todos los cultivos",          "200-500 cc/ha"),
    "BREAK THRU X 1":                                   ("Trietoxi 2-etil-1-hexilsilano","Coadyuvante penetrante para mejorar absorción de herbicidas",            "Todos los cultivos",          "100-200 cc/ha"),
    "BRODAL x 5":                                       ("Diflufenican",                  "Herbicida preemergente para gramíneas y latifoliadas en trigo",          "Trigo",                       "0,2-0,4 L/ha"),
    "CAPAZ (SULFENTRAZONE)":                            ("Sulfentrazona",                 "Herbicida inhibidor de PPO para soja, acción en pre y postemergencia",   "Soja",                        "0,4-0,6 L/ha"),
    "CHUCARO X 5 LT":                                   ("Clomazone",                    "Herbicida preemergente para control de gramíneas y latifoliadas en soja","Soja",                        "0,8-1,2 L/ha"),
    "CLETODIM 24% (ARROW )":                            ("Cletodim 24%",                 "Herbicida postemergente selectivo para gramíneas en soja y girasol",     "Soja, Girasol",               "300-600 cc/ha"),
    "CLETODIM 36% x 10 (LATIUM SUPER)":                ("Cletodim 36%",                 "Herbicida postemergente para gramíneas, formulación concentrada",        "Soja, Girasol",               "200-400 cc/ha"),
    "CLETODIM GENERICO  24% X 20 LTS":                  ("Cletodim 24%",                 "Herbicida postemergente selectivo para gramíneas en soja y girasol",     "Soja, Girasol",               "300-600 cc/ha"),
    "CLORANTRANILIPROLE X 1 (AMICOR-SHENZI)":           ("Clorantraniliprole",           "Insecticida diamida para control de orugas en todos los cultivos",       "Soja, Maíz, Trigo",           "150-200 cc/ha"),
    "CLORANTRANILIPROLE X 1 LT -CARTADO - CLORAN PRO":  ("Clorantraniliprole",           "Insecticida diamida para control de orugas en todos los cultivos",       "Soja, Maíz, Trigo",           "150-200 cc/ha"),
    "COMPATIBILIZADOR  MEZCLA OPTIMIIX":                ("Compatibilizador no iónico",    "Mejora la compatibilidad entre productos al mezclarlos en el tanque",    "Todos los cultivos",          "200 cc/100L"),
    "CORAGEN X 1":                                      ("Clorantraniliprole (Coragen)",  "Insecticida de Corteva para orugas cortadoras y defoliadoras",           "Soja, Maíz",                  "150-200 cc/ha"),
    "CRIPTON SC X 5":                                   ("Trifloxistrobina + Ciproconazol","Fungicida strobilurina + triazol para mancha marrón y roya",           "Soja",                        "0,5-0,6 L/ha"),
    "CRIPTON XPRO SC X 10":                             ("Bixafen + Trifloxistrobina + Protioconazol","Fungicida triple acción para roya asiática y enfermedades foliares","Soja",              "0,4-0,5 L/ha"),
    "DASEN PLUS X 20 (BENAZOLIN + FOMESAFEN)":          ("Benazolin + Fomesafen",        "Herbicida postemergente para latifoliadas difíciles en soja",            "Soja",                        "Según etiqueta"),
    "DICAMBA":                                          ("Dicamba",                       "Herbicida auxínico para latifoliadas resistentes a glifosato",           "Soja Xtend, Maíz",            "0,5-1,0 L/ha"),
    "DICAMBA (ELITE)":                                  ("Dicamba formulación elite",     "Herbicida auxínico baja volatilidad para latifoliadas resistentes",      "Soja Xtend, Maíz",            "0,5-1,0 L/ha"),
    "DICLOSULAM GENERICO X 500 grs (MORRIGAN)":         ("Diclosulam 84% WDG",           "Herbicida preemergente inhibidor de ALS para soja",                      "Soja",                        "25-35 g/ha"),
    "DICLOSULAM x 500 grs (BIGUA)":                     ("Diclosulam 84% WDG",           "Herbicida preemergente para soja, control de latifoliadas y gramíneas",  "Soja",                        "25-35 g/ha"),
    "DIQUAT 20% SL":                                    ("Diquat dibromuro 20%",         "Herbicida de contacto para desecación y barbecho",                       "Todos los cultivos",          "2,0-3,0 L/ha"),
    "DIQUAT SC x 20":                                   ("Diquat dibromuro SC",           "Herbicida de contacto para barbecho y desecación de cultivos",           "Todos los cultivos",          "2,0-3,0 L/ha"),
    "ECO RIZO SPRAY x 1":                               ("Bradyrhizobium japonicum",      "Inoculante líquido para soja, fijación biológica de nitrógeno",          "Soja",                        "Según sembradora"),
    "EMINENT X 1 LT":                                   ("Tetraconazol",                  "Fungicida triazol para roya, oidio y otras enfermedades foliares",       "Soja, Trigo",                 "0,3-0,5 L/ha"),
    "EUROFIT x 5 LTS":                                  ("Mezcla triazol + estrobilurina","Fungicida de amplio espectro para enfermedades foliares",               "Soja, Maíz",                  "0,4-0,6 L/ha"),
    "FERTIACTYIL LEGUMINOSA":                           ("NPK + micronutrientes",         "Fertilizante arrancador para inoculación de leguminosas",               "Soja",                        "Según etiqueta"),
    "FERTIACTYL GRAMINEAS":                             ("NPK + Zinc + Mn",               "Fertilizante foliar para gramíneas en estados vegetativos",              "Maíz, Trigo, Sorgo",          "1-2 L/ha"),
    "FERTIACTYL GZ X 10":                               ("NPK + Zn",                      "Fertilizante foliar para maíz en período crítico",                       "Maíz",                        "1-2 L/ha"),
    "FERTILEADER POS X 10":                             ("Aminoácidos + micronutrientes", "Bioestimulante + fertilizante foliar postemergente",                     "Soja, Maíz, Trigo",           "1-2 L/ha"),
    "FIERCE X 5 LTS":                                   ("Flumioxazin + Piroxasulfona",   "Herbicida preemergente de larga residualidad para soja",                 "Soja",                        "100-120 cc/ha"),
    "FINESSE":                                          ("Cloransulam-metil",             "Herbicida inhibidor de ALS preemergente para soja",                      "Soja",                        "35-50 g/ha"),
    "FLUMIOXAZIN GENERICO 48% x 5":                     ("Flumioxazin 48%",               "Herbicida preemergente para soja, control de latifoliadas",              "Soja",                        "80-100 cc/ha"),
    "FLUROXYPIR  (TOMAHAWK X 1)":                       ("Fluroxipir",                    "Herbicida postemergente para latifoliadas en maíz y pasturas",           "Maíz, Pasturas",              "0,6-1,0 L/ha"),
    "FOMESAFEN X 20":                                   ("Fomesafen",                     "Herbicida postemergente para latifoliadas resistentes en soja",          "Soja",                        "0,8-1,2 L/ha"),
    "FOSFITO DE POTASIO x 5":                           ("Fosfito de potasio",            "Fungicida + fertilizante para control de oomicetes y aporte de P y K",  "Soja, Maíz, Trigo",           "1,5-3,0 L/ha"),
    "FOSFURO DE ALUMINIO (frasco)":                     ("Fosfuro de aluminio",           "Fumigante para control de plagas en granos almacenados",                 "Almacenamiento",              "Según espacio - uso restringido"),
    "FOSFURO DE ALUMINIO (tubos)":                      ("Fosfuro de aluminio",           "Fumigante para silos, depósitos y almacenamiento de granos",             "Almacenamiento",              "Según espacio - uso restringido"),
    "FULLTECMAX X 1 LT":                                ("Trifloxistrobina + Protioconazol","Fungicida curasemilla + foliar para soja y maíz",                    "Soja, Maíz",                  "0,4-0,5 L/ha"),
    "GALIL X 5 LTS":                                    ("Imazapir + Imazamox",           "Herbicida postemergente para soja Clearfield, amplio espectro",          "Soja Clearfield",             "1,0-1,5 L/ha"),
    "GEMMIT TOP X 1 LT (SUMISOYA TOP)":                 ("Bradyrhizobium japonicum",          "Inoculante líquido para soja, fijación biológica de nitrógeno",          "Soja",                        "Según sembradora"),
    "GLUFOSINATO AMONIO 20% X 20 LTS":                  ("Glufosinato de amonio 20%",    "Herbicida de contacto para barbecho y cultivos LL (Liberty Link)",       "Soja LL, Barbecho",           "2,0-3,0 L/ha"),
    "HALOXIFOP 81% X 5":                                ("Haloxifop-R metil 81%",         "Herbicida postemergente para gramíneas anuales y perennes en soja",      "Soja, Girasol",               "60-80 cc/ha"),
    "HALOXIFOP R 54 %":                                 ("Haloxifop-R metil 54%",         "Herbicida postemergente para gramíneas en soja y girasol",               "Soja, Girasol",               "80-120 cc/ha"),
    "HEAT X 350 GRS":                                   ("Saflufenacil",                  "Herbicida postemergente para control de malezas difíciles en barbecho",  "Barbecho, Soja",              "25-35 g/ha"),
    "IDATEN (Fluxametamida 10,3% EC) X 5 LTS":          ("Fluxametamida 10,3%",           "Insecticida diamida de nueva generación para orugas en soja",            "Soja",                        "200-300 cc/ha"),
    "IMAZETHAPYR X 20 LTS":                             ("Imazethapyr",                   "Herbicida inhibidor de ALS para soja Clearfield y convencional",         "Soja",                        "1,0-1,5 L/ha"),
    "IMIDACLOPRID 60% X 5 LTS":                         ("Imidacloprid 60%",              "Insecticida neonicotinoide curasemilla para pulgones y virus en soja",   "Soja, Maíz, Trigo",           "Curasemilla: según kg de semilla"),
    "IMIDACLOPRID 60% x 1 Lts":                         ("Imidacloprid 60%",              "Insecticida neonicotinoide curasemilla para pulgones y virus en soja",   "Soja, Maíz, Trigo",           "Curasemilla: según kg de semilla"),
    "LAMBDA MICROEMULSION 25 % X 1 LT":                 ("Lambda-cihalotrina 25% ME",     "Insecticida piretroide microemulsión para chinches y orugas",            "Soja, Maíz, Trigo",           "50-100 cc/ha"),
    "LAMBDA MICROENCAPSULADA 25% x 1":                  ("Lambda-cihalotrina 25% CS",     "Insecticida microencapsulado de liberación lenta para plagas varias",    "Soja, Maíz, Trigo",           "50-100 cc/ha"),
    "LAUDIS x 5":                                       ("Tembotriona",                   "Herbicida postemergente selectivo para maíz, amplio espectro",           "Maíz",                        "200-230 cc/ha"),
    "LIGATE X 1 KG":                                    ("Isofetamid",                    "Fungicida SDHI para control de Sclerotinia y otras enfermedades de suelo en soja", "Soja, Girasol, Colza", "Según etiqueta"),
    "LIMIPIADOR DE TANQUE OMEGA":                       ("Detergente agrícola",           "Limpiador de tanque para eliminar residuos entre aplicaciones",          "Uso general",                 "500 cc/100L"),
    "LONTREL X 5":                                      ("Clopirálido",                   "Herbicida postemergente para cardo, rama negra y crucíferas",            "Maíz, Girasol, Trigo",        "0,3-0,5 L/ha"),
    "MAYORAL":                                          ("Flurocloridona",                 "Herbicida preemergente para gramíneas y jopo (Orobanche) en girasol",   "Girasol",                     "1,5-2,5 L/ha"),
    "METRIBUZIN 48% (X 5 - 10 LTS)":                    ("Metribuzin 48%",                "Herbicida pre y postemergente para soja y papa, amplio espectro",        "Soja, Papa",                  "0,8-1,2 L/ha"),
    "METSULFURON 60% x 100 grs":                        ("Metsulfuron metil 60%",         "Herbicida inhibidor de ALS para latifoliadas y algunas gramíneas en trigo","Trigo",                   "4-6 g/ha"),
    "NICOSULFURON 24% X 5":                             ("Nicosulfuron 24%",              "Herbicida postemergente selectivo para gramíneas en maíz (sorgo de Alepo, cola de zorro, pata de gallina)", "Maíz",  "0,5-0,8 L/ha"),
    "NUTRITION GROW X 5 LTS":                           ("NPK + micronutrientes complejos","Fertilizante foliar completo para etapas vegetativas y reproductivas",   "Soja, Maíz, Trigo",           "1-2 L/ha"),
    "OPTIMIZER X 10":                                   ("Aminoácidos + humatos",          "Estimulante radicular y foliar para situaciones de estrés",              "Todos los cultivos",          "1-2 L/ha"),
    "PACK RIZODERMA 206":                               ("Bradyrhizobium + Trichoderma",  "Inoculante biológico doble acción: fijación N + control de patógenos",   "Soja",                        "Según sembradora"),
    "PARAQUAT":                                         ("Paraquat dicloruro",             "Herbicida de contacto para barbecho y desecación",                       "Barbecho",                    "1,5-3,0 L/ha"),
    "PERCUTOR WG X 1.800 KGS":                          ("Diclosulam + Piroxasulfona WG", "Herbicida preemergente de alta residualidad para soja",                  "Soja",                        "Según etiqueta"),
    "PICLORAM  24% X 5 (PASO 24 - GRUMMAN)":            ("Picloram 24%",                  "Herbicida auxínico para control de arbustos y malezas perennes",         "Pasturas, Barbecho",          "1,0-3,0 L/ha"),
    "PICLORAM 27,8% X 5 (TORAM)":                       ("Picloram 27,8%",                "Herbicida auxínico de alta residualidad para especies leñosas",          "Pasturas, Barbecho",          "1,0-3,0 L/ha"),
    "PIRAFLUFEN (STAGGER X 1LT)":                       ("Piraflufen etil",               "Herbicida inhibidor de PPO para barbecho y control de malezas difíciles","Barbecho, Soja",              "50-80 cc/ha"),
    "PRODIGIO X 5 LTS":                                 ("Glifosato + 2,4-D colina",      "Herbicida sistémico de amplio espectro para barbecho y cultivos tolerantes","Barbecho, Soja Xtend",    "3-4 L/ha"),
    "PUCARA":                                           ("Flumioxazin + Diclosulam",       "Herbicida preemergente de amplio espectro para soja",                    "Soja",                        "Según etiqueta"),
    "PYROXASULFONE WG X 5 KGS":                         ("Piroxasulfona 85% WG",          "Herbicida preemergente residual para gramíneas en soja y maíz",          "Soja, Maíz",                  "100-130 g/ha"),
    "RIALFA LIQ":                                       ("Clorsulfuron líquido",           "Herbicida inhibidor de ALS para control de latifoliadas (cardo, mostacilla, nabillo) en trigo", "Trigo", "10-15 cc/ha"),
    "RIZO PACK 205":                                    ("Bradyrhizobium japonicum líquido","Inoculante líquido para soja, fijación biológica de nitrógeno",         "Soja",                        "Según sembradora"),
    "RIZO SPRAY ANTIESPUMA X 1caja de 10 lts":          ("Silicona antiespumante",        "Antiespumante para mochila y tanque inoculador",                         "Soja",                        "Gotas según equipo"),
    "RIZO SPRAY CORRECTOR x 1":                         ("Corrector de pH",               "Corrector de pH para agua de inoculación de soja",                      "Soja",                        "Según pH del agua"),
    "RIZO SPRAY EXTREMO":                               ("Bradyrhizobium + protector UV", "Inoculante líquido con protección UV para siembra directa",             "Soja",                        "Según sembradora"),
    "RIZO SPRAY INTEGRUM X 10":                         ("Bradyrhizobium + Azospirillum", "Inoculante doble bacteria: fijación N + promotor de crecimiento",        "Soja, Maíz",                  "Según sembradora"),
    "RIZO SPRAY SULFO DRY x 5 KGS":                     ("Bradyrhizobium + Azufre",       "Inoculante seco con azufre para semilla de soja",                       "Soja",                        "Según sembradora"),
    "RIZODERMA 206 TMX":                                ("Bradyrhizobium + Trichoderma + Tiametoxam","Inoculante biológico + curasemilla insecticida para soja",    "Soja",                        "Según sembradora"),
    "RIZOPOWER Z X 5":                                  ("Bradyrhizobium + Zn",            "Inoculante con zinc para soja en suelos deficientes",                    "Soja",                        "Según sembradora"),
    "RIZOSIL":                                          ("Bradyrhizobium + Silicio",       "Inoculante con silicio para mejorar resistencia al estrés hídrico",      "Soja",                        "Según sembradora"),
    "RIZOSPRAY ZEN X 5 LTS":                            ("Bradyrhizobium + Zn + extracto de algas","Inoculante premium con micronutrientes para soja",              "Soja",                        "Según sembradora"),
    "ROUND UP CONTROL MAX":                             ("Glifosato 66,2% + AMPA",        "Herbicida sistémico de alta concentración para barbecho y soja RR",      "Barbecho, Soja RR, Maíz RR",  "1,5-3,0 L/ha"),
    "ROUND UP TOP x 20":                                ("Glifosato (sal potásica concentrada)","Herbicida sistémico de alta concentración para barbecho y soja RR",   "Barbecho, Soja RR, Maíz RR",  "1,5-2,5 L/ha"),
    "S METOLACLOR":                                     ("S-Metolaclor",                   "Herbicida preemergente para gramíneas anuales en soja y maíz",           "Soja, Maíz",                  "1,0-1,5 L/ha"),
    "SENCOREX 48 X 10 LT (METRIBUZIN 48%)":             ("Metribuzin 48%",                "Herbicida pre y postemergente para soja, amplio espectro",               "Soja",                        "0,8-1,2 L/ha"),
    "SIGNUM 305":                                       ("Boscalida + Piraclostrobina",    "Fungicida para enfermedades de fin de ciclo y almacenamiento",           "Soja, Maíz",                  "0,5-0,75 L/ha"),
    "SOLOMON X 5":                                      ("Lambda-cihalotrina + Tiametoxam","Insecticida piretroide + neonicotinoide para chinches y pulgones",      "Soja, Maíz, Trigo",           "200-300 cc/ha"),
    "STARKLE X 1,700 KGS":                              ("Dinotefuran",                    "Insecticida neonicotinoide de tercera generación para pulgones y moscas","Soja, Horticultura",          "Según etiqueta"),
    "SUMISOYA  FLOW (NYAMBI-NOZOMY)":                   ("Bradyrhizobium japonicum flow",  "Inoculante líquido de alta concentración para soja",                     "Soja",                        "Según sembradora"),
    "TAISEI x 2 lts":                                   ("Tebuconazol + Trifloxistrobina", "Fungicida foliar para roya asiática, mancha marrón y enfermedades foliares en soja", "Soja, Maíz", "0,4-0,5 L/ha"),
    "TERBUTILAZINA 50 SC X 20 LTS":                     ("Terbutilazina 50% SC",           "Herbicida preemergente y postemergente para maíz",                       "Maíz",                        "1,5-2,5 L/ha"),
    "TOP ZINC MAX":                                     ("Zinc EDTA quelado",              "Corrector de deficiencia de zinc en etapas vegetativas",                 "Maíz, Soja",                  "500 cc - 1 L/ha"),
    "TOPGROUND":                                        ("Glifosato + Dicamba",             "Herbicida sistémico para barbecho con acción sobre latifoliadas duras",  "Barbecho, Soja Xtend",        "2,5-3,5 L/ha"),
    "TROP CS  Corrector PH x 1 lt":                     ("Ácido cítrico tamponado",        "Corrector de pH del agua de pulverización, baja pH alcalino",            "Uso general",                 "200-500 cc/100L"),
    "TROP L PLUS LIMPIADOR DE TANQUES x 1LT":           ("Detergente alcalino agrícola",   "Limpiador de tanques y equipos de aplicación entre productos",           "Uso general",                 "500 cc - 1L/tanque"),
    "TROPBIO PRO (PROTEINA) X 0,500 KGS":               ("Hidrolizado de proteínas",       "Bioestimulante proteico para situaciones de estrés y mejora de calidad", "Todos los cultivos",          "500 g/ha"),
    "TROPGREEN X 1 LT (ANTIDERIVA)":                    ("Poliacrilamida antideriva",       "Reductor de deriva para aplicaciones terrestres y aéreas",               "Todos los cultivos",          "200-300 cc/100L"),
    "VITAGROW TS x 1 lt":                               ("NPK + TS (ácido tiossulfúrico)", "Fertilizante foliar líquido con azufre para corrección nutricional",    "Soja, Maíz, Trigo",           "1-2 L/ha"),
    "VITAGROW X 1 KG":                                  ("NPK + micronutrientes granulado","Fertilizante foliar granulado soluble de amplio espectro",               "Todos los cultivos",          "1-2 kg/ha"),
    "YAMATO TOP X 5":                                   ("Glifosato + Cletodim",           "Herbicida sistémico con acción sobre gramíneas y latifoliadas",          "Barbecho, Soja RR",           "2,0-3,0 L/ha"),
    "YaraAmplix NRHIZO":                                ("NPK + Bradyrhizobium",           "Fertilizante + inoculante combinado para soja en aplicación líquida",   "Soja",                        "Según sembradora"),
    "YaraVita CROPLIFT BIO X 10 LT":                    ("NPK + extractos biológicos",     "Fertilizante foliar orgánico-mineral para etapas reproductivas",         "Soja, Maíz",                  "1-2 L/ha"),
    "ZETHAMAX X 5 LTS (FLUMIOXAZIM + IMAZETAPIR)":      ("Flumioxazim + Imazetapir",       "Herbicida preemergente de alta residualidad para soja Clearfield",       "Soja Clearfield",             "Según etiqueta"),
}

@st.cache_data(ttl=1800, show_spinner=False)
def obtener_todas_fichas():
    conn = conectar_db()
    df = _rsql("SELECT * FROM fichas_productos ORDER BY nombre", conn)
    conn.close()
    return df

def obtener_ficha(nombre: str) -> dict:
    conn = conectar_db()
    ph  = "%s" if IS_POSTGRES else "?"
    df  = _rsql(f"SELECT * FROM fichas_productos WHERE nombre = {ph}", conn, (nombre,))
    conn.close()
    return df.iloc[0].to_dict() if not df.empty else {}

def guardar_ficha(nombre: str, data: dict):
    conn   = conectar_db()
    campos = ["principio_activo","categoria","para_que_sirve","cultivos","dosis","proveedor","observaciones","actualizado_en"]
    ph     = "%s" if IS_POSTGRES else "?"
    if IS_POSTGRES:
        sql = (f"INSERT INTO fichas_productos (nombre,{','.join(campos)}) "
               f"VALUES ({','.join([ph]*(len(campos)+1))}) "
               f"ON CONFLICT (nombre) DO UPDATE SET "
               + ", ".join(f"{c}=EXCLUDED.{c}" for c in campos))
    else:
        sql = (f"INSERT OR REPLACE INTO fichas_productos (nombre,{','.join(campos)}) "
               f"VALUES ({','.join([ph]*(len(campos)+1))})")
    conn.execute(sql, [nombre] + [data.get(c, "") for c in campos])
    conn.close()
    obtener_todas_fichas.clear()

def inicializar_fichas_default(sobreescribir=False):
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    for nombre, (pa, pqs, cult, dosis) in _FICHAS_INICIALES.items():
        cat = CATEGORIAS_PRODUCTOS.get(nombre, "")
        ficha_existente = obtener_ficha(nombre)
        if not ficha_existente or sobreescribir:
            guardar_ficha(nombre, {
                "principio_activo": pa,
                "categoria":        cat,
                "para_que_sirve":   pqs,
                "cultivos":         cult,
                "dosis":            dosis,
                "proveedor":        "Bayer/Monsanto" if "bayer" in nombre.lower() or cat in ("Fungicida","Insecticida") else "Varios",
                "observaciones":    "",
                "actualizado_en":   ts,
            })

_CAT_COLOR = {
    "Herbicida":             "#2e7d32",
    "Fungicida":             "#6a1b9a",
    "Insecticida":           "#b71c1c",
    "Curasemilla/Inoculante":"#1565c0",
    "Fertilizante/Foliar":   "#f57f17",
    "Coadyuvante":           "#37474f",
    "Fumigante":             "#4e342e",
}

def _html_ficha_imprimible(nombre, pa, pqs, cul, dos, prov, obs, cat, color):
    color_safe = color.replace('"', '')
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Ficha - {nombre}</title>
<style>
  body {{ font-family: Arial, sans-serif; max-width: 750px; margin: 40px auto; color: #222; }}
  .header {{ background: {color_safe}18; border-left: 5px solid {color_safe}; border-radius: 6px; padding: 18px 22px; margin-bottom: 24px; }}
  .prod-name {{ font-size: 1.5rem; font-weight: 700; color: {color_safe}; }}
  .badge {{ background: {color_safe}; color: #fff; border-radius: 4px; padding: 3px 10px; font-size: 0.78rem; display: inline-block; margin-top: 6px; }}
  .pa {{ font-style: italic; color: #555; margin-top: 4px; font-size: 0.95rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
  td {{ padding: 10px 14px; border-bottom: 1px solid #eee; vertical-align: top; }}
  td:first-child {{ font-weight: 700; width: 160px; color: #444; white-space: nowrap; }}
  .footer {{ margin-top: 32px; font-size: 0.75rem; color: #aaa; border-top: 1px solid #eee; padding-top: 10px; }}
  @media print {{ body {{ margin: 20px; }} button {{ display: none; }} }}
</style>
</head>
<body>
<div class="header">
  <div class="prod-name">{nombre}</div>
  <span class="badge">{cat}</span>
  <div class="pa">{pa}</div>
</div>
<table>
  <tr><td>🧪 Principio activo</td><td>{pa or '—'}</td></tr>
  <tr><td>🎯 Para qué sirve</td><td>{pqs or '—'}</td></tr>
  <tr><td>🌱 Cultivos</td><td>{cul or '—'}</td></tr>
  <tr><td>💧 Dosis</td><td>{dos or '—'}</td></tr>
  <tr><td>🏭 Proveedor</td><td>{prov or '—'}</td></tr>
  {'<tr><td>📝 Observaciones</td><td>' + obs + '</td></tr>' if obs else ''}
</table>
<div class="footer">La Clementina S.A. — Ficha técnica de producto</div>
<script>window.onload = function(){{ window.print(); }}</script>
</body>
</html>"""

def _rerun_fragment() -> None:
    """Rerun del fragmento; si la corrida actual es completa (no de fragmento) Streamlit
    lanza StreamlitAPIException: en ese caso se hace un rerun normal de la app."""
    try:
        st.rerun(scope="fragment")
    except Exception:  # RerunException hereda de BaseException, no se captura
        st.rerun()


# ═════════════════════════════════════════════════════════════════════════════
# FICHAS — utilidades técnicas (dosis, presentación, cobertura de stock)
# ═════════════════════════════════════════════════════════════════════════════
import math as _math
from html import escape as _hesc

_BADGE_COLOR = {
    "Herbicida": "green", "Fungicida": "violet", "Insecticida": "red",
    "Curasemilla/Inoculante": "blue", "Fertilizante/Foliar": "orange",
    "Coadyuvante": "gray", "Fumigante": "gray",
}
_U = r"(?:lts?|l|cc|ml|kgs?|grs?|gr|g)"
_UNIDAD_BASE = {"l": ("L", 1.0), "lt": ("L", 1.0), "lts": ("L", 1.0),
                "cc": ("L", 0.001), "ml": ("L", 0.001),
                "kg": ("kg", 1.0), "kgs": ("kg", 1.0),
                "g": ("kg", 0.001), "gr": ("kg", 0.001), "grs": ("kg", 0.001)}
_RX_DOSIS_RANGO = _re.compile(
    rf"(\d+(?:[.,]\d+)?)\s*({_U})?\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*({_U})\b\s*/\s*ha\b", _re.I)
_RX_DOSIS_SIMPLE = _re.compile(rf"(\d+(?:[.,]\d+)?)\s*({_U})\b\s*/\s*ha\b", _re.I)
_RX_PACK = _re.compile(rf"\bx\s*(\d+(?:[.,]\d+)?)\s*({_U})?\b", _re.I)


def _num(s) -> float:
    return float(str(s).replace(",", "."))


def _parse_dosis(txt):
    """'1,5-3,0 L/ha' -> (1.5, 3.0, 'L'); '35-50 g/ha' -> (0.035, 0.05, 'kg'). None si no es por hectárea."""
    t = str(txt or "")
    m = _RX_DOSIS_RANGO.search(t)
    if m:
        a, u1, b, u2 = m.groups()
        u1 = u1 or u2
        b1, f1 = _UNIDAD_BASE[u1.lower()]
        b2, f2 = _UNIDAD_BASE[u2.lower()]
        if b1 != b2:
            return None
        lo, hi = _num(a) * f1, _num(b) * f2
        return (min(lo, hi), max(lo, hi), b1)
    m = _RX_DOSIS_SIMPLE.search(t)
    if m:
        a, u = m.groups()
        base, f = _UNIDAD_BASE[u.lower()]
        v = _num(a) * f
        return (v, v, base)
    return None


def _parse_pack(nombre):
    """Presentación inferida del nombre ('... x 20', 'X 5 LTS'): (cantidad_en_base, base|None)."""
    m = _RX_PACK.search(str(nombre or ""))
    if not m:
        return None
    q = _num(m.group(1))
    u = (m.group(2) or "").lower()
    if u:
        base, f = _UNIDAD_BASE[u]
        return (q * f, base)
    return (q, None)


def _pack_en(pack, base_dosis):
    if not pack:
        return None
    q, b = pack
    return q if (b is None or b == base_dosis) else None


def _fmt_cant(x: float, base: str) -> str:
    if base == "L":
        return f"{x * 1000:,.0f} cc" if x < 1 else f"{x:,.1f} L"
    return f"{x * 1000:,.0f} g" if x < 1 else f"{x:,.1f} kg"


def _cultivos_lista(txt) -> list:
    out = []
    for t in str(txt or "").replace(" y ", ",").split(","):
        t = t.strip()
        if not t:
            continue
        tl = t.lower()
        if tl.startswith("todos"):
            out.append("Todos los cultivos")
        elif tl.startswith("uso general"):
            out.append("Uso general")
        else:
            out.append(t.split()[0].capitalize())
    return list(dict.fromkeys(out))


def _fichas_enriquecidas(todas, stock_map):
    df = todas.copy()
    for c in ("principio_activo", "categoria", "para_que_sirve", "cultivos", "dosis", "proveedor", "observaciones"):
        if c not in df.columns:
            df[c] = ""
        df[c] = df[c].fillna("").astype(str)
    df["stock"] = df["nombre"].map(stock_map).fillna(0.0).astype(float)
    df["cult_list"] = df["cultivos"].apply(_cultivos_lista)
    df["dosis_ok"] = df["dosis"].apply(lambda d: _parse_dosis(d) is not None)
    df["completa"] = (df["principio_activo"].str.strip() != "") & (df["cultivos"].str.strip() != "") \
                     & (df["dosis"].str.strip() != "") & (df["para_que_sirve"].str.strip() != "")
    return df


def _fichas_abrir(nombre: str = "", modo: str = "📚 Catálogo"):
    st.session_state["ficha_sel"] = nombre
    st.session_state["_fichas_modo_next"] = modo


def _fichas_pag(delta: int):
    st.session_state["ficha_pag"] = max(0, st.session_state.get("ficha_pag", 0) + delta)


def _stock_icono(v: float) -> str:
    return "🔴" if v < 0 else ("⚪" if v == 0 else "🟢")


def _slug(s: str) -> str:
    return hashlib.md5(str(s).encode("utf-8")).hexdigest()[:8]


def _abrir_desde_tabla(ev, nombres: list):
    """Si hay una fila seleccionada en un st.dataframe, abre esa ficha."""
    try:
        filas = ev.selection.rows
    except Exception:
        filas = []
    if filas:
        _fichas_abrir(nombres[filas[0]])
        _rerun_fragment()


# ─────────────────────────────────────────────────────────────────────────────
# Catálogo (tarjetas / tabla)
# ─────────────────────────────────────────────────────────────────────────────
def _fichas_catalogo(df, todos_prods):
    n_tot = len(df)
    n_stock = int((df["stock"] > 0).sum())
    n_neg = int((df["stock"] <= 0).sum())
    pct_comp = (df["completa"].mean() * 100) if n_tot else 0.0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Productos en catálogo", f"{n_tot}")
    k2.metric("Con stock", f"{n_stock}", help="Stock actual > 0 en MacroGest")
    k3.metric("Sin stock", f"{n_neg}", help="Stock actual igual o menor a 0 en MacroGest")
    k4.metric("Fichas completas", f"{pct_comp:.0f}%", help="Con principio activo, uso, cultivos y dosis cargados")

    # ── Filtros ──
    cats = [c for c in _CATS_ORDEN if c != "Todos"]
    cnt = df["categoria"].value_counts().to_dict()
    opciones = [f"{c} ({cnt.get(c, 0)})" for c in cats if cnt.get(c, 0) > 0]
    sel_cat = st.pills("Categoría", opciones, selection_mode="single", key="ficha_f_cat")
    cat_f = sel_cat.rsplit(" (", 1)[0] if sel_cat else None

    f1, f2, f3, f4 = st.columns([3, 2, 1.2, 1.4])
    texto = f1.text_input("Buscar", placeholder="Producto, principio activo, plaga, cultivo, dosis…",
                          key="ficha_f_texto", label_visibility="collapsed")
    todos_cult = sorted({c for lst in df["cult_list"] for c in lst})
    cult_f = f2.multiselect("Cultivo", todos_cult, key="ficha_f_cult", placeholder="Filtrar por cultivo",
                            label_visibility="collapsed")
    solo_stock = f3.toggle("Con stock", key="ficha_f_stock")
    orden = f4.selectbox("Orden", ["Nombre A-Z", "Mayor stock", "Categoría"], key="ficha_f_orden",
                         label_visibility="collapsed")

    v1, v2 = st.columns([2, 3])
    vista = v1.segmented_control("Vista", ["🗂️ Tarjetas", "📋 Tabla"], default="🗂️ Tarjetas",
                                 key="ficha_f_vista", label_visibility="collapsed") or "🗂️ Tarjetas"
    v2.selectbox("Ir directo a un producto", todos_prods_sorted(todos_prods), key="ficha_jump", index=None,
                 label_visibility="collapsed", placeholder="Ir directo a un producto…",
                 on_change=lambda: _fichas_abrir(st.session_state.get("ficha_jump", ""))
                 if st.session_state.get("ficha_jump") else None)

    res = df.copy()
    if cat_f:
        res = res[res["categoria"] == cat_f]
    if cult_f:
        sel = set(cult_f)
        res = res[res["cult_list"].apply(lambda l: bool(sel & set(l)) or "Todos los cultivos" in l)]
    if solo_stock:
        res = res[res["stock"] > 0]
    if texto.strip():
        palabras = texto.lower().split()
        blob = (res["nombre"] + " " + res["principio_activo"] + " " + res["para_que_sirve"] + " "
                + res["cultivos"] + " " + res["dosis"] + " " + res["observaciones"]).str.lower()
        for p in palabras:
            blob_ok = blob.str.contains(_re.escape(p), na=False)
            res, blob = res[blob_ok], blob[blob_ok]
    if orden == "Mayor stock":
        res = res.sort_values("stock", ascending=False)
    elif orden == "Categoría":
        res = res.sort_values(["categoria", "nombre"])
    else:
        res = res.sort_values("nombre")
    res = res.reset_index(drop=True)

    firma = (cat_f, tuple(cult_f), solo_stock, texto, orden, vista)
    if st.session_state.get("_ficha_firma") != firma:
        st.session_state["_ficha_firma"] = firma
        st.session_state["ficha_pag"] = 0

    st.caption(f"**{len(res)}** producto(s) · clic en una tarjeta o fila para abrir la ficha técnica")
    if res.empty:
        st.info("Sin resultados con esos filtros.")
        return

    if vista == "📋 Tabla":
        tbl = res[["nombre", "categoria", "principio_activo", "cultivos", "dosis", "stock"]].copy()
        tbl.columns = ["Producto", "Categoría", "Principio activo", "Cultivos", "Dosis", "Stock"]
        ev = st.dataframe(
            tbl, use_container_width=True, hide_index=True, on_select="rerun",
            selection_mode="single-row", key="ficha_tabla_cat", height=520,
            column_config={
                "Producto": st.column_config.TextColumn(width="medium"),
                "Categoría": st.column_config.TextColumn(width="small"),
                "Principio activo": st.column_config.TextColumn(width="medium"),
                "Cultivos": st.column_config.TextColumn(width="small"),
                "Dosis": st.column_config.TextColumn(width="small"),
                "Stock": st.column_config.NumberColumn(format="%.1f"),
            })
        _abrir_desde_tabla(ev, res["nombre"].tolist())
        return

    por_pag = 12
    n_pag = max(1, _math.ceil(len(res) / por_pag))
    pag = min(st.session_state.get("ficha_pag", 0), n_pag - 1)
    st.session_state["ficha_pag"] = pag
    chunk = res.iloc[pag * por_pag:(pag + 1) * por_pag]
    filas = [chunk.iloc[i:i + 3] for i in range(0, len(chunk), 3)]
    for fila in filas:
        cols = st.columns(3)
        for col, (_, r) in zip(cols, fila.iterrows()):
            with col:
                with st.container(border=True, height=272):
                    color = _BADGE_COLOR.get(r["categoria"], "gray")
                    st.markdown(f"**{r['nombre']}**")
                    st.markdown(f":{color}-badge[{r['categoria'] or 'Sin categoría'}]")
                    st.caption(f"🧪 {r['principio_activo'] or '—'}")
                    st.caption(f"🌱 {r['cultivos'] or '—'}  ·  💧 {r['dosis'] or '—'}")
                    st.caption(f"{_stock_icono(r['stock'])} Stock: **{r['stock']:,.0f}**")
                    st.button("Ver ficha técnica →", key=f"fcard_{_slug(r['nombre'])}",
                              on_click=_fichas_abrir, args=(r["nombre"],), use_container_width=True)
    if n_pag > 1:
        p1, p2, p3 = st.columns([1, 2, 1])
        p1.button("◀ Anterior", on_click=_fichas_pag, args=(-1,), disabled=pag == 0,
                  key="ficha_pag_prev", use_container_width=True)
        p2.markdown(f"<div style='text-align:center;padding-top:6px'>Página <b>{pag + 1}</b> de {n_pag}</div>",
                    unsafe_allow_html=True)
        p3.button("Siguiente ▶", on_click=_fichas_pag, args=(1,), disabled=pag >= n_pag - 1,
                  key="ficha_pag_next", use_container_width=True)


def todos_prods_sorted(lst):
    return sorted(set(lst))


# ─────────────────────────────────────────────────────────────────────────────
# Ficha técnica individual
# ─────────────────────────────────────────────────────────────────────────────
def _ficha_detalle(prod, df, stock_map):
    st.button("← Volver al catálogo", on_click=_fichas_abrir, args=("",), key="ficha_volver")

    fila = df[df["nombre"] == prod]
    ficha = fila.iloc[0].to_dict() if not fila.empty else {}
    ini = _FICHAS_INICIALES.get(prod, ("", "", "", ""))
    cat = ficha.get("categoria") or CATEGORIAS_PRODUCTOS.get(prod, "")
    color = _CAT_COLOR.get(cat, "#555")
    pa = ficha.get("principio_activo", ini[0]) if ficha else ini[0]
    pqs = ficha.get("para_que_sirve", ini[1]) if ficha else ini[1]
    cul = ficha.get("cultivos", ini[2]) if ficha else ini[2]
    dos = ficha.get("dosis", ini[3]) if ficha else ini[3]
    prov = ficha.get("proveedor", "") if ficha else ""
    obs = ficha.get("observaciones", "") if ficha else ""
    stock = float(stock_map.get(prod, 0.0))

    d = _parse_dosis(dos)
    pack = _parse_pack(prod)
    base_d = d[2] if d else None
    pack_q = _pack_en(pack, base_d) if d else (pack[0] if pack else None)

    st.html(f"""
    <div style="background:linear-gradient(135deg,{color}30,{color}0d);border:1px solid {color}55;
                border-left:6px solid {color};border-radius:10px;padding:18px 22px;margin:4px 0 14px 0">
      <div style="font-size:0.72rem;letter-spacing:.12em;text-transform:uppercase;opacity:.65">Ficha técnica de producto</div>
      <div style="font-size:1.55rem;font-weight:700;color:{color};line-height:1.25">{_hesc(prod)}</div>
      <div style="margin-top:8px;display:flex;gap:10px;flex-wrap:wrap;align-items:center">
        <span style="background:{color};color:#fff;border-radius:4px;padding:2px 10px;font-size:0.75rem">{_hesc(cat or 'Sin categoría')}</span>
        <span style="font-style:italic;opacity:.8;font-size:0.92rem">{_hesc(pa or 'Principio activo no cargado')}</span>
      </div>
    </div>""")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Stock actual (u.)", f"{stock:,.1f}")
    m2.metric("Presentación (est.)", _fmt_cant(pack[0], pack[1] or base_d or "L") if pack else "—",
              help="Inferida del nombre del producto; verificar contra MacroGest.")
    m3.metric("Dosis recomendada", dos or "—")
    if d and pack_q and d[1] > 0:
        cob_min = stock * pack_q / d[1] if stock > 0 else 0
        cob_max = stock * pack_q / d[0] if stock > 0 and d[0] > 0 else 0
        m4.metric("Cobertura de stock", f"{cob_min:,.0f}–{cob_max:,.0f} ha" if cob_max != cob_min else f"{cob_min:,.0f} ha",
                  help="Hectáreas tratables con el stock actual a dosis máxima–mínima.")
    else:
        m4.metric("Cobertura de stock", "—", help="Requiere dosis por hectárea y presentación reconocibles.")

    t_ficha, t_calc, t_alt, t_edit, t_print = st.tabs(
        ["📋 Ficha técnica", "🧮 Calculadora de aplicación", "🔁 Alternativas", "✏️ Editar", "🖨️ Imprimir"])

    with t_ficha:
        filas = [
            ("Principio activo", pa), ("Categoría", cat), ("Uso / objetivo de control", pqs),
            ("Cultivos recomendados", cul), ("Dosis recomendada", dos), ("Proveedor", prov),
            ("Observaciones internas", obs),
            ("Última edición", ficha.get("actualizado_en", "") if ficha else ""),
        ]
        trs = "".join(
            f"<tr><td style='width:30%;padding:9px 14px;border-bottom:1px solid rgba(128,128,128,.25);"
            f"font-weight:600;opacity:.7'>{_hesc(k)}</td>"
            f"<td style='padding:9px 14px;border-bottom:1px solid rgba(128,128,128,.25)'>{_hesc(str(v)) if v else '—'}</td></tr>"
            for k, v in filas)
        st.html(f"<table style='width:100%;border-collapse:collapse;font-size:0.95rem'>{trs}</table>")
        if cul:
            st.markdown("**Cultivos**")
            st.markdown(" ".join(f":{_BADGE_COLOR.get(cat, 'gray')}-badge[{c.strip()}]"
                                 for c in cul.split(",") if c.strip()))
        if not ficha:
            st.warning("Este producto está en el stock pero todavía no tiene ficha cargada. Completala en la pestaña **Editar**.")

    with t_calc:
        st.caption("Dimensioná una aplicación: producto necesario, envases, cobertura del stock y tanques de pulverización.")
        c1, c2 = st.columns(2)
        ha = c1.number_input("Superficie a tratar (ha)", min_value=1.0, value=100.0, step=10.0,
                             key=f"calc_ha_{_slug(prod)}")
        if d and d[0] != d[1]:
            unidad_txt = "cc/ha" if base_d == "L" else "g/ha"
            mult = 1000.0
            dosis_ui = c2.slider(f"Dosis ({unidad_txt})", float(d[0] * mult), float(d[1] * mult),
                                 float((d[0] + d[1]) / 2 * mult), step=max((d[1] - d[0]) * mult / 50, 0.1),
                                 key=f"calc_dosis_{_slug(prod)}",
                                 help="Rango tomado de la ficha. Ajustá según etiqueta y condiciones.")
            dosis = dosis_ui / mult
            base = base_d
        else:
            val_def = d[0] if d else 0.0
            base = base_d or "L"
            dosis = c2.number_input(f"Dosis ({base}/ha)", min_value=0.0, value=float(val_def), step=0.05,
                                    format="%.3f", key=f"calc_dosis_{_slug(prod)}_{base}",
                                    help="La ficha no trae un rango por hectárea; ingresá la dosis de etiqueta.")
        if dosis <= 0:
            st.info("Ingresá una dosis mayor a 0 para calcular.")
        else:
            total = ha * dosis
            pq = _pack_en(pack, base)
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Producto necesario", _fmt_cant(total, base))
            if pq:
                env = _math.ceil(total / pq)
                saldo = stock - env
                r2.metric("Envases necesarios", f"{env:,}", help=f"Presentación estimada: {_fmt_cant(pq, base)}")
                r3.metric("Stock actual", f"{stock:,.0f}")
                r4.metric("Saldo", f"{saldo:,.0f}", delta="Cubre" if saldo >= 0 else "Faltan envases",
                          delta_color="normal" if saldo >= 0 else "inverse")
                cobertura = (stock * pq / dosis) if stock > 0 else 0.0
                st.progress(min(1.0, cobertura / ha) if ha else 0.0,
                            text=f"Cobertura del stock: {cobertura:,.0f} ha de {ha:,.0f} ha ({min(100, cobertura / ha * 100):.0f}%)")
            else:
                r2.metric("Envases necesarios", "—", help="No se pudo inferir la presentación del nombre.")
                r3.metric("Stock actual", f"{stock:,.0f}")
            st.markdown("**Pulverización**")
            q1, q2 = st.columns(2)
            caudal = q1.number_input("Caudal (L de caldo / ha)", min_value=5.0, value=80.0, step=5.0,
                                     key=f"calc_caudal_{_slug(prod)}")
            tanque = q2.number_input("Capacidad del tanque (L)", min_value=100.0, value=3000.0, step=100.0,
                                     key=f"calc_tanque_{_slug(prod)}")
            ha_tanque = tanque / caudal
            t1, t2, t3 = st.columns(3)
            t1.metric("Hectáreas por tanque", f"{ha_tanque:,.1f}")
            t2.metric("Producto por tanque", _fmt_cant(dosis * ha_tanque, base))
            t3.metric("Tanques necesarios", f"{_math.ceil(ha / ha_tanque):,}")
            st.caption("Estimación de apoyo. La dosis definitiva depende de la etiqueta del producto, "
                       "el cultivo, el estado de la maleza/plaga y las condiciones de aplicación.")

    with t_alt:
        pa_l = (pa or "").strip().lower()
        mis_cult = {c for c in _cultivos_lista(cul) if c not in ("Todos los cultivos", "Uso general")}
        otros = df[df["nombre"] != prod]
        mismos = otros[(otros["principio_activo"].str.strip().str.lower() == pa_l)] if pa_l else otros.iloc[0:0]
        simil = otros[(otros["categoria"] == cat) & (~otros["nombre"].isin(mismos["nombre"]))
                      & otros["cult_list"].apply(lambda l: bool(mis_cult & set(l)))] if cat and mis_cult else otros.iloc[0:0]
        alt = pd.concat([mismos.assign(Relación="Mismo principio activo"),
                         simil.assign(Relación="Misma categoría y cultivo")]).head(30)
        if alt.empty:
            st.info("No se encontraron productos alternativos en el catálogo.")
        else:
            st.caption("Sustitutos posibles según principio activo, categoría y cultivo. Clic en una fila para abrir su ficha.")
            tabla = alt[["nombre", "Relación", "principio_activo", "dosis", "stock"]].copy()
            tabla.columns = ["Producto", "Relación", "Principio activo", "Dosis", "Stock"]
            ev = st.dataframe(tabla, use_container_width=True, hide_index=True, on_select="rerun",
                              selection_mode="single-row", key=f"ficha_alt_{_slug(prod)}",
                              column_config={"Stock": st.column_config.NumberColumn(format="%.1f")})
            _abrir_desde_tabla(ev, alt["nombre"].tolist())

    with t_edit:
        k = _slug(prod)
        cats_edit = [c for c in _CATS_ORDEN if c != "Todos"]
        e_cat = st.selectbox("Categoría", cats_edit, index=cats_edit.index(cat) if cat in cats_edit else 0,
                             key=f"fe_cat_{k}")
        e_pa = st.text_input("Principio activo", value=pa, key=f"fe_pa_{k}")
        e_pqs = st.text_area("Uso / objetivo de control", value=pqs, key=f"fe_pqs_{k}", height=90)
        e1, e2 = st.columns(2)
        e_cul = e1.text_input("Cultivos", value=cul, key=f"fe_cul_{k}", help="Ej: Soja, Maíz, Trigo")
        e_dos = e2.text_input("Dosis", value=dos, key=f"fe_dos_{k}", help="Ej: 1,5-2,0 L/ha (el formato '… L/ha' habilita la calculadora)")
        e_prov = st.text_input("Proveedor", value=prov, key=f"fe_prov_{k}")
        e_obs = st.text_area("Observaciones internas", value=obs, key=f"fe_obs_{k}", height=70)
        if st.button("💾 Guardar ficha", key=f"fe_save_{k}", type="primary"):
            from datetime import datetime
            guardar_ficha(prod, {
                "principio_activo": e_pa, "categoria": e_cat, "para_que_sirve": e_pqs,
                "cultivos": e_cul, "dosis": e_dos, "proveedor": e_prov, "observaciones": e_obs,
                "actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
            st.success("✅ Ficha guardada.")
            _rerun_fragment()

    with t_print:
        _html_print = _html_ficha_imprimible(prod, pa, pqs, cul, dos, prov, obs, cat, color)
        _fname = prod.replace(" ", "_").replace("/", "_")[:40] + ".html"
        st.download_button("🖨️ Descargar ficha imprimible (HTML)", data=_html_print.encode("utf-8"),
                           file_name=_fname, mime="text/html", key=f"ficha_print_{_slug(prod)}",
                           help="Abrí el archivo en el navegador → Ctrl+P → Guardar como PDF")
        st.caption("Formato A4 listo para imprimir o guardar como PDF.")


# ─────────────────────────────────────────────────────────────────────────────
# Planificador de campaña
# ─────────────────────────────────────────────────────────────────────────────
def _fichas_planificador(df):
    st.caption("Armá un plan de aplicación por cultivo: define la superficie, elegí los productos y verificá si el stock alcanza.")
    todos_cult = sorted({c for lst in df["cult_list"] for c in lst if c not in ("Todos los cultivos", "Uso general")})
    pref = [c for c in ("Soja", "Maíz", "Trigo", "Girasol") if c in todos_cult]
    cultivos = pref + [c for c in todos_cult if c not in pref]
    c1, c2, c3 = st.columns([1, 1, 2])
    cultivo = c1.selectbox("Cultivo", cultivos, key="plan_cultivo")
    ha = c2.number_input("Superficie (ha)", min_value=1.0, value=100.0, step=10.0, key="plan_ha")
    cats = [c for c in _CATS_ORDEN if c != "Todos"]
    cats_sel = c3.multiselect("Categorías", cats, default=[c for c in ("Herbicida", "Fungicida", "Insecticida") if c in cats],
                              key="plan_cats")
    cand = df[df["cult_list"].apply(lambda l: cultivo in l or "Todos los cultivos" in l)]
    if cats_sel:
        cand = cand[cand["categoria"].isin(cats_sel)]
    prods = st.multiselect(f"Productos del plan ({len(cand)} disponibles para {cultivo})",
                           sorted(cand["nombre"].tolist()), key=f"plan_prods_{cultivo}")
    if not prods:
        st.info("Elegí uno o más productos para armar el plan.")
        return
    filas = []
    for p in prods:
        r = df[df["nombre"] == p].iloc[0]
        d = _parse_dosis(r["dosis"])
        filas.append({"Producto": p,
                      "Dosis/ha": float(round((d[0] + d[1]) / 2, 4)) if d else 0.0,
                      "Unidad": d[2] if d else "L"})
    base_df = pd.DataFrame(filas)
    st.markdown("**Dosis del plan** (editables, en L o kg por hectárea)")
    ed = st.data_editor(
        base_df, hide_index=True, use_container_width=True, num_rows="fixed",
        key=f"plan_ed_{cultivo}_{_slug('|'.join(prods))}",
        column_config={
            "Producto": st.column_config.TextColumn(disabled=True),
            "Dosis/ha": st.column_config.NumberColumn(min_value=0.0, step=0.01, format="%.3f"),
            "Unidad": st.column_config.SelectboxColumn(options=["L", "kg"]),
        })
    res = []
    for _, r in ed.iterrows():
        row = df[df["nombre"] == r["Producto"]].iloc[0]
        dosis = float(r["Dosis/ha"] or 0)
        total = ha * dosis
        pq = _pack_en(_parse_pack(r["Producto"]), r["Unidad"])
        stock = float(row["stock"])
        if pq and total > 0:
            env = _math.ceil(total / pq)
            saldo = stock - env
            estado = "✅ Cubre" if saldo >= 0 else f"⚠️ Faltan {abs(saldo):,.0f}"
        else:
            env, saldo = None, None
            estado = "❓ Sin dosis" if total <= 0 else "❓ Sin presentación"
        res.append({"Producto": r["Producto"], "Dosis/ha": dosis, "Unidad": r["Unidad"],
                    "Total necesario": round(total, 2),
                    "Presentación": round(pq, 3) if pq else None,
                    "Envases necesarios": env, "Stock (u.)": stock, "Saldo (u.)": saldo, "Estado": estado})
    rdf = pd.DataFrame(res)
    faltan = int(rdf["Estado"].str.startswith("⚠️").sum())
    sin_dato = int(rdf["Estado"].str.startswith("❓").sum())
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Productos en el plan", len(rdf))
    k2.metric("Superficie", f"{ha:,.0f} ha")
    k3.metric("Con faltante", faltan, delta="revisar compra" if faltan else None, delta_color="inverse")
    k4.metric("Sin datos para calcular", sin_dato)
    st.dataframe(rdf, use_container_width=True, hide_index=True, column_config={
        "Dosis/ha": st.column_config.NumberColumn(format="%.3f"),
        "Total necesario": st.column_config.NumberColumn(format="%.1f", help="En L o kg según la unidad"),
        "Presentación": st.column_config.NumberColumn(format="%.2f", help="Tamaño del envase (L o kg), inferido del nombre"),
        "Stock (u.)": st.column_config.NumberColumn(format="%.1f"),
        "Saldo (u.)": st.column_config.NumberColumn(format="%.1f"),
    })
    st.download_button("📥 Exportar plan a Excel", data=to_excel_bytes(rdf, "Plan_Aplicacion"),
                       file_name=f"plan_{cultivo}_{int(ha)}ha.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key="plan_xlsx")
    st.caption("Estimación: la presentación se infiere del nombre del producto (x 5, x 20, etc.) y el stock se toma de MacroGest. "
               "Verificar antes de decidir compras.")


# ─────────────────────────────────────────────────────────────────────────────
# Análisis del catálogo (matriz cultivo × categoría y calidad de datos)
# ─────────────────────────────────────────────────────────────────────────────
def _fichas_analisis(df):
    ex = df.explode("cult_list").rename(columns={"cult_list": "cultivo"})
    ex = ex[ex["cultivo"].notna() & (ex["cultivo"] != "") & (ex["categoria"] != "")]
    ex = ex[~ex["cultivo"].isin(["Todos los cultivos", "Uso general"])]
    if ex.empty:
        st.info("Sin datos suficientes para el análisis.")
        return
    top = ex["cultivo"].value_counts().head(10).index.tolist()
    mat = (ex[ex["cultivo"].isin(top)].pivot_table(index="cultivo", columns="categoria",
                                                   values="nombre", aggfunc="count", fill_value=0)
           .reindex(top))
    st.markdown("#### Cobertura del catálogo: cultivo × categoría")
    fig = px.imshow(mat, text_auto=True, aspect="auto", color_continuous_scale="Greens",
                    labels=dict(x="Categoría", y="Cultivo", color="Productos"))
    fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), coloraxis_showscale=False)
    st.plotly_chart(fig, use_container_width=True)

    a1, a2 = st.columns(2)
    cult_sel = a1.selectbox("Cultivo", top, key="an_cult")
    cat_opts = [c for c in mat.columns if mat.loc[cult_sel, c] > 0] if cult_sel in mat.index else []
    cat_sel = a2.selectbox("Categoría", ["Todas"] + cat_opts, key="an_cat")
    sub = ex[ex["cultivo"] == cult_sel]
    if cat_sel != "Todas":
        sub = sub[sub["categoria"] == cat_sel]
    tabla = sub[["nombre", "categoria", "principio_activo", "dosis", "stock"]].drop_duplicates("nombre").sort_values("nombre")
    st.caption(f"**{len(tabla)}** producto(s) para **{cult_sel}**" + (f" · {cat_sel}" if cat_sel != "Todas" else "")
               + " — clic en una fila para abrir su ficha")
    t2 = tabla.copy()
    t2.columns = ["Producto", "Categoría", "Principio activo", "Dosis", "Stock"]
    ev = st.dataframe(t2, use_container_width=True, hide_index=True, on_select="rerun",
                      selection_mode="single-row", key="an_tabla",
                      column_config={"Stock": st.column_config.NumberColumn(format="%.1f")})
    _abrir_desde_tabla(ev, tabla["nombre"].tolist())

    st.markdown("#### Calidad de datos del catálogo")
    campos = {"principio_activo": "Principio activo", "para_que_sirve": "Uso", "cultivos": "Cultivos", "dosis": "Dosis"}
    q1, q2, q3, q4 = st.columns(4)
    for col, (c, lab) in zip((q1, q2, q3), list(campos.items())[:3]):
        col.metric(lab, f"{(df[c].str.strip() != '').mean() * 100:.0f}%")
    q4.metric("Dosis calculable (L/ha, g/ha)", f"{df['dosis_ok'].mean() * 100:.0f}%",
              help="Fichas cuya dosis está en formato por hectárea y habilita la calculadora y el planificador.")
    inc = df[~df["completa"] | ~df["dosis_ok"]].copy()
    if inc.empty:
        st.success("Todas las fichas están completas y con dosis calculable.")
    else:
        def _falta(r):
            f = [lab for c, lab in campos.items() if not str(r[c]).strip()]
            if str(r["dosis"]).strip() and not r["dosis_ok"]:
                f.append("Dosis en formato por ha")
            return ", ".join(f)
        inc["Falta"] = inc.apply(_falta, axis=1)
        inc = inc.sort_values("nombre")
        with st.expander(f"Fichas a completar ({len(inc)})", expanded=False):
            t3 = inc[["nombre", "categoria", "Falta"]].copy()
            t3.columns = ["Producto", "Categoría", "Falta"]
            ev2 = st.dataframe(t3, use_container_width=True, hide_index=True, on_select="rerun",
                               selection_mode="single-row", key="an_incompletas")
            _abrir_desde_tabla(ev2, inc["nombre"].tolist())


@st.fragment
def _render_tab_fichas():
    st.subheader("📖 Fichas Técnicas de Productos")

    if st.session_state.get("_fichas_modo_next"):
        st.session_state["fichas_modo"] = st.session_state.pop("_fichas_modo_next")

    with st.expander("⚙️ Mantenimiento del catálogo", expanded=False):
        col_ini, col_upd = st.columns(2)
        with col_ini:
            if st.button("🔄 Cargar fichas iniciales", help="Inserta las fichas que aún no existen en la base.",
                         use_container_width=True):
                with st.spinner("Cargando fichas..."):
                    inicializar_fichas_default()
                st.success("✅ Fichas cargadas.")
                _rerun_fragment()
        with col_upd:
            ok_sobre = st.checkbox("Entiendo que se pisan las ediciones manuales", key="fichas_ok_sobre")
            if st.button("⚠️ Actualizar TODAS las fichas", disabled=not ok_sobre, use_container_width=True,
                         help="Sobreescribe todos los datos con los valores base del sistema."):
                with st.spinner("Actualizando..."):
                    inicializar_fichas_default(sobreescribir=True)
                st.success("✅ Todas las fichas actualizadas.")
                _rerun_fragment()

    todas = obtener_todas_fichas()
    try:
        stock_df_f = obtener_stock_full()[["Producto", "Stock Actual"]].copy()
        stock_df_f.columns = ["nombre", "stock_actual"]
        stk_prods = sorted(stock_df_f["nombre"].dropna().unique().tolist())
        stock_map = stock_df_f.groupby("nombre")["stock_actual"].sum().to_dict()
    except Exception:
        stock_df_f = None
        stk_prods = []
        stock_map = {}
    prods_fichas = sorted(todas["nombre"].tolist()) if not todas.empty else []
    todos_prods = sorted(set(stk_prods + prods_fichas + list(_FICHAS_INICIALES.keys())))
    df_enr = _fichas_enriquecidas(todas, stock_map) if not todas.empty else None

    st.session_state.setdefault("fichas_modo", "📚 Catálogo")
    modo = st.segmented_control(
        "Sección", ["📚 Catálogo", "🧮 Planificador", "📊 Análisis", "✏️ Editar en tabla", "⚖️ Comparar productos"],
        key="fichas_modo", label_visibility="collapsed") or "📚 Catálogo"
    st.markdown("---")

    # ══════════════════════════════════════════════════════════════════════════
    # MODO: CATÁLOGO + FICHA TÉCNICA
    # ══════════════════════════════════════════════════════════════════════════
    if modo in ("📚 Catálogo", "🧮 Planificador", "📊 Análisis") and df_enr is None:
        st.info("Hacé click en **⚙️ Mantenimiento → 🔄 Cargar fichas iniciales** para poblar el catálogo.")
        return
    if modo == "📚 Catálogo":
        sel = st.session_state.get("ficha_sel", "")
        if sel:
            _ficha_detalle(sel, df_enr, stock_map)
        else:
            _fichas_catalogo(df_enr, todos_prods)
        return
    elif modo == "🧮 Planificador":
        _fichas_planificador(df_enr)
        return
    elif modo == "📊 Análisis":
        _fichas_analisis(df_enr)
        return


    # ══════════════════════════════════════════════════════════════════════════
    # MODO: EDITAR EN TABLA
    # ══════════════════════════════════════════════════════════════════════════
    elif modo == "✏️ Editar en tabla":
        if todas.empty:
            st.info("Primero cargá las fichas con **🔄 Cargar fichas iniciales**.")
            return
        st.caption("Editá directamente las celdas y guardá al terminar. Los cambios se aplican en Supabase.")
        _cols_edit = ["nombre","categoria","principio_activo","para_que_sirve","cultivos","dosis","proveedor","observaciones"]
        _df_edit   = todas[_cols_edit].copy()
        edited = st.data_editor(
            _df_edit,
            use_container_width=True,
            hide_index=True,
            num_rows="fixed",
            column_config={
                "nombre":           st.column_config.TextColumn("Producto", disabled=True, width="medium"),
                "categoria":        st.column_config.SelectboxColumn("Categoría", options=[c for c in _CATS_ORDEN if c != "Todos"], width="small"),
                "principio_activo": st.column_config.TextColumn("Principio Activo", width="medium"),
                "para_que_sirve":   st.column_config.TextColumn("Para qué sirve", width="large"),
                "cultivos":         st.column_config.TextColumn("Cultivos", width="small"),
                "dosis":            st.column_config.TextColumn("Dosis", width="small"),
                "proveedor":        st.column_config.TextColumn("Proveedor", width="small"),
                "observaciones":    st.column_config.TextColumn("Observaciones", width="medium"),
            },
            key="fichas_data_editor",
        )
        if st.button("💾 Guardar todos los cambios", key="fichas_save_all", type="primary"):
            from datetime import datetime
            _ts  = datetime.now().strftime("%Y-%m-%d %H:%M")
            _cnt = 0
            for _, row in edited.iterrows():
                guardar_ficha(row["nombre"], {
                    "principio_activo": row.get("principio_activo", ""),
                    "categoria":        row.get("categoria", ""),
                    "para_que_sirve":   row.get("para_que_sirve", ""),
                    "cultivos":         row.get("cultivos", ""),
                    "dosis":            row.get("dosis", ""),
                    "proveedor":        row.get("proveedor", ""),
                    "observaciones":    row.get("observaciones", ""),
                    "actualizado_en":   _ts,
                })
                _cnt += 1
            st.success(f"✅ {_cnt} fichas guardadas.")
            _rerun_fragment()

    # ══════════════════════════════════════════════════════════════════════════
    # MODO: COMPARAR PRODUCTOS
    # ══════════════════════════════════════════════════════════════════════════
    elif modo == "⚖️ Comparar productos":
        st.caption("Seleccioná hasta 3 productos para comparar sus fichas lado a lado.")
        _opciones = [""] + todos_prods
        c1, c2, c3 = st.columns(3)
        with c1: p1 = st.selectbox("Producto 1", _opciones, key="cmp_p1")
        with c2: p2 = st.selectbox("Producto 2", _opciones, key="cmp_p2")
        with c3: p3 = st.selectbox("Producto 3", _opciones, key="cmp_p3")

        seleccionados = [p for p in [p1, p2, p3] if p]
        if not seleccionados:
            st.info("Seleccioná al menos un producto para ver su ficha.")
            return

        def _get_datos(nombre):
            f   = obtener_ficha(nombre)
            ini = _FICHAS_INICIALES.get(nombre, ("","","",""))
            cat = CATEGORIAS_PRODUCTOS.get(nombre, "")
            return {
                "Categoría":        cat,
                "Principio activo": f.get("principio_activo", ini[0]) if f else ini[0],
                "Para qué sirve":   f.get("para_que_sirve",   ini[1]) if f else ini[1],
                "Cultivos":         f.get("cultivos",         ini[2]) if f else ini[2],
                "Dosis":            f.get("dosis",            ini[3]) if f else ini[3],
                "Proveedor":        f.get("proveedor",        "")     if f else "",
            }

        datos = {p: _get_datos(p) for p in seleccionados}

        # Encabezados con color por categoría
        _hdr_cols = st.columns(len(seleccionados))
        for i, prod in enumerate(seleccionados):
            cat  = datos[prod]["Categoría"]
            col  = _CAT_COLOR.get(cat, "#555")
            _hdr_cols[i].html(f"""
            <div style="background:{col}18;border-left:3px solid {col};border-radius:6px;padding:10px 14px">
              <div style="font-weight:700;color:{col};font-size:0.95rem">{prod}</div>
              <span style="background:{col};color:#fff;border-radius:3px;padding:1px 7px;font-size:0.7rem">{cat}</span>
            </div>""")

        st.markdown("")
        _campos_cmp = ["Principio activo","Para qué sirve","Cultivos","Dosis","Proveedor"]
        for campo in _campos_cmp:
            vals = [datos[p].get(campo, "—") or "—" for p in seleccionados]
            # Resaltar si todos difieren
            _row_cols = st.columns([1] + [2]*len(seleccionados))
            _row_cols[0].markdown(f"**{campo}**")
            for i, v in enumerate(vals):
                _row_cols[i+1].write(v)
            st.divider()

        # Botones de exportar ficha para cada producto seleccionado
        st.markdown("**Exportar fichas:**")
        _exp_cols = st.columns(len(seleccionados))
        for i, prod in enumerate(seleccionados):
            d = datos[prod]
            cat  = d["Categoría"]
            col  = _CAT_COLOR.get(cat, "#555")
            _html = _html_ficha_imprimible(prod, d["Principio activo"], d["Para qué sirve"],
                                           d["Cultivos"], d["Dosis"], d["Proveedor"], "", cat, col)
            _fname = prod.replace(" ","_").replace("/","_")[:40] + ".html"
            _exp_cols[i].download_button("🖨️ " + prod[:20] + "…" if len(prod)>20 else "🖨️ " + prod,
                                         data=_html.encode("utf-8"), file_name=_fname,
                                         mime="text/html", key=f"cmp_print_{i}")

with tab_fichas:
  if _tab_abierta(tab_fichas):
    try:
        _render_tab_fichas()
    except Exception as _e_fichas:
        st.error(f"Error en Fichas: {_e_fichas}")
        import traceback; st.code(traceback.format_exc())
