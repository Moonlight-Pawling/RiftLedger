"""Tema visual Hextech Dark & Gold, paleta Altair y encabezados de la aplicación.

Concentra toda la capa estética del proyecto:
- Registro del tema ``hextech_dark`` en Altair/Vega-Lite para gráficas oscuras.
- Emblema vectorial SVG ``HEXTECH_EMBLEM_SVG`` usado en el Hero y el panel lateral.
- Hoja de estilos CSS inyectada mediante variables ``:root`` (``inyectar_estilo_hextech``).
- Banner principal (``renderizar_hero_header``) y bienvenida previa al login.
"""

import html as html_lib
import altair as alt
import streamlit as st


HEXTECH_EMBLEM_SVG = """
<svg width="36" height="36" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
  <polygon points="32,3 58,18 58,46 32,61 6,46 6,18" fill="#0B192E" stroke="#C8AA6E" stroke-width="2.6"/>
  <polygon points="32,10 51,21 51,43 32,54 13,43 13,21" fill="none" stroke="#0AC8B9" stroke-width="1.3" stroke-opacity="0.75"/>
  <path d="M22 19H35C39.8 19 43 22 43 26.5C43 29.8 41 32.3 37.8 33.3L43.5 45H36.8L31.8 34.4H28V45H22V19ZM28 24.2V29.4H34.2C36 29.4 37.1 28.3 37.1 26.8C37.1 25.3 36 24.2 34.2 24.2H28Z" fill="#C8AA6E"/>
  <circle cx="43.5" cy="21.5" r="2.8" fill="#0AC8B9"/>
</svg>
""".strip()


def registrar_tema_altair_hextech() -> None:
    """Registra y activa la paleta oscura/dorada ``hextech_dark`` en Altair."""

    def _tema():
        return {
            "config": {
                "background": "transparent",
                "view": {"stroke": "transparent"},
                "axis": {
                    "domainColor": "#2A3C58",
                    "gridColor": "#1A2B45",
                    "tickColor": "#2A3C58",
                    "labelColor": "#CBD5E1",
                    "titleColor": "#C8AA6E",
                    "labelFontSize": 11,
                    "titleFontSize": 12,
                },
                "legend": {
                    "labelColor": "#E2E8F0",
                    "titleColor": "#C8AA6E",
                    "orient": "top",
                },
                "title": {"color": "#F0E6D2"},
                "range": {
                    "category": [
                        "#C8AA6E",
                        "#0AC8B9",
                        "#3B82F6",
                        "#F59E0B",
                        "#A855F7",
                        "#10B981",
                        "#EF4444",
                        "#EC4899",
                    ]
                },
            }
        }

    try:
        alt.themes.register("hextech_dark", _tema)
        alt.themes.enable("hextech_dark")
    except Exception:
        pass


