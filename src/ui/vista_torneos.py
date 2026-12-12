"""Vista 5: Gestión de Torneos, Fases, Brackets visuales, Series, Fearless Draft y Drafts 5v5.

Descompuesta en sub-componentes cohesivos para facilitar su lectura y mantenimiento:
- ``_render_configurador_fases``: Carga de plantillas oficiales y alta/baja de fases.
- ``_render_ajustes_liga``: Ajuste de cupos de clasificación y modalidad Round Robin.
- ``_render_formulario_nueva_serie``: Registro de nuevos enfrentamientos Bo1/Bo3/Bo5.
- ``_render_equipos_y_edicion_series``: Inscripción en fase y edición/eliminación de series.
- ``_render_draft_y_mapas_serie``: Interruptor Fearless Draft en vivo y editor de picks 5v5.
- ``_render_fases_y_bracket``: Orquestador del bracket HTML/CSS y paneles operativos.
- ``_render_resultados_y_premios``: Posiciones finales y distribución del Prize Pool.
- ``_render_editar_eliminar_torneo``: Edición de parche, premios, fechas y eliminación.
- ``vista_torneos``: Cuadrícula filtrable y enrutador de las subvistas del torneo seleccionado.
"""

from datetime import date
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

try:
    from src.bracket_renderer import renderizar_draft_serie_html, renderizar_fase_html
    from src.campeones_service import listar_campeones
    from src.common import (
        FORMATOS_SERIE,
        PLANTILLAS_TORNEO,
        ROLES_JUGADOR,
        RONDAS_POR_TIPO_FASE,
        TIPOS_FASE_INTERNACIONAL,
        TIPOS_FASE_LOCAL,
        VICTORIAS_POR_FORMATO,
    )
    from src.equipos_service import listar_equipos
    from src.objetos_service import listar_objetos
    from src.regiones_service import listar_regiones
    from src.torneos_service import (
        actualizar_fearless_serie,
        actualizar_resultado_serie,
        actualizar_torneo,
        agregar_fase,
        aplicar_plantilla_fases,
        asignar_equipos_a_fase,
        calcular_estado_fase,
        configurar_fase_liga,
        eliminar_fase,
        eliminar_participante,
        eliminar_partida_de_serie,
        eliminar_serie,
        eliminar_torneo,
        listar_torneos,
        registrar_participante,
        registrar_partida_en_serie,
        registrar_serie,
    )
    from src.ui.dialogs import dialogo_crear_torneo
    from src.ui.helpers import (
        ERRORES_NEGOCIO,
        FECHA_MIN_FEARLESS,
        NOTA_HISTORICA_FEARLESS,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        obtener_info_parches_riot,
        obtener_version_form,
        resetear_form,
        selector_subvista,
        set_flash,
    )
except ImportError:
    from bracket_renderer import renderizar_draft_serie_html, renderizar_fase_html
    from campeones_service import listar_campeones
    from common import (
        FORMATOS_SERIE,
        PLANTILLAS_TORNEO,
        ROLES_JUGADOR,
        RONDAS_POR_TIPO_FASE,
        TIPOS_FASE_INTERNACIONAL,
        TIPOS_FASE_LOCAL,
        VICTORIAS_POR_FORMATO,
    )
    from equipos_service import listar_equipos
    from objetos_service import listar_objetos
    from regiones_service import listar_regiones
    from torneos_service import (
        actualizar_fearless_serie,
        actualizar_resultado_serie,
        actualizar_torneo,
        agregar_fase,
        aplicar_plantilla_fases,
        asignar_equipos_a_fase,
        calcular_estado_fase,
        configurar_fase_liga,
        eliminar_fase,
        eliminar_participante,
        eliminar_partida_de_serie,
        eliminar_serie,
        eliminar_torneo,
        listar_torneos,
        registrar_participante,
        registrar_partida_en_serie,
        registrar_serie,
    )
    from ui.dialogs import dialogo_crear_torneo
    from ui.helpers import (
        ERRORES_NEGOCIO,
        FECHA_MIN_FEARLESS,
        NOTA_HISTORICA_FEARLESS,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        obtener_info_parches_riot,
        obtener_version_form,
        resetear_form,
        selector_subvista,
        set_flash,
    )


