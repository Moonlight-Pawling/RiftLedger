"""Vista 7: Dashboard de Analítica y Consultas Avanzadas (10 Pipelines + explain()).

Cada sub-pestaña está encapsulada en su propia función para separar claramente
los 10 pipelines del MongoDB Aggregation Framework sobre las 6 colecciones:
- ``_render_tab_equipos_y_titulos``: Pipelines #1 y #2.
- ``_render_tab_regiones_y_splits``: Pipelines #3 y #7.
- ``_render_tab_jugadores``: Pipelines #4 y #5.
- ``_render_tab_meta_campeones``: Pipelines #8 (Campeones) y #10 (Objetos y Baratijas).
- ``_render_tab_formatos_y_fearless``: Pipelines #6 y #9.
"""

import json
import altair as alt
import pandas as pd
import streamlit as st

try:
    from src.analitica_service import (
        analisis_formatos_y_series,
        dominancia_regional,
        estadisticas_jugadores_y_nacionalidades,
        explicar_pipeline,
        impacto_fearless_draft,
        meta_campeones_y_drafts,
        meta_objetos_y_builds,
        perfil_y_palmares_jugadores,
        ranking_equipos_premios_y_titulos,
        rendimiento_equipos_en_series,
        vista_integrada_temporada_local,
    )
    from src.common import ROLES_JUGADOR
    from src.ui.helpers import selector_subvista
except ImportError:
    from analitica_service import (
        analisis_formatos_y_series,
        dominancia_regional,
        estadisticas_jugadores_y_nacionalidades,
        explicar_pipeline,
        impacto_fearless_draft,
        meta_campeones_y_drafts,
        meta_objetos_y_builds,
        perfil_y_palmares_jugadores,
        ranking_equipos_premios_y_titulos,
        rendimiento_equipos_en_series,
        vista_integrada_temporada_local,
    )
    from common import ROLES_JUGADOR
    from ui.helpers import selector_subvista


def _mostrar_inspector_pipeline(db, meta: dict, titulo: str) -> None:
    """Muestra métricas reales de ``explain(executionStats)`` y el JSON del pipeline MongoDB."""
    with st.expander(f"Inspector técnico MongoDB — {titulo}", expanded=False):
        try:
            stats = explicar_pipeline(db, meta["coleccion"], meta["pipeline"])
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Colección", stats["coleccion"])
            c2.metric("Etapas", stats["etapas"])
            c3.metric("Acceso", stats["estrategia_acceso"])
            c4.metric("Docs examinados", stats["docs_examinados"])
            c5.metric("Tiempo (ms)", f"{stats['tiempo_ms']} ms")
        except Exception as e:
            st.caption(f"No se pudo ejecutar explain() con los permisos actuales: {e}")
        st.caption("Pipeline ejecutado mediante MongoDB Aggregation Framework:")
        st.code(
            json.dumps(meta["pipeline"], indent=2, ensure_ascii=False, default=str),
            language="json",
        )