def inyectar_estilo_hextech() -> None:
    """Inyecta la hoja de estilos CSS del tema LoL Esports / Hextech Dark & Gold."""
    st.markdown(
        """
        <style>
        :root {
            --hx-bg: #070E1A;
            --hx-panel: #0E1A2E;
            --hx-panel-2: #12233E;
            --hx-gold: #C8AA6E;
            --hx-gold-bright: #F0E6D2;
            --hx-gold-dim: rgba(200, 170, 110, 0.28);
            --hx-cyan: #0AC8B9;
            --hx-muted: #94A3B8;
        }

        /* Fondo principal con iluminación sutil Hextech */
        .stApp {
            background: radial-gradient(circle at 12% 0%, rgba(10, 200, 185, 0.08), transparent 36%),
                        radial-gradient(circle at 88% 4%, rgba(200, 170, 110, 0.09), transparent 40%),
                        var(--hx-bg);
        }
        .block-container {
            padding-top: 1.35rem;
            padding-bottom: 2.5rem;
        }

        /* Sidebar estilizado */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #091324 0%, #070E1A 100%);
            border-right: 1px solid var(--hx-gold-dim);
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 0.9rem;
        }

        /* Encabezado Hero principal */
        .hx-hero {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.9rem;
            padding: 1.05rem 1.35rem;
            margin-bottom: 0.95rem;
            border-radius: 12px;
            background: linear-gradient(135deg, rgba(16, 33, 60, 0.92) 0%, rgba(9, 19, 36, 0.94) 65%, rgba(12, 34, 48, 0.9) 100%);
            border: 1px solid var(--hx-gold-dim);
            border-left: 4px solid var(--hx-gold);
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        }
        .hx-hero-left {
            display: flex;
            align-items: center;
            gap: 0.9rem;
        }
        .hx-hero-title {
            margin: 0;
            font-size: 1.55rem;
            font-weight: 800;
            letter-spacing: 0.02em;
            color: var(--hx-gold-bright);
            line-height: 1.2;
        }
        .hx-hero-sub {
            margin: 0.2rem 0 0 0;
            font-size: 0.84rem;
            color: var(--hx-muted);
        }
        .hx-hero-pills {
            display: flex;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.45rem;
        }
        .hx-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.38rem;
            padding: 0.28rem 0.68rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 600;
            border: 1px solid var(--hx-gold-dim);
            background: rgba(7, 14, 26, 0.75);
            color: var(--hx-gold-bright);
        }
        .hx-pill-cyan {
            border-color: rgba(10, 200, 185, 0.4);
            color: #67F3E7;
        }
        .hx-pill-gold {
            border-color: rgba(200, 170, 110, 0.55);
            color: #E8CF97;
        }

        /* Tarjetas del Sidebar */
        .hx-side-brand {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.45rem 0.55rem 0.65rem 0.55rem;
            border-bottom: 1px solid var(--hx-gold-dim);
            margin-bottom: 0.35rem;
        }
        .hx-side-brand-title {
            font-size: 0.98rem;
            font-weight: 800;
            color: var(--hx-gold-bright);
            letter-spacing: 0.03em;
            line-height: 1.15;
        }
        .hx-side-brand-sub {
            font-size: 0.71rem;
            color: var(--hx-gold);
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }
        .hx-side-card {
            background: rgba(14, 26, 46, 0.86);
            border: 1px solid rgba(200, 170, 110, 0.22);
            border-radius: 10px;
            padding: 0.72rem 0.82rem;
            margin-bottom: 0.25rem;
        }
        .hx-side-label {
            font-size: 0.69rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--hx-gold);
            margin-bottom: 0.42rem;
        }
        .hx-side-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 0.79rem;
            color: #CBD5E1;
            padding: 0.16rem 0;
        }
        .hx-side-row strong {
            color: var(--hx-gold-bright);
            font-weight: 600;
        }
        .hx-dot-ok {
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #10B981;
            box-shadow: 0 0 8px #10B981;
            margin-right: 6px;
        }
        .hx-dot-warn {
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #F59E0B;
            box-shadow: 0 0 8px #F59E0B;
            margin-right: 6px;
        }
        .hx-badge {
            display: inline-block;
            padding: 0.15rem 0.52rem;
            border-radius: 999px;
            font-size: 0.71rem;
            font-weight: 700;
            letter-spacing: 0.03em;
        }
        .hx-badge-admin {
            background: rgba(200, 170, 110, 0.20);
            border: 1px solid rgba(200, 170, 110, 0.6);
            color: #F0D9A3;
        }
        .hx-badge-org {
            background: rgba(10, 200, 185, 0.16);
            border: 1px solid rgba(10, 200, 185, 0.5);
            color: #67F3E7;
        }
        .hx-badge-read {
            background: rgba(148, 163, 184, 0.16);
            border: 1px solid rgba(148, 163, 184, 0.45);
            color: #CBD5E1;
        }

        /* Mini KPIs 2x3 en sidebar */
        .hx-kpi-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 0.42rem;
            margin-top: 0.2rem;
        }
        .hx-kpi-item {
            background: rgba(7, 14, 26, 0.78);
            border: 1px solid rgba(200, 170, 110, 0.18);
            border-radius: 8px;
            padding: 0.42rem 0.52rem;
            text-align: center;
        }
        .hx-kpi-val {
            font-size: 1.05rem;
            font-weight: 800;
            color: var(--hx-gold-bright);
            line-height: 1.15;
        }
        .hx-kpi-lbl {
            font-size: 0.67rem;
            color: var(--hx-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-top: 0.1rem;
        }

        /* Cuadro de honor internacional en sidebar */
        .hx-hof-item {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.4rem;
            padding: 0.32rem 0.48rem;
            margin-top: 0.3rem;
            border-radius: 7px;
            background: rgba(7, 14, 26, 0.72);
            border-left: 3px solid var(--hx-gold);
            font-size: 0.77rem;
        }
        .hx-hof-event {
            color: #CBD5E1;
            font-weight: 600;
        }
        .hx-hof-champ {
            color: #F0D9A3;
            font-weight: 800;
        }

        /* Resultados del buscador global */
        .hx-search-hit {
            padding: 0.26rem 0.45rem;
            margin-top: 0.24rem;
            border-radius: 6px;
            background: rgba(7, 14, 26, 0.75);
            border: 1px solid rgba(10, 200, 185, 0.22);
            font-size: 0.76rem;
            color: #E2E8F0;
        }
        .hx-search-cat {
            font-size: 0.65rem;
            font-weight: 700;
            text-transform: uppercase;
            color: var(--hx-cyan);
            margin-right: 0.35rem;
        }

        /* Tarjetas de bienvenida (sin login) */
        .hx-welcome-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 1rem;
            margin-top: 0.85rem;
        }
        @media (max-width: 900px) {
            .hx-welcome-grid { grid-template-columns: 1fr; }
        }
        .hx-welcome-card {
            background: linear-gradient(160deg, rgba(16, 32, 58, 0.9) 0%, rgba(10, 20, 38, 0.9) 100%);
            border: 1px solid var(--hx-gold-dim);
            border-top: 3px solid var(--hx-gold);
            border-radius: 12px;
            padding: 1.15rem 1.2rem;
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.28);
        }
        .hx-welcome-card h4 {
            margin: 0 0 0.45rem 0;
            color: var(--hx-gold-bright);
            font-size: 1.02rem;
        }
        .hx-welcome-card p {
            margin: 0;
            color: #CBD5E1;
            font-size: 0.86rem;
            line-height: 1.48;
        }

        /* Métricas de Streamlit estilizadas */
        [data-testid="stMetric"] {
            background: rgba(14, 26, 46, 0.82);
            border: 1px solid rgba(200, 170, 110, 0.24);
            border-top: 2px solid var(--hx-gold);
            border-radius: 10px;
            padding: 0.7rem 0.9rem;
        }
        [data-testid="stMetricLabel"] {
            color: var(--hx-muted) !important;
            font-size: 0.78rem !important;
        }
        [data-testid="stMetricValue"] {
            color: var(--hx-gold-bright) !important;
        }

        /* Contenedores con borde y expanders */
        [data-testid="stVerticalBlockBorderWrapper"] {
            border-color: rgba(200, 170, 110, 0.26) !important;
            border-radius: 10px !important;
            background: rgba(14, 26, 46, 0.45);
        }
        [data-testid="stExpander"] {
            border: 1px solid rgba(200, 170, 110, 0.24) !important;
            border-radius: 10px !important;
            background: rgba(14, 26, 46, 0.52);
        }

        /* Botones primarios con estilo dorado Hextech */
        button[kind="primary"] {
            background: linear-gradient(180deg, #D2B475 0%, #A98643 100%) !important;
            color: #070E1A !important;
            font-weight: 700 !important;
            border: 1px solid #E5CE9A !important;
        }
        button[kind="primary"]:hover {
            background: linear-gradient(180deg, #E2C68A 0%, #BD9952 100%) !important;
            border-color: #F4E4BE !important;
        }

        /* Encabezados de sección */
        h1, h2, h3 {
            color: var(--hx-gold-bright) !important;
            letter-spacing: 0.015em;
        }
        hr {
            border-color: rgba(200, 170, 110, 0.22) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def renderizar_hero_header(
    parche_actual: str | None = None,
    api_online: bool = False,
    acid_activo: bool = False,
    conectado: bool = False,
) -> None:
    """Renderiza el encabezado principal estilo LoL Esports / Hextech con pills de estado."""
    pills = []
    if conectado:
        if acid_activo:
            pills.append(
                '<span class="hx-pill hx-pill-cyan"><span class="hx-dot-ok"></span>MongoDB 8 · ACID rs0</span>'
            )
        else:
            pills.append(
                '<span class="hx-pill"><span class="hx-dot-warn"></span>MongoDB Standalone</span>'
            )
    if parche_actual:
        dot = '<span class="hx-dot-ok"></span>' if api_online else '<span class="hx-dot-warn"></span>'
        etiqueta_api = f"Riot Parche {html_lib.escape(parche_actual)}"
        pills.append(f'<span class="hx-pill hx-pill-gold">{dot}{etiqueta_api}</span>')
    pills_html = "".join(pills)

    st.markdown(
        f"""
        <div class="hx-hero">
            <div class="hx-hero-left">
                {HEXTECH_EMBLEM_SVG}
                <div>
                    <h1 class="hx-hero-title">RiftLedger</h1>
                    <p class="hx-hero-sub">Gestor de Torneos, Rosters y Analítica de LoL Esports · MongoDB 8 Replica Set · Brackets &amp; Drafts 5v5</p>
                </div>
            </div>
            <div class="hx-hero-pills">{pills_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def renderizar_bienvenida_sin_login() -> None:
    """Renderiza la pantalla de bienvenida informativa antes de iniciar sesión."""
    st.markdown(
        """
        <div class="hx-side-card" style="padding: 1.05rem 1.25rem; margin-bottom: 0.6rem;">
            <div class="hx-side-label">Acceso seguro requerido</div>
            <div style="color:#F0E6D2; font-size:0.95rem;">
                Inicia sesión desde el <strong>panel lateral izquierdo</strong> con tus credenciales nativas de MongoDB
                (<code>rift_ledger_db</code>) para acceder al ecosistema competitivo.
            </div>
        </div>
        <div class="hx-welcome-grid">
            <div class="hx-welcome-card">
                <h4>Torneos, Brackets &amp; Fearless Draft</h4>
                <p>Administra ligas Tier 1/Tier 2 y eventos internacionales (First Stand, MSI, Worlds) con generador visual en español, interruptor Fearless Draft por serie y drafts 5v5 por mapa.</p>
            </div>
            <div class="hx-welcome-card">
                <h4>MongoDB 8 · ACID &amp; RBAC</h4>
                <p>Esquema documental híbrido validado con <code>$jsonSchema</code>, 22 índices, transacciones multi-documento en Replica Set <code>rs0</code> y perfiles nativos Administrador, Organizador y Analista.</p>
            </div>
            <div class="hx-welcome-card">
                <h4>Riot Data Dragon &amp; 9 Pipelines</h4>
                <p>Catálogo de campeones sincronizado en vivo con <code>parche_actual</code> y pestaña de Analítica Avanzada con gráficas interactivas e inspector en tiempo real de <code>explain()</code>.</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