def _render_configurador_fases(client, db, torneo: dict, fases: list[dict]) -> None:
    """Expander para aplicar plantillas oficiales, añadir fases individuales o eliminar fases."""
    tid = str(torneo["_id"])
    with st.expander(
        "Configurar fases / Cargar formato oficial (Worlds, MSI, First Stand, Local)",
        expanded=(len(fases) == 0),
    ):
        plantillas_disp = [
            k for k, info in PLANTILLAS_TORNEO.items() if info["alcance"] == torneo["alcance"]
        ]
        c_p1, c_p2 = st.columns([3, 1])
        plt_elegida = c_p1.selectbox(
            "Plantilla oficial de fases",
            plantillas_disp,
            key=f"brk_plt_{tid}",
        )
        c_p2.write("")
        c_p2.write("")
        if c_p2.button("Aplicar plantilla", type="primary", key=f"brk_plt_btn_{tid}"):
            try:
                aplicar_plantilla_fases(client, db, torneo["_id"], plt_elegida)
                set_flash("success", f"Formato '{plt_elegida}' aplicado a '{torneo['nombre']}'.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

        st.divider()
        st.markdown("**Agregar fase individual**")
        vf = obtener_version_form(f"fase_{tid}")
        tipos_permitidos = (
            TIPOS_FASE_INTERNACIONAL
            if torneo["alcance"] == "internacional"
            else TIPOS_FASE_LOCAL
        )
        if torneo["alcance"] == "local":
            st.caption("En torneos locales la fase **Play-In** está deshabilitada por reglamento.")
        cf1, cf2, cf3 = st.columns([2, 2, 1])
        tipo_nuevo = cf1.selectbox(
            "Tipo de fase", tipos_permitidos, key=f"brk_ftipo_{tid}_{vf}"
        )
        nom_nuevo = cf2.text_input(
            "Nombre de la fase",
            placeholder=f"Ej. {tipo_nuevo}",
            key=f"brk_fnom_{tid}_{vf}",
        )
        cupos_nuevo = None
        mod_nuevo = None
        if tipo_nuevo in ("Liga (Round Robin)", "Fase de Grupos"):
            cl1, cl2 = st.columns(2)
            cupos_nuevo = cl1.number_input(
                "Cupos que avanzan a Playoffs",
                min_value=1,
                max_value=16,
                value=6 if tipo_nuevo == "Liga (Round Robin)" else 2,
                step=1,
                key=f"brk_fcup_{tid}_{vf}",
            )
            if tipo_nuevo == "Liga (Round Robin)":
                mod_nuevo = cl2.selectbox(
                    "Modalidad de liga",
                    ["Single Round Robin", "Double Round Robin"],
                    key=f"brk_fmod_{tid}_{vf}",
                )
        cf3.write("")
        cf3.write("")
        if cf3.button("Agregar fase", key=f"brk_fadd_{tid}_{vf}"):
            try:
                agregar_fase(
                    client,
                    db,
                    torneo["_id"],
                    nom_nuevo.strip() or tipo_nuevo,
                    tipo_nuevo,
                    cupos_playoffs=int(cupos_nuevo) if cupos_nuevo else None,
                    modalidad_liga=mod_nuevo,
                )
                resetear_form(f"fase_{tid}")
                set_flash("success", f"Fase '{nom_nuevo.strip() or tipo_nuevo}' agregada.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

        if fases:
            st.divider()
            cd1, cd2 = st.columns([3, 1])
            f_del = cd1.selectbox(
                "Eliminar una fase",
                [f["nombre"] for f in fases],
                key=f"brk_fdel_sel_{tid}",
            )
            cd2.write("")
            cd2.write("")
            if cd2.button("Eliminar fase", key=f"brk_fdel_btn_{tid}"):
                try:
                    eliminar_fase(client, db, torneo["_id"], f_del)
                    set_flash("success", f"Fase '{f_del}' eliminada.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))


def _render_ajustes_liga(client, db, torneo: dict, fase: dict) -> None:
    """Permite ajustar cupos de Playoffs y modalidad Single/Double Round Robin en fases de tabla."""
    tid = str(torneo["_id"])
    fase_activa_nom = fase["nombre"]
    with st.expander("Ajustar cupos de clasificación y modalidad de liga"):
        cl_a, cl_b, cl_c = st.columns([1, 2, 1])
        cup_val = int(
            fase.get("cupos_playoffs") or (6 if fase["tipo"] == "Liga (Round Robin)" else 2)
        )
        nuevo_cupo = cl_a.number_input(
            "Top N clasifican",
            min_value=1,
            max_value=16,
            value=cup_val,
            step=1,
            key=f"brk_cfg_cup_{tid}_{fase_activa_nom}",
        )
        mods_liga = ["Single Round Robin", "Double Round Robin"]
        mod_act = fase.get("modalidad_liga") or "Single Round Robin"
        nueva_mod = (
            cl_b.selectbox(
                "Modalidad",
                mods_liga,
                index=mods_liga.index(mod_act) if mod_act in mods_liga else 0,
                key=f"brk_cfg_mod_{tid}_{fase_activa_nom}",
            )
            if fase["tipo"] == "Liga (Round Robin)"
            else None
        )
        cl_c.write("")
        cl_c.write("")
        if cl_c.button("Guardar ajuste", key=f"brk_cfg_btn_{tid}_{fase_activa_nom}"):
            try:
                configurar_fase_liga(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    cupos_playoffs=int(nuevo_cupo),
                    modalidad_liga=nueva_mod,
                )
                set_flash("success", f"Configuración de '{fase['nombre']}' actualizada.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))


def _render_formulario_nueva_serie(
    client, db, torneo: dict, fase: dict, equipos_eligibles: list[dict]
) -> None:
    """Formulario para registrar una nueva serie Bo1/Bo3/Bo5 con validación Fearless Draft."""
    tid = str(torneo["_id"])
    fase_activa_nom = fase["nombre"]

    with st.expander("Registrar serie / enfrentamiento", expanded=False):
        if len(equipos_eligibles) < 2:
            st.warning(
                "Necesitas al menos 2 equipos elegibles registrados para crear una serie."
            )
            return

        vs = obtener_version_form(f"ser_{tid}_{fase_activa_nom}")
        rondas_sug = RONDAS_POR_TIPO_FASE.get(fase["tipo"], ["Ronda 1"])
        c1, c2, c3 = st.columns(3)
        ronda_sel = c1.selectbox(
            "Ronda / Jornada / Grupo",
            rondas_sug,
            key=f"ser_rnd_{tid}_{fase_activa_nom}_{vs}",
        )
        default_fmt = (
            "Bo1"
            if fase["tipo"] == "Swiss Stage" and ronda_sel in ("0-0", "1-0", "0-1", "1-1")
            else (
                "Bo3"
                if fase["tipo"] in ("Liga (Round Robin)", "Swiss Stage", "Fase de Grupos")
                else "Bo5"
            )
        )
        fmt_sel = c2.selectbox(
            "Formato",
            FORMATOS_SERIE,
            index=FORMATOS_SERIE.index(default_fmt),
            key=f"ser_fmt_{tid}_{fase_activa_nom}_{vs}_{ronda_sel}",
        )
        est_sel = c3.selectbox(
            "Estado",
            ["finalizada", "pendiente"],
            key=f"ser_est_{tid}_{fase_activa_nom}_{vs}",
        )

        cf_dt, cf_fd = st.columns([1.2, 1.5])
        fecha_def = torneo["fecha_inicio"].date()
        fecha_serie = cf_dt.date_input(
            "Fecha del enfrentamiento",
            value=fecha_def,
            min_value=date(2011, 1, 1),
            key=f"ser_fecha_{tid}_{fase_activa_nom}_{vs}",
        )
        if fecha_serie >= FECHA_MIN_FEARLESS:
            cf_fd.write("")
            fearless_serie = cf_fd.toggle(
                "Fearless Draft",
                value=True,
                key=f"ser_fd_{tid}_{fase_activa_nom}_{vs}",
                help="Disponible desde el 14/07/2022 (LDL: Ultra Prime Academy vs. Young Miracles).",
            )
        else:
            fearless_serie = False
            cf_fd.caption(NOTA_HISTORICA_FEARLESS)

        ids_fase = set(fase.get("equipos_ids") or [])
        orden_eq = sorted(
            equipos_eligibles,
            key=lambda e: (0 if e["_id"] in ids_fase else 1, e["acronimo"]),
        )
        op_eq = {
            f"{e['acronimo']} - {e['nombre']} ({e['region_acronimo']})": e["_id"]
            for e in orden_eq
        }
        eq_keys = list(op_eq.keys())

        ca, cb = st.columns(2)
        eq_a_lbl = ca.selectbox(
            "Equipo A", eq_keys, index=0, key=f"ser_ea_{tid}_{fase_activa_nom}_{vs}"
        )
        eq_b_lbl = cb.selectbox(
            "Equipo B",
            eq_keys,
            index=1 if len(eq_keys) > 1 else 0,
            key=f"ser_eb_{tid}_{fase_activa_nom}_{vs}",
        )

        max_pts = VICTORIAS_POR_FORMATO[fmt_sel]
        if est_sel == "finalizada":
            sa_col, sb_col = st.columns(2)
            sc_a = sa_col.number_input(
                "Marcador A",
                min_value=0,
                max_value=max_pts,
                value=max_pts,
                step=1,
                key=f"ser_sa_{tid}_{fase_activa_nom}_{vs}_{fmt_sel}",
            )
            sc_b = sb_col.number_input(
                "Marcador B",
                min_value=0,
                max_value=max_pts,
                value=0,
                step=1,
                key=f"ser_sb_{tid}_{fase_activa_nom}_{vs}_{fmt_sel}",
            )
        else:
            sc_a, sc_b = 0, 0

        if st.button(
            "Guardar serie",
            type="primary",
            key=f"ser_add_{tid}_{fase_activa_nom}_{vs}",
        ):
            try:
                registrar_serie(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    ronda_sel,
                    fmt_sel,
                    op_eq[eq_a_lbl],
                    op_eq[eq_b_lbl],
                    int(sc_a),
                    int(sc_b),
                    est_sel,
                    fecha=date_a_datetime(fecha_serie),
                    fearless_draft=bool(fearless_serie),
                )
                resetear_form(f"ser_{tid}_{fase_activa_nom}")
                msg_extra = (
                    " Campeón y subcampeón actualizados automáticamente."
                    if ronda_sel == "Gran Final" and est_sel == "finalizada"
                    else ""
                )
                set_flash("success", f"Serie registrada en '{fase['nombre']}'.{msg_extra}")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))


def _render_equipos_y_edicion_series(
    client, db, torneo: dict, fase: dict, equipos_eligibles: list[dict]
) -> None:
    """Gestiona los equipos inscritos en la fase y la edición/eliminación de series existentes."""
    tid = str(torneo["_id"])
    fase_activa_nom = fase["nombre"]

    with st.expander("Equipos inscritos en esta fase", expanded=False):
        op_multi = {
            f"{e['acronimo']} - {e['nombre']} ({e['region_acronimo']})": e["_id"]
            for e in equipos_eligibles
        }
        actuales_labels = [
            lbl for lbl, eid in op_multi.items() if eid in (fase.get("equipos_ids") or [])
        ]
        seleccion_eq = st.multiselect(
            "Equipos en la fase",
            list(op_multi.keys()),
            default=actuales_labels,
            key=f"brk_eqs_{tid}_{fase_activa_nom}",
        )
        if st.button("Guardar equipos de la fase", key=f"brk_eqs_btn_{tid}_{fase_activa_nom}"):
            try:
                asignar_equipos_a_fase(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    [op_multi[lbl] for lbl in seleccion_eq],
                )
                set_flash("success", f"Equipos de '{fase['nombre']}' actualizados.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

    series_fase = fase.get("series") or []
    if not series_fase:
        return

    with st.expander("Editar / Eliminar serie existente"):
        op_ser = {
            f"[{s['ronda']}] {s['equipo_a_acronimo']} {s['score_a']}-{s['score_b']} {s['equipo_b_acronimo']} "
            f"({s['formato']} · {'FD' if s.get('fearless_draft') else 'Estándar'} · {s['estado']})": s
            for s in series_fase
        }
        s_lbl = st.selectbox(
            "Serie", list(op_ser.keys()), key=f"brk_sedit_sel_{tid}_{fase_activa_nom}"
        )
        ser_obj = op_ser[s_lbl]
        sid = ser_obj["serie_id"]
        max_s = VICTORIAS_POR_FORMATO[ser_obj["formato"]]

        fecha_ser_actual = (
            ser_obj["fecha"].date() if ser_obj.get("fecha") else torneo["fecha_inicio"].date()
        )
        e_fecha = st.date_input(
            "Fecha del enfrentamiento",
            value=fecha_ser_actual,
            min_value=date(2011, 1, 1),
            key=f"brk_sfecha_{sid}",
        )
        if e_fecha >= FECHA_MIN_FEARLESS:
            e_fd = st.toggle(
                "Fearless Draft",
                value=bool(ser_obj.get("fearless_draft", False)),
                key=f"brk_sfd_{sid}",
                help="Disponible desde el 14/07/2022 (LDL: Ultra Prime Academy vs. Young Miracles).",
            )
        else:
            e_fd = False
            st.caption(NOTA_HISTORICA_FEARLESS)

        e_est = st.selectbox(
            "Nuevo estado",
            ["finalizada", "pendiente"],
            index=0 if ser_obj["estado"] == "finalizada" else 1,
            key=f"brk_sest_{sid}",
        )
        cs1, cs2 = st.columns(2)
        e_sa = cs1.number_input(
            f"Marcador {ser_obj['equipo_a_acronimo']}",
            min_value=0,
            max_value=max_s,
            value=int(ser_obj["score_a"]),
            step=1,
            key=f"brk_ssa_{sid}",
        )
        e_sb = cs2.number_input(
            f"Marcador {ser_obj['equipo_b_acronimo']}",
            min_value=0,
            max_value=max_s,
            value=int(ser_obj["score_b"]),
            step=1,
            key=f"brk_ssb_{sid}",
        )
        cu, cd = st.columns(2)
        if cu.button("Actualizar", type="primary", key=f"brk_supd_{sid}"):
            try:
                actualizar_resultado_serie(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    sid,
                    int(e_sa),
                    int(e_sb),
                    e_est,
                    fecha=date_a_datetime(e_fecha),
                    fearless_draft=bool(e_fd),
                )
                set_flash("success", "Enfrentamiento actualizado.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))
        if cd.button("Eliminar", key=f"brk_sdel_{sid}"):
            try:
                eliminar_serie(client, db, torneo["_id"], fase["nombre"], sid)
                set_flash("success", "Serie eliminada.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))


def _render_draft_y_mapas_serie(
    client, db, torneo: dict, fase: dict, equipos_mapa: dict, puede_escribir: bool = True
) -> None:
    """Visualiza el draft HTML por mapa, interruptor Fearless Draft y editor de picks 5v5."""
    tid = str(torneo["_id"])
    fase_activa_nom = fase["nombre"]
    series_fase = fase.get("series") or []
    if not series_fase:
        return

    st.divider()
    st.markdown("### Draft y Campeones Jugados por Mapa")
    op_draft_ser = {
        f"[{s['ronda']}] {s['equipo_a_acronimo']} {s['score_a']}-{s['score_b']} {s['equipo_b_acronimo']} "
        f"({s['formato']} · {'Fearless' if s.get('fearless_draft') else 'Estándar'} · "
        f"{len(s.get('partidas') or [])} mapa(s) con draft)": s
        for s in series_fase
    }
    etiqueta_sel = (
        "Selecciona un enfrentamiento para ver o editar los campeones jugados por cada jugador"
        if puede_escribir
        else "Selecciona un enfrentamiento para consultar los campeones jugados por cada jugador"
    )
    sel_dser_lbl = st.selectbox(
        etiqueta_sel,
        list(op_draft_ser.keys()),
        key=f"draft_ser_sel_{tid}_{fase_activa_nom}",
    )
    ser_draft = op_draft_ser[sel_dser_lbl]
    dsid = ser_draft["serie_id"]
    fecha_d = (
        ser_draft["fecha"].date() if ser_draft.get("fecha") else torneo["fecha_inicio"].date()
    )
    fd_actual = bool(ser_draft.get("fearless_draft", False))

    # Interruptor visual en vivo para Fearless Draft (solo editable si puede_escribir y fecha >= 14/07/2022)
    c_fd_info, c_fd_sw = st.columns([2.2, 1.8])
    c_fd_info.caption(f"Fecha del enfrentamiento: **{fecha_d.strftime('%Y-%m-%d')}**")
    if not puede_escribir:
        c_fd_sw.caption(
            f"Modo de draft: **{'Fearless Draft' if fd_actual else 'Estándar'}**"
        )
    elif fecha_d >= FECHA_MIN_FEARLESS:
        nuevo_fd = c_fd_sw.toggle(
            "Fearless Draft en este enfrentamiento",
            value=fd_actual,
            key=f"draft_live_fd_{dsid}_{fd_actual}",
            help="Activado = ningún campeón puede repetirse entre mapas de este enfrentamiento.",
        )
        if nuevo_fd != fd_actual:
            try:
                actualizar_fearless_serie(
                    client, db, torneo["_id"], fase["nombre"], dsid, bool(nuevo_fd)
                )
                estado_txt = "activado" if nuevo_fd else "desactivado"
                set_flash(
                    "success",
                    f"Fearless Draft {estado_txt} para {ser_draft['equipo_a_acronimo']} vs {ser_draft['equipo_b_acronimo']}.",
                )
                st.rerun()
            except ERRORES_NEGOCIO as e:
                set_flash("error", str(e))
                st.rerun()
    else:
        c_fd_sw.caption(NOTA_HISTORICA_FEARLESS)

    html_draft, alt_draft = renderizar_draft_serie_html(ser_draft)
    components.html(html_draft, height=alt_draft, scrolling=True)

    if not puede_escribir:
        return

    with st.expander("Registrar o editar campeones, objetos (máx. 6) y baratija de un mapa"):
        campeones_cat = listar_campeones(db)
        if not campeones_cat:
            st.warning(
                "No hay campeones sincronizados aún. Sincroniza el catálogo en la pestaña **Campeones**."
            )
            return

        objetos_cat = listar_objetos(db, tipo="Objetos")
        baratijas_cat = listar_objetos(db, tipo="Baratijas")
        op_objs = {f"{o['nombre']} ({o.get('costo_oro', 0)}g)": o for o in objetos_cat}
        obj_labels = list(op_objs.keys())
        obj_id_a_lbl = {o["_id"]: lbl for lbl, o in op_objs.items()}

        op_baratijas = {"Sin baratija": None}
        bar_id_a_lbl: dict = {}
        for b in baratijas_cat:
            op_baratijas[b["nombre"]] = b["_id"]
            bar_id_a_lbl[b["_id"]] = b["nombre"]
        bar_labels = list(op_baratijas.keys())

        if not objetos_cat and not baratijas_cat:
            st.caption(
                "Catálogo de objetos vacío: puedes guardar el draft de campeones ahora o sincronizar "
                "los objetos en la pestaña **Objetos** para registrar builds de hasta 6 objetos + baratija."
            )

        op_camps = {
            f"{c['nombre']} ({c['clase']} · {c['subclase']})": c for c in campeones_cat
        }
        camp_labels = list(op_camps.keys())
        camp_id_a_lbl = {c["_id"]: lbl for lbl, c in op_camps.items()}

        max_mapas_s = {"Bo1": 1, "Bo3": 3, "Bo5": 5}.get(ser_draft["formato"], 5)
        partidas_exist = {p["numero_mapa"]: p for p in (ser_draft.get("partidas") or [])}

        cd1, cd2 = st.columns(2)
        num_mapa_sel = cd1.selectbox(
            "Número de mapa",
            list(range(1, max_mapas_s + 1)),
            key=f"dr_mapa_{dsid}",
        )
        partida_prev = partidas_exist.get(num_mapa_sel)

        gan_opciones = {
            f"{ser_draft['equipo_a_acronimo']} - {ser_draft['equipo_a_nombre']}": ser_draft["equipo_a_id"],
            f"{ser_draft['equipo_b_acronimo']} - {ser_draft['equipo_b_nombre']}": ser_draft["equipo_b_id"],
        }
        gan_keys = list(gan_opciones.keys())
        gan_idx = (
            1
            if partida_prev and partida_prev.get("ganador_id") == ser_draft["equipo_b_id"]
            else 0
        )
        gan_lbl = cd2.selectbox(
            "Ganador del mapa", gan_keys, index=gan_idx, key=f"dr_gan_{dsid}_{num_mapa_sel}"
        )

        if fd_actual:
            usados_otros = sorted(
                {
                    pk["campeon_nombre"]
                    for m_num, p_o in partidas_exist.items()
                    if m_num != num_mapa_sel
                    for pk in (p_o.get("draft_a") or []) + (p_o.get("draft_b") or [])
                }
            )
            if usados_otros:
                st.info(
                    f"**Fearless Draft activo** — Campeones bloqueados (ya jugados en otros mapas): "
                    f"{', '.join(usados_otros)}"
                )

        eq_a_info = equipos_mapa.get(ser_draft["equipo_a_id"]) or {}
        eq_b_info = equipos_mapa.get(ser_draft["equipo_b_id"]) or {}
        roster_a = eq_a_info.get("roster_detallado") or {}
        roster_b = eq_b_info.get("roster_detallado") or {}

        prev_a = (
            {pk["posicion"]: pk for pk in (partida_prev.get("draft_a") or [])}
            if partida_prev
            else {}
        )
        prev_b = (
            {pk["posicion"]: pk for pk in (partida_prev.get("draft_b") or [])}
            if partida_prev
            else {}
        )

        col_da, col_db = st.columns(2)
        picks_a_in = []
        picks_b_in = []

        def _render_columna_draft(
            lado_clave: str,
            titulo_lado: str,
            acr_lado: str,
            roster_lado: dict,
            prev_lado: dict,
            offset_camp: int,
            destino: list[dict],
        ) -> None:
            st.markdown(f"**{titulo_lado}**")
            for idx_r, rol in enumerate(ROLES_JUGADOR):
                p_old = prev_lado.get(rol)
                alias_def = (
                    p_old["jugador_alias"]
                    if p_old
                    else (
                        roster_lado.get(rol)
                        if roster_lado.get(rol) and roster_lado.get(rol) != "Vacante"
                        else f"{acr_lado}_{rol.split()[0]}"
                    )
                )
                c_idx = (
                    camp_labels.index(camp_id_a_lbl[p_old["campeon_id"]])
                    if p_old and p_old.get("campeon_id") in camp_id_a_lbl
                    else min(idx_r + offset_camp, len(camp_labels) - 1)
                )
                r1, r2 = st.columns([1, 2])
                al_val = r1.text_input(
                    f"{rol} (Jugador)",
                    value=alias_def,
                    key=f"dr_{lado_clave}_al_{dsid}_{num_mapa_sel}_{rol}",
                )
                ch_lbl = r2.selectbox(
                    f"{rol} (Campeón)",
                    camp_labels,
                    index=c_idx,
                    key=f"dr_{lado_clave}_ch_{dsid}_{num_mapa_sel}_{rol}",
                )

                sel_obj_ids = []
                sel_bar_id = None
                if obj_labels or len(bar_labels) > 1:
                    objs_prev_lbls = [
                        obj_id_a_lbl[o["objeto_id"]]
                        for o in (p_old.get("objetos") or [])
                        if isinstance(o, dict) and o.get("objeto_id") in obj_id_a_lbl
                    ][:6] if p_old else []
                    bar_prev = p_old.get("baratija") if p_old else None
                    bar_prev_lbl = (
                        bar_id_a_lbl.get(bar_prev.get("objeto_id"), "Sin baratija")
                        if isinstance(bar_prev, dict)
                        else "Sin baratija"
                    )
                    bar_idx = bar_labels.index(bar_prev_lbl) if bar_prev_lbl in bar_labels else 0

                    b1, b2 = st.columns([2.2, 1])
                    objs_sel = b1.multiselect(
                        f"Objetos {rol} (máx. 6)",
                        obj_labels,
                        default=objs_prev_lbls,
                        max_selections=6,
                        key=f"dr_{lado_clave}_obj_{dsid}_{num_mapa_sel}_{rol}",
                    )
                    bar_sel = b2.selectbox(
                        f"Baratija {rol}",
                        bar_labels,
                        index=bar_idx,
                        key=f"dr_{lado_clave}_bar_{dsid}_{num_mapa_sel}_{rol}",
                    )
                    sel_obj_ids = [op_objs[lbl]["_id"] for lbl in objs_sel]
                    sel_bar_id = op_baratijas[bar_sel]

                destino.append(
                    {
                        "posicion": rol,
                        "jugador_alias": al_val,
                        "campeon_id": op_camps[ch_lbl]["_id"],
                        "objetos_ids": sel_obj_ids,
                        "baratija_id": sel_bar_id,
                    }
                )

        with col_da:
            _render_columna_draft(
                "a",
                f"{ser_draft['equipo_a_acronimo']} (Lado Azul)",
                ser_draft["equipo_a_acronimo"],
                roster_a,
                prev_a,
                0,
                picks_a_in,
            )

        with col_db:
            _render_columna_draft(
                "b",
                f"{ser_draft['equipo_b_acronimo']} (Lado Rojo)",
                ser_draft["equipo_b_acronimo"],
                roster_b,
                prev_b,
                5,
                picks_b_in,
            )

        cb_g, cb_e = st.columns(2)
        if cb_g.button(
            f"Guardar draft del Mapa {num_mapa_sel}",
            type="primary",
            key=f"dr_save_{dsid}_{num_mapa_sel}",
        ):
            try:
                registrar_partida_en_serie(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    dsid,
                    int(num_mapa_sel),
                    gan_opciones[gan_lbl],
                    picks_a_in,
                    picks_b_in,
                )
                set_flash("success", f"Draft y builds del Mapa {num_mapa_sel} guardados correctamente.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

        if partida_prev and cb_e.button(
            f"Eliminar draft del Mapa {num_mapa_sel}",
            key=f"dr_del_{dsid}_{num_mapa_sel}",
        ):
            try:
                eliminar_partida_de_serie(
                    client,
                    db,
                    torneo["_id"],
                    fase["nombre"],
                    dsid,
                    int(num_mapa_sel),
                )
                set_flash("success", f"Draft del Mapa {num_mapa_sel} eliminado.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))


def _render_fases_y_bracket(
    client, db, torneo: dict, puede_escribir: bool = True
) -> None:
    """Orquesta el recorrido de fases, bracket visual HTML/CSS, series y drafts 5v5."""
    tid = str(torneo["_id"])
    fases = sorted(torneo.get("fases") or [], key=lambda x: x["orden"])

    filtro_reg_eq = torneo.get("region_id") if torneo["alcance"] == "local" else None
    equipos_eligibles = listar_equipos(db, region_id=filtro_reg_eq)
    equipos_mapa = {e["_id"]: e for e in equipos_eligibles}

    if fases:
        ruta = "  ➔  ".join(f"**{f['orden']}. {f['nombre']}** ({f['tipo']})" for f in fases)
        st.markdown(f"Recorrido del torneo: {ruta}")

    if puede_escribir:
        _render_configurador_fases(client, db, torneo, fases)

    if not fases:
        if not puede_escribir:
            st.info("Este torneo aún no tiene fases configuradas.")
        return

    nombres_fases = [f["nombre"] for f in fases]
    fase_activa_nom = st.radio(
        "Fase activa",
        nombres_fases,
        horizontal=True,
        key=f"brk_fase_activa_{tid}",
    )
    fase_idx = nombres_fases.index(fase_activa_nom)
    fase = fases[fase_idx]
    estado_fase = calcular_estado_fase(fase, equipos_mapa)

    html_bracket, altura_bracket = renderizar_fase_html(torneo, fase, estado_fase)
    components.html(html_bracket, height=altura_bracket, scrolling=True)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Equipos en fase", len(estado_fase["stats"]))
    m2.metric("Series registradas", len(fase.get("series") or []))
    m3.metric("Clasificados / Avanzan", len(estado_fase["avanzan"]))
    m4.metric("Eliminados", len(estado_fase["eliminados"]))

    if puede_escribir:
        if fase["tipo"] in ("Liga (Round Robin)", "Fase de Grupos"):
            _render_ajustes_liga(client, db, torneo, fase)

        if fase_idx + 1 < len(fases) and estado_fase["avanzan"]:
            sig_fase = fases[fase_idx + 1]
            if st.button(
                f"Promover {len(estado_fase['avanzan'])} clasificado(s) a '{sig_fase['nombre']}'",
                type="primary",
                key=f"brk_prom_{tid}_{fase_activa_nom}",
            ):
                try:
                    actuales_sig = list(sig_fase.get("equipos_ids") or [])
                    nuevos_ids = [e["equipo_id"] for e in estado_fase["avanzan"]]
                    asignar_equipos_a_fase(
                        client, db, torneo["_id"], sig_fase["nombre"], actuales_sig + nuevos_ids
                    )
                    set_flash("success", f"Clasificados promovidos a '{sig_fase['nombre']}'.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))

        col_ser, col_eq = st.columns([3, 2])
        with col_ser:
            _render_formulario_nueva_serie(client, db, torneo, fase, equipos_eligibles)
        with col_eq:
            _render_equipos_y_edicion_series(client, db, torneo, fase, equipos_eligibles)

    _render_draft_y_mapas_serie(
        client, db, torneo, fase, equipos_mapa, puede_escribir=puede_escribir
    )


def _render_resultados_y_premios(
    client, db, torneo: dict, puede_escribir: bool = True
) -> None:
    """Subvista de posiciones finales y asignación controlada del Prize Pool en USD."""
    tid = str(torneo["_id"])
    st.markdown("#### Posiciones Finales y Distribución de Prize Pool")

    participantes = sorted(
        torneo.get("participantes") or [], key=lambda p: p["posicion_final"]
    )
    repartido = sum(float(p["premio_usd"]) for p in participantes)
    disponible = max(0.0, float(torneo["prize_pool_usd"]) - repartido)

    m1, m2, m3 = st.columns(3)
    m1.metric("Prize Pool Total", f"${torneo['prize_pool_usd']:,.2f}")
    m2.metric("Premios Asignados", f"${repartido:,.2f}")
    m3.metric("Disponible", f"${disponible:,.2f}")

    if participantes:
        filas_p = [
            {
                "Posición": f"{p['posicion_final']}°",
                "Acrónimo": p["equipo_acronimo"],
                "Equipo": p["equipo_nombre"],
                "Premio (USD)": f"${p['premio_usd']:,.2f}",
            }
            for p in participantes
        ]
        st.dataframe(pd.DataFrame(filas_p), width="stretch", hide_index=True)
    else:
        st.info("Este torneo aún no tiene posiciones finales registradas.")

    if not puede_escribir:
        return

    st.markdown("#### Registrar posición final y premio")
    filtro_region_eq = torneo.get("region_id") if torneo["alcance"] == "local" else None
    equipos_eligibles = listar_equipos(db, region_id=filtro_region_eq)
    ya_inscritos = {p["equipo_id"] for p in participantes}
    disponibles_eq = [e for e in equipos_eligibles if e["_id"] not in ya_inscritos]

    if not disponibles_eq:
        st.caption(
            "No hay más equipos disponibles para registrar en este torneo "
            "(en torneos locales solo aplican equipos de la misma región)."
        )
    else:
        vp = obtener_version_form(f"part_{tid}")
        c1, c2, c3 = st.columns(3)
        op_eq = {
            f"{e['acronimo']} - {e['nombre']} ({e['region_acronimo']})": e
            for e in disponibles_eq
        }
        eq_lbl = c1.selectbox("Equipo", list(op_eq.keys()), key=f"part_eq_{tid}_{vp}")
        pos = c2.number_input(
            "Posición final", min_value=1, step=1, value=1, key=f"part_pos_{tid}_{vp}"
        )
        premio = c3.number_input(
            "Premio ganado (USD)",
            min_value=0.0,
            max_value=float(disponible) if disponible > 0 else 0.0,
            step=1000.0,
            value=0.0,
            key=f"part_premio_{tid}_{vp}",
        )
        if st.button("Registrar resultado", type="primary", key=f"part_add_{tid}_{vp}"):
            try:
                registrar_participante(
                    client,
                    db,
                    torneo["_id"],
                    op_eq[eq_lbl]["_id"],
                    int(pos),
                    float(premio),
                )
                resetear_form(f"part_{tid}")
                set_flash(
                    "success",
                    f"'{op_eq[eq_lbl]['nombre']}' registrado en {int(pos)}° lugar en '{torneo['nombre']}'.",
                )
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

    if participantes:
        st.markdown("#### Retirar resultado")
        op_rem = {
            f"{p['posicion_final']}° - {p['equipo_acronimo']} ({p['equipo_nombre']})": p["equipo_id"]
            for p in participantes
        }
        rem_lbl = st.selectbox(
            "Resultado a retirar", list(op_rem.keys()), key=f"part_rem_sel_{tid}"
        )
        if st.button("Retirar del torneo", key=f"part_rem_btn_{tid}"):
            try:
                eliminar_participante(client, db, torneo["_id"], op_rem[rem_lbl])
                set_flash("success", "Resultado retirado del torneo.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))


def _render_editar_eliminar_torneo(client, db, torneo: dict, parche_actual: str) -> None:
    """Subvista para actualizar metadatos del torneo (parche, prize pool, fin) o eliminarlo."""
    tid = str(torneo["_id"])
    st.markdown("#### Actualizar datos del torneo")
    ce_p1, ce_p2 = st.columns(2)
    nuevo_parche = ce_p1.text_input(
        "Parche del torneo",
        value=torneo.get("parche", parche_actual),
        placeholder=f"Ej. {parche_actual}",
        key=f"edit_parche_{tid}",
    )
    nuevo_prize = ce_p2.number_input(
        "Nuevo Prize Pool (USD)",
        min_value=0.0,
        step=5000.0,
        value=float(torneo["prize_pool_usd"]),
        key=f"edit_prize_{tid}",
    )
    usar_fin = st.checkbox(
        "Tiene fecha de fin",
        value=torneo.get("fecha_fin") is not None,
        key=f"edit_fin_chk_{tid}",
    )
    valor_fin = (
        torneo["fecha_fin"].date() if torneo.get("fecha_fin") else torneo["fecha_inicio"].date()
    )
    nueva_fin = (
        st.date_input(
            "Nueva fecha de fin",
            value=valor_fin,
            min_value=date(2011, 1, 1),
            key=f"edit_fin_dt_{tid}",
        )
        if usar_fin
        else None
    )

    if st.button("Guardar cambios", type="primary", key=f"tor_u_btn_{tid}"):
        try:
            actualizar_torneo(
                client,
                db,
                torneo["_id"],
                {
                    "parche": nuevo_parche.strip(),
                    "prize_pool_usd": float(nuevo_prize),
                    "fecha_fin": date_a_datetime(nueva_fin),
                },
            )
            set_flash("success", f"Torneo '{torneo['nombre']}' actualizado.")
            st.rerun()
        except ERRORES_NEGOCIO as e:
            st.error(str(e))

    st.divider()
    st.markdown("##### Zona de peligro")
    if st.button("Eliminar torneo", key=f"tor_d_btn_{tid}"):
        try:
            eliminar_torneo(client, db, torneo["_id"])
            set_flash("success", f"Torneo '{torneo['nombre']}' eliminado.")
            st.rerun()
        except ERRORES_NEGOCIO as e:
            st.error(str(e))


def vista_torneos(client, db, es_admin: bool, puede_escribir: bool = True) -> None:
    """Renderiza el catálogo de torneos y el panel detallado del torneo seleccionado."""
    st.header("Torneos")
    parche_actual, _, _ = obtener_info_parches_riot()
    regiones = listar_regiones(db)
    mapa_reg = {f"{r['acronimo']} - {r['nombre']}": r for r in regiones}

    parches_bd = sorted(
        [p for p in db.torneos.distinct("parche") if isinstance(p, str) and p.strip()],
        reverse=True,
    )
    c1, c2, c3, c4 = st.columns([1, 1.4, 1, 1.8])
    f_alcance = c1.selectbox("Alcance", ["Todos", "local", "internacional"], key="tor_f_alc")
    filtro_reg_op = {"Todas": None, **{k: v["_id"] for k, v in mapa_reg.items()}}
    f_reg_lbl = c2.selectbox("Región", list(filtro_reg_op.keys()), key="tor_f_reg")
    f_parche = c3.selectbox("Parche", ["Todos"] + parches_bd, key="tor_f_par")
    f_busqueda = c4.text_input("Buscar por nombre, liga o parche", key="tor_f_q")

    torneos = listar_torneos(
        db,
        f_alcance,
        f_busqueda,
        region_id=filtro_reg_op[f_reg_lbl],
        parche=f_parche,
    )
    sel_idx = None

    if not torneos:
        st.info("No hay torneos que coincidan con los filtros actuales.")
    else:
        st.caption(
            "Haz clic en un torneo de la cuadrícula para ver sus fases y brackets, resultados/premios o editarlo y eliminarlo."
            if puede_escribir
            else "Haz clic en un torneo de la cuadrícula para consultar sus fases, brackets, drafts y resultados."
        )
        filas = []
        for t in torneos:
            detalles = t.get("detalles_locales") or {}
            participantes = t.get("participantes") or []
            fases = t.get("fases") or []
            campeon = next(
                (p["equipo_nombre"] for p in participantes if p.get("posicion_final") == 1),
                "Sin definir",
            )
            periodo = detalles.get("estacion") or detalles.get("split") or "-"
            ruta_fases = " → ".join(
                f["nombre"] for f in sorted(fases, key=lambda x: x["orden"])
            )
            filas.append(
                {
                    "Nombre": t["nombre"],
                    "Liga": t.get("liga", "-"),
                    "Parche": t.get("parche", "-"),
                    "Alcance": t["alcance"],
                    "Estación / Split": periodo,
                    "Fase": detalles.get("fase", "-"),
                    "Fases Bracket": ruta_fases or "Sin configurar",
                    "Prize Pool (USD)": f"${t['prize_pool_usd']:,.2f}",
                    "Equipos": len(t.get("equipos_ids") or participantes),
                    "Campeón": campeon,
                    "Inicio": t["fecha_inicio"].strftime("%Y-%m-%d"),
                    "Fin": (
                        t["fecha_fin"].strftime("%Y-%m-%d")
                        if t.get("fecha_fin")
                        else "En curso / Sin definir"
                    ),
                }
            )
        evento = st.dataframe(
            pd.DataFrame(filas),
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="grid_torneos",
        )
        sel_idx = fila_seleccionada(evento)

    if puede_escribir and boton_crear_inferior_derecha("+ Añadir torneo", key="btn_open_crear_tor"):
        dialogo_crear_torneo(client, db, mapa_reg, es_admin, parche_actual)

    if sel_idx is not None and sel_idx < len(torneos):
        torneo = torneos[sel_idx]
        tid = str(torneo["_id"])
        with st.container(border=True):
            st.subheader(
                f"{torneo['nombre']} · Parche {torneo.get('parche', '-')} ({torneo['alcance']})"
            )
            opciones_sub_t = (
                ["Fases y Bracket", "Resultados y Premios", "Editar / Eliminar"]
                if puede_escribir
                else ["Fases y Bracket", "Resultados y Premios"]
            )
            sub_t = selector_subvista(f"sub_tor_det_{tid}", opciones_sub_t)

            if sub_t == "Fases y Bracket":
                _render_fases_y_bracket(client, db, torneo, puede_escribir=puede_escribir)
            elif sub_t == "Resultados y Premios":
                _render_resultados_y_premios(client, db, torneo, puede_escribir=puede_escribir)
            elif puede_escribir:
                _render_editar_eliminar_torneo(client, db, torneo, parche_actual)