def _render_tab_equipos_y_titulos(db) -> None:
    """Sub-pestaña 1: Ranking económico/títulos (Pipeline #1) y winrate en series (Pipeline #2)."""
    f1, f2, f3, f4 = st.columns(4)
    alcance = f1.selectbox("Alcance", ["Todos", "local", "internacional"], key="an_eq_alc")
    formato = f2.selectbox("Formato de series", ["Todos", "Bo1", "Bo3", "Bo5"], key="an_eq_fmt")
    min_series = f3.number_input("Mín. series jugadas", min_value=1, max_value=50, value=3, key="an_eq_min")
    limite = f4.slider("Top equipos", min_value=5, max_value=30, value=12, key="an_eq_lim")

    st.markdown("#### 1. Ranking de equipos por premios (USD) y títulos")
    q1 = ranking_equipos_premios_y_titulos(db, alcance=alcance, limite=limite, incluir_meta=True)
    datos_q1 = q1["datos"]
    if not datos_q1:
        st.info("No hay resultados de participantes registrados para este filtro.")
    else:
        df1 = pd.DataFrame(datos_q1)
        chart1 = (
            alt.Chart(df1)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("premios_totales_usd:Q", title="Premios acumulados (USD)"),
                y=alt.Y("equipo_acronimo:N", sort="-x", title="Equipo"),
                color=alt.Color("region:N", title="Región"),
                tooltip=[
                    alt.Tooltip("equipo_nombre:N", title="Equipo"),
                    alt.Tooltip("region:N", title="Región"),
                    alt.Tooltip("titulos:Q", title="Títulos"),
                    alt.Tooltip("titulos_internacionales:Q", title="Títulos Intl."),
                    alt.Tooltip("podios_top3:Q", title="Podios Top 3"),
                    alt.Tooltip("premios_totales_usd:Q", title="Premios (USD)", format="$,.0f"),
                ],
            )
            .properties(height=max(260, len(df1) * 26))
        )
        st.altair_chart(chart1, width="stretch")
        st.dataframe(
            df1[
                [
                    "ranking_global",
                    "equipo_acronimo",
                    "equipo_nombre",
                    "region",
                    "titulos",
                    "titulos_internacionales",
                    "podios_top3",
                    "torneos_jugados",
                    "premios_totales_usd",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "ranking_global": st.column_config.NumberColumn("#"),
                "equipo_acronimo": "Tag",
                "equipo_nombre": "Equipo",
                "region": "Región",
                "titulos": "Títulos",
                "titulos_internacionales": "Títulos Intl.",
                "podios_top3": "Podios",
                "torneos_jugados": "Torneos",
                "premios_totales_usd": st.column_config.NumberColumn("Premios (USD)", format="$%,.0f"),
            },
        )
    _mostrar_inspector_pipeline(db, q1, "Ranking de equipos por premios y títulos ($setWindowFields)")

    st.divider()
    st.markdown("#### 2. Rendimiento real en series y mapas")
    q2 = rendimiento_equipos_en_series(
        db, alcance=alcance, formato=formato, min_series=int(min_series), limite=limite, incluir_meta=True
    )
    datos_q2 = q2["datos"]
    if not datos_q2:
        st.info("No hay series suficientes con los filtros seleccionados.")
    else:
        df2 = pd.DataFrame(datos_q2)
        chart2 = (
            alt.Chart(df2)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("winrate_series_pct:Q", title="Winrate en series (%)", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("acronimo:N", sort="-x", title="Equipo"),
                color=alt.Color("region:N", title="Región"),
                tooltip=[
                    alt.Tooltip("nombre:N", title="Equipo"),
                    alt.Tooltip("region:N", title="Región"),
                    alt.Tooltip("series_jugadas:Q", title="Series"),
                    alt.Tooltip("series_ganadas:Q", title="Ganadas"),
                    alt.Tooltip("winrate_series_pct:Q", title="WR Series (%)"),
                    alt.Tooltip("winrate_mapas_pct:Q", title="WR Mapas (%)"),
                    alt.Tooltip("dif_mapas:Q", title="Dif. Mapas"),
                ],
            )
            .properties(height=max(260, len(df2) * 26))
        )
        st.altair_chart(chart2, width="stretch")
        st.dataframe(
            df2[
                [
                    "ranking_wr",
                    "acronimo",
                    "nombre",
                    "region",
                    "series_jugadas",
                    "series_ganadas",
                    "series_perdidas",
                    "winrate_series_pct",
                    "mapas_favor",
                    "mapas_contra",
                    "dif_mapas",
                    "winrate_mapas_pct",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "ranking_wr": "#",
                "acronimo": "Tag",
                "nombre": "Equipo",
                "region": "Región",
                "series_jugadas": "Series",
                "series_ganadas": "V",
                "series_perdidas": "D",
                "winrate_series_pct": st.column_config.NumberColumn("WR Series %", format="%.1f%%"),
                "mapas_favor": "M+",
                "mapas_contra": "M-",
                "dif_mapas": "Dif.",
                "winrate_mapas_pct": st.column_config.NumberColumn("WR Mapas %", format="%.1f%%"),
            },
        )
    _mostrar_inspector_pipeline(db, q2, "Rendimiento en series y mapas (doble $unwind + $denseRank)")


def _render_tab_regiones_y_splits(db) -> None:
    """Sub-pestaña 2: Dominancia regional (Pipeline #3) y splits integrados (Pipeline #7)."""
    st.markdown("#### 3. Dominancia regional: Internacional vs. Local")
    q3 = dominancia_regional(db, incluir_meta=True)
    datos_q3 = q3["datos"]
    if not datos_q3:
        st.info("No hay regiones registradas todavía.")
    else:
        df3 = pd.DataFrame(datos_q3)
        df3_t1 = df3[df3["categoria"] == "Tier 1"] if "categoria" in df3 else df3
        if not df3_t1.empty:
            df3_long = df3_t1.melt(
                id_vars=["region", "nombre"],
                value_vars=["premios_intl_usd", "prize_pool_local_usd"],
                var_name="origen",
                value_name="usd",
            )
            df3_long["origen"] = df3_long["origen"].replace(
                {
                    "premios_intl_usd": "Premios Internacionales",
                    "prize_pool_local_usd": "Prize Pool Local",
                }
            )
            chart3 = (
                alt.Chart(df3_long)
                .mark_bar(cornerRadiusEnd=4)
                .encode(
                    x=alt.X("region:N", title="Región Tier 1"),
                    y=alt.Y("usd:Q", title="USD"),
                    color=alt.Color("origen:N", title="Origen"),
                    xOffset="origen:N",
                    tooltip=[
                        alt.Tooltip("nombre:N", title="Liga"),
                        alt.Tooltip("origen:N", title="Categoría"),
                        alt.Tooltip("usd:Q", title="Monto (USD)", format="$,.0f"),
                    ],
                )
                .properties(height=300)
            )
            st.altair_chart(chart3, width="stretch")

        st.dataframe(
            df3[
                [
                    "region",
                    "nombre",
                    "categoria",
                    "equipos",
                    "jugadores",
                    "torneos_locales",
                    "titulos_intl",
                    "finales_intl",
                    "premios_intl_usd",
                    "prize_pool_local_usd",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "region": "Liga",
                "nombre": "Nombre",
                "categoria": "Tier",
                "equipos": "Equipos",
                "jugadores": "Jugadores",
                "torneos_locales": "Torneos Loc.",
                "titulos_intl": "Títulos Intl.",
                "finales_intl": "Finales Intl.",
                "premios_intl_usd": st.column_config.NumberColumn("Premios Intl.", format="$%,.0f"),
                "prize_pool_local_usd": st.column_config.NumberColumn("Prize Pool Local", format="$%,.0f"),
            },
        )
    _mostrar_inspector_pipeline(db, q3, "Dominancia regional ($lookup correlacionado + $facet)")

    st.divider()
    st.markdown("#### 7. Vista integrada de Splits locales: Fase Regular + Playoffs (auto-$lookup)")
    regiones_t1 = [r["acronimo"] for r in db.regiones.find({"categoria": "Tier 1"}).sort("acronimo", 1)]
    reg_sel = st.selectbox("Filtrar por liga Tier 1", ["Todas"] + regiones_t1, key="an_spl_reg")
    q7 = vista_integrada_temporada_local(db, region_acronimo=reg_sel, incluir_meta=True)
    datos_q7 = q7["datos"]
    if not datos_q7:
        st.info("No hay torneos locales de fase regular registrados para este filtro.")
    else:
        df7 = pd.DataFrame(datos_q7)
        st.dataframe(
            df7[["region", "periodo", "fase_regular", "playoffs", "campeon", "subcampeon", "prize_pool_total_usd"]],
            hide_index=True,
            width="stretch",
            column_config={
                "region": "Liga",
                "periodo": "Split / Estación",
                "fase_regular": "Fase regular",
                "playoffs": "Playoffs",
                "campeon": "Campeón",
                "subcampeon": "Subcampeón",
                "prize_pool_total_usd": st.column_config.NumberColumn("Prize Pool Total", format="$%,.0f"),
            },
        )
    _mostrar_inspector_pipeline(db, q7, "Auto-join Fase regular + Playoffs por torneo_base_id")


def _render_tab_jugadores(db) -> None:
    """Sub-pestaña 3: Demografía/imports (Pipeline #4) y palmarés 4-colecciones (Pipeline #5)."""
    st.markdown("#### 4. Demografía de jugadores, roles, nacionalidades e imports")
    q4 = estadisticas_jugadores_y_nacionalidades(db, incluir_meta=True)
    datos_q4 = q4["datos"]
    resumen_j = datos_q4.get("resumen_general") or []
    if not resumen_j:
        st.info("No hay jugadores registrados todavía.")
    else:
        r0 = resumen_j[0]
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Total jugadores", r0.get("total_jugadores", 0))
        k2.metric("En equipo", r0.get("total_jugadores", 0) - r0.get("total_free_agents", 0))
        k3.metric("Agentes libres", r0.get("total_free_agents", 0))
        k4.metric("Imports", r0.get("total_imports", 0))
        k5.metric("Edad promedio", f"{r0.get('edad_promedio', 0)} años")

        col_rol, col_pais = st.columns(2)
        with col_rol:
            df_rol = pd.DataFrame(datos_q4.get("por_rol") or [])
            if not df_rol.empty:
                st.caption("Distribución y edad promedio por rol")
                st.dataframe(
                    df_rol[["rol", "total", "en_equipo", "free_agents", "edad_promedio"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "rol": "Posición",
                        "total": "Total",
                        "en_equipo": "En equipo",
                        "free_agents": "Libres",
                        "edad_promedio": "Edad prom.",
                    },
                )
        with col_pais:
            df_pais = pd.DataFrame((datos_q4.get("por_pais_nacimiento") or [])[:12])
            if not df_pais.empty:
                st.caption("Top 12 países de nacimiento")
                chart_p = (
                    alt.Chart(df_pais)
                    .mark_bar(cornerRadiusEnd=4, color="#3b82f6")
                    .encode(
                        x=alt.X("jugadores:Q", title="Jugadores"),
                        y=alt.Y("pais:N", sort="-x", title="País"),
                        tooltip=[
                            alt.Tooltip("pais:N", title="País"),
                            alt.Tooltip("jugadores:Q", title="Total"),
                            alt.Tooltip("en_equipo:Q", title="En equipo"),
                            alt.Tooltip("imports:Q", title="Imports"),
                        ],
                    )
                    .properties(height=300)
                )
                st.altair_chart(chart_p, width="stretch")
    _mostrar_inspector_pipeline(db, q4, "Estadísticas de jugadores, nacionalidades e imports ($facet + $dateDiff)")

    st.divider()
    st.markdown("#### 5. Palmarés de jugadores activos (cruce de 4 colecciones)")
    regiones_disp = [r["acronimo"] for r in db.regiones.find({}).sort("acronimo", 1)]
    p1, p2, p3 = st.columns(3)
    reg_j = p1.selectbox("Región", ["Todas"] + regiones_disp, key="an_jug_reg")
    rol_j = p2.selectbox("Posición", ["Todos"] + ROLES_JUGADOR, key="an_jug_rol")
    lim_j = p3.slider("Límite jugadores", min_value=5, max_value=50, value=20, key="an_jug_lim")

    q5 = perfil_y_palmares_jugadores(
        db, region_acronimo=reg_j, rol=rol_j, limite=lim_j, incluir_meta=True
    )
    datos_q5 = q5["datos"]
    if not datos_q5:
        st.info("No hay jugadores activos con torneos para este filtro.")
    else:
        df5 = pd.DataFrame(datos_q5)
        st.dataframe(
            df5[
                [
                    "alias",
                    "nombre",
                    "rol",
                    "equipo",
                    "region",
                    "pais_nacimiento",
                    "titulos_2026",
                    "titulos_intl",
                    "torneos_jugados",
                    "premios_equipo_usd",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "alias": "Alias",
                "nombre": "Nombre real",
                "rol": "Rol",
                "equipo": "Equipo",
                "region": "Región",
                "pais_nacimiento": "País",
                "titulos_2026": "Títulos",
                "titulos_intl": "Títulos Intl.",
                "torneos_jugados": "Torneos",
                "premios_equipo_usd": st.column_config.NumberColumn("Premios del equipo", format="$%,.0f"),
            },
        )
    _mostrar_inspector_pipeline(db, q5, "Palmarés cruzando jugadores → equipos → regiones → torneos")


def _render_tab_meta_campeones(db) -> None:
    """Sub-pestaña 4: Meta competitivo de campeones y drafts 5v5 (Pipeline #8)."""
    st.markdown("#### 8. Meta competitivo de campeones y drafts 5v5")
    parches_bd = sorted([p for p in db.torneos.distinct("parche") if p], reverse=True)
    c1, c2, c3, c4, c5 = st.columns([1.1, 1.2, 1.1, 1.1, 1.2])
    alc_m = c1.selectbox("Alcance", ["Todos", "local", "internacional"], key="an_meta_alc")
    pos_m = c2.selectbox("Posición", ["Todas"] + ROLES_JUGADOR, key="an_meta_pos")
    par_m = c3.selectbox("Parche", ["Todos"] + parches_bd, key="an_meta_par")
    lim_m = c4.slider("Top campeones", min_value=5, max_value=40, value=15, key="an_meta_lim")
    solo_fl = c5.toggle("Solo Fearless Draft", value=False, key="an_meta_fl")

    q8 = meta_campeones_y_drafts(
        db,
        alcance=alc_m,
        posicion=pos_m,
        parche=par_m,
        solo_fearless=solo_fl,
        limite=lim_m,
        incluir_meta=True,
    )
    datos_q8 = q8["datos"]
    top_champs = datos_q8.get("top_campeones") or []
    if not top_champs:
        st.info("No hay partidas con drafts registrados para los filtros seleccionados.")
    else:
        df_top = pd.DataFrame(top_champs)
        chart_c = (
            alt.Chart(df_top)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("picks:Q", title="Total de selecciones (picks)"),
                y=alt.Y("campeon:N", sort="-x", title="Campeón"),
                color=alt.Color("clase:N", title="Clase"),
                tooltip=[
                    alt.Tooltip("campeon:N", title="Campeón"),
                    alt.Tooltip("clase:N", title="Clase"),
                    alt.Tooltip("subclase:N", title="Subclase"),
                    alt.Tooltip("picks:Q", title="Picks"),
                    alt.Tooltip("victorias:Q", title="Victorias"),
                    alt.Tooltip("winrate_pct:Q", title="Winrate (%)"),
                    alt.Tooltip("jugadores_unicos:Q", title="Jugadores únicos"),
                ],
            )
            .properties(height=max(280, len(df_top) * 24))
        )
        st.altair_chart(chart_c, width="stretch")

        st.dataframe(
            df_top[
                [
                    "ranking",
                    "miniatura_url",
                    "campeon",
                    "clase",
                    "subclase",
                    "picks",
                    "victorias",
                    "derrotas",
                    "winrate_pct",
                    "jugadores_unicos",
                    "torneos_presente",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "ranking": "#",
                "miniatura_url": st.column_config.ImageColumn("Icono", width="small"),
                "campeon": "Campeón",
                "clase": "Clase",
                "subclase": "Subclase",
                "picks": "Picks",
                "victorias": "V",
                "derrotas": "D",
                "winrate_pct": st.column_config.NumberColumn("Winrate %", format="%.1f%%"),
                "jugadores_unicos": "Jugadores",
                "torneos_presente": "Torneos",
            },
        )

        col_cl, col_ps = st.columns(2)
        with col_cl:
            st.caption("Distribución y winrate por clase")
            df_cl = pd.DataFrame(datos_q8.get("por_clase") or [])
            if not df_cl.empty:
                st.dataframe(
                    df_cl[["clase", "picks", "victorias", "winrate_pct", "campeones_distintos"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "clase": "Clase",
                        "picks": "Picks",
                        "victorias": "Victorias",
                        "winrate_pct": st.column_config.NumberColumn("Winrate %", format="%.1f%%"),
                        "campeones_distintos": "Campeones distintos",
                    },
                )
        with col_ps:
            st.caption("Diversidad de campeones por posición")
            df_ps = pd.DataFrame(datos_q8.get("por_posicion") or [])
            if not df_ps.empty:
                st.dataframe(
                    df_ps[["posicion", "picks", "campeones_distintos", "jugadores_unicos"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "posicion": "Posición",
                        "picks": "Picks",
                        "campeones_distintos": "Campeones distintos",
                        "jugadores_unicos": "Jugadores únicos",
                    },
                )
    _mostrar_inspector_pipeline(db, q8, "Meta de campeones ($unwind partidas + $lookup campeones + $facet)")

    st.divider()
    st.markdown("#### 10. Meta de objetos y baratijas en builds 5v5")
    q10 = meta_objetos_y_builds(db, alcance=alc_m, limite=lim_m, incluir_meta=True)
    datos_q10 = q10["datos"]
    top_objs = datos_q10.get("top_objetos") or []
    baratijas_meta = datos_q10.get("baratijas") or []
    por_cat_obj = datos_q10.get("por_categoria") or []
    if not top_objs and not baratijas_meta:
        st.info("No hay builds de objetos o baratijas registrados para los filtros seleccionados.")
    else:
        if top_objs:
            df_obj = pd.DataFrame(top_objs)
            chart_o = (
                alt.Chart(df_obj)
                .mark_bar(cornerRadiusEnd=4)
                .encode(
                    x=alt.X("equipado:Q", title="Veces equipado en partidas"),
                    y=alt.Y("objeto:N", sort="-x", title="Objeto"),
                    color=alt.Color("categoria:N", title="Categoría"),
                    tooltip=[
                        alt.Tooltip("objeto:N", title="Objeto"),
                        alt.Tooltip("categoria:N", title="Categoría"),
                        alt.Tooltip("costo_oro:Q", title="Costo (oro)"),
                        alt.Tooltip("equipado:Q", title="Veces equipado"),
                        alt.Tooltip("victorias:Q", title="Victorias"),
                        alt.Tooltip("winrate_pct:Q", title="Winrate (%)"),
                        alt.Tooltip("campeones_unicos:Q", title="Campeones únicos"),
                    ],
                )
                .properties(height=max(260, len(df_obj) * 24))
            )
            st.altair_chart(chart_o, width="stretch")

            st.dataframe(
                df_obj[
                    [
                        "ranking",
                        "miniatura_url",
                        "objeto",
                        "categoria",
                        "costo_oro",
                        "equipado",
                        "victorias",
                        "winrate_pct",
                        "campeones_unicos",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={
                    "ranking": "#",
                    "miniatura_url": st.column_config.ImageColumn("Ícono", width="small"),
                    "objeto": "Objeto",
                    "categoria": "Categoría",
                    "costo_oro": st.column_config.NumberColumn("Oro", format="%d g"),
                    "equipado": "Equipado",
                    "victorias": "Victorias",
                    "winrate_pct": st.column_config.NumberColumn("Winrate %", format="%.1f%%"),
                    "campeones_unicos": "Campeones",
                },
            )

        col_bar, col_cat = st.columns(2)
        with col_bar:
            st.caption("Distribución y winrate de baratijas")
            df_bar = pd.DataFrame(baratijas_meta)
            if not df_bar.empty:
                st.dataframe(
                    df_bar[["miniatura_url", "baratija", "equipado", "victorias", "winrate_pct"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "miniatura_url": st.column_config.ImageColumn("Ícono", width="small"),
                        "baratija": "Baratija",
                        "equipado": "Equipada",
                        "victorias": "Victorias",
                        "winrate_pct": st.column_config.NumberColumn("Winrate %", format="%.1f%%"),
                    },
                )
        with col_cat:
            st.caption("Equipamiento por categoría táctica")
            df_cat = pd.DataFrame(por_cat_obj)
            if not df_cat.empty:
                st.dataframe(
                    df_cat[["categoria", "equipado", "objetos_distintos", "oro_promedio", "winrate_pct"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "categoria": "Categoría",
                        "equipado": "Equipado",
                        "objetos_distintos": "Objetos distintos",
                        "oro_promedio": st.column_config.NumberColumn("Oro prom.", format="%d g"),
                        "winrate_pct": st.column_config.NumberColumn("Winrate %", format="%.1f%%"),
                    },
                )
    _mostrar_inspector_pipeline(db, q10, "Meta de objetos y baratijas ($unwind equipamiento + $lookup objetos + $facet)")


def _render_tab_formatos_y_fearless(db) -> None:
    """Sub-pestaña 5: Formatos Bo1/Bo3/Bo5 y Silver Scrapes (#6) + Impacto Fearless (#9)."""
    st.markdown("#### 6. Análisis de formatos (Bo1 / Bo3 / Bo5), barridas y Silver Scrapes (3–2)")
    q6 = analisis_formatos_y_series(db, incluir_meta=True)
    datos_q6 = q6["datos"]
    por_fmt = datos_q6.get("por_formato") or []
    silver = datos_q6.get("silver_scrapes") or []
    if not por_fmt:
        st.info("No hay series finalizadas registradas todavía.")
    else:
        df_fmt = pd.DataFrame(por_fmt)
        cols_fmt = st.columns(len(df_fmt))
        for idx_f, row_f in df_fmt.iterrows():
            cols_fmt[idx_f].metric(
                f"Series {row_f['formato']}",
                f"{row_f['total_series']} ({row_f['total_mapas']} mapas)",
                delta=f"{row_f['con_fearless']} con Fearless Draft",
            )
        st.dataframe(
            df_fmt[
                [
                    "formato",
                    "total_series",
                    "total_mapas",
                    "promedio_mapas",
                    "barridas",
                    "series_al_limite",
                    "pct_al_limite",
                    "con_fearless",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "formato": "Formato",
                "total_series": "Series",
                "total_mapas": "Mapas",
                "promedio_mapas": "Prom. mapas",
                "barridas": "Barridas",
                "series_al_limite": "Al límite",
                "pct_al_limite": st.column_config.NumberColumn("% Al límite", format="%.1f%%"),
                "con_fearless": "Con Fearless",
            },
        )
        if silver:
            st.markdown(f"**Series Silver Scrapes (Bo5 que llegaron a 3–2: {len(silver)})**")
            df_sil = pd.DataFrame(silver)
            st.dataframe(
                df_sil[["torneo", "alcance", "fase", "ronda", "equipo_a", "marcador", "equipo_b", "ganador"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "torneo": "Torneo",
                    "alcance": "Alcance",
                    "fase": "Fase",
                    "ronda": "Ronda",
                    "equipo_a": "Equipo A",
                    "marcador": "Marcador",
                    "equipo_b": "Equipo B",
                    "ganador": "Ganador",
                },
            )
    _mostrar_inspector_pipeline(db, q6, "Formatos Bo1/Bo3/Bo5, barridas y Silver Scrapes ($facet)")

    st.divider()
    st.markdown("#### 9. Impacto real del Fearless Draft en la diversidad de campeones")
    q9 = impacto_fearless_draft(db, incluir_meta=True)
    datos_q9 = q9["datos"]
    if not datos_q9:
        st.info("No hay series con drafts registrados todavía.")
    else:
        df9 = pd.DataFrame(datos_q9)
        chart9 = (
            alt.Chart(df9)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("formato:N", title="Formato de serie"),
                y=alt.Y("prom_campeones_unicos_serie:Q", title="Promedio de campeones únicos por serie"),
                color=alt.Color("modo:N", title="Modalidad de Draft"),
                tooltip=[
                    alt.Tooltip("formato:N", title="Formato"),
                    alt.Tooltip("modo:N", title="Modalidad"),
                    alt.Tooltip("series_analizadas:Q", title="Series"),
                    alt.Tooltip("mapas_totales:Q", title="Mapas"),
                    alt.Tooltip("prom_campeones_unicos_serie:Q", title="Prom. champs únicos/serie"),
                    alt.Tooltip("indice_diversidad_pct:Q", title="Índice de diversidad (%)"),
                ],
            )
            .properties(height=280)
        )
        st.altair_chart(chart9, width="stretch")
        st.dataframe(
            df9[
                [
                    "formato",
                    "modo",
                    "series_analizadas",
                    "mapas_totales",
                    "picks_totales",
                    "campeones_unicos_globales",
                    "prom_campeones_unicos_serie",
                    "indice_diversidad_pct",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "formato": "Formato",
                "modo": "Modalidad",
                "series_analizadas": "Series",
                "mapas_totales": "Mapas",
                "picks_totales": "Picks totales",
                "campeones_unicos_globales": "Champs distintos",
                "prom_campeones_unicos_serie": "Prom. únicos/serie",
                "indice_diversidad_pct": st.column_config.NumberColumn("Diversidad %", format="%.1f%%"),
            },
        )
    _mostrar_inspector_pipeline(db, q9, "Impacto de Fearless Draft ($reduce + $setUnion por serie)")


def vista_analitica(db) -> None:
    """Renderiza el panel global de métricas y despacha las 5 sub-pestañas analíticas."""
    st.subheader("Analítica y Consultas Avanzadas (MongoDB Aggregation Framework)")
    st.caption(
        "Consultas complejas en tiempo real sobre las 6 colecciones (`regiones`, `equipos`, "
        "`jugadores`, `campeones`, `objetos`, `torneos`) con inspección en vivo de pipelines y `explain()`."
    )

    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("Regiones", db.regiones.count_documents({}))
    m2.metric("Equipos", db.equipos.count_documents({}))
    m3.metric("Jugadores", db.jugadores.count_documents({}))
    m4.metric("Campeones", db.campeones.count_documents({}))
    m5.metric("Objetos", db.objetos.count_documents({}))
    m6.metric("Torneos", db.torneos.count_documents({}))

    sub = selector_subvista(
        "sub_analitica",
        [
            "Equipos y Títulos",
            "Regiones y Splits",
            "Jugadores",
            "Meta de Campeones y Objetos",
            "Formatos y Fearless Draft",
        ],
    )

    if sub == "Equipos y Títulos":
        _render_tab_equipos_y_titulos(db)
    elif sub == "Regiones y Splits":
        _render_tab_regiones_y_splits(db)
    elif sub == "Jugadores":
        _render_tab_jugadores(db)
    elif sub == "Meta de Campeones y Objetos":
        _render_tab_meta_campeones(db)
    elif sub == "Formatos y Fearless Draft":
        _render_tab_formatos_y_fearless(db)
