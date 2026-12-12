"""Vista 2: Gestión de Equipos y asignación atómica de Rosters 5v5."""

from datetime import date
import pandas as pd
import streamlit as st

try:
    from src.common import ESTADOS_EQUIPO, ROLES_JUGADOR
    from src.equipos_service import (
        actualizar_equipo,
        asignar_jugador_a_roster,
        eliminar_equipo,
        liberar_posicion_roster,
        listar_equipos,
    )
    from src.jugadores_service import listar_jugadores
    from src.regiones_service import listar_regiones
    from src.ui.dialogs import dialogo_crear_equipo
    from src.ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        selector_subvista,
        set_flash,
    )
except ImportError:
    from common import ESTADOS_EQUIPO, ROLES_JUGADOR
    from equipos_service import (
        actualizar_equipo,
        asignar_jugador_a_roster,
        eliminar_equipo,
        liberar_posicion_roster,
        listar_equipos,
    )
    from jugadores_service import listar_jugadores
    from regiones_service import listar_regiones
    from ui.dialogs import dialogo_crear_equipo
    from ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        selector_subvista,
        set_flash,
    )


def _render_editor_equipo(client, db, eq: dict, mapa_reg_label: dict) -> None:
    """Formulario de edición de metadatos generales, estado y esponsores de un equipo."""
    eid = str(eq["_id"])
    reg_labels = list(mapa_reg_label.keys())
    reg_ids = list(mapa_reg_label.values())
    reg_idx = reg_ids.index(eq["region_id"]) if eq["region_id"] in reg_ids else 0

    ec1, ec2, ec3 = st.columns(3)
    e_nom = ec1.text_input("Nombre", value=eq["nombre"], key=f"eq_e_nom_{eid}")
    e_acr = ec2.text_input("Acrónimo", value=eq["acronimo"], key=f"eq_e_acr_{eid}")
    e_reg = ec3.selectbox("Región", reg_labels, index=reg_idx, key=f"eq_e_reg_{eid}")

    ec4, ec5, ec6 = st.columns(3)
    e_sede = ec4.text_input("Sede", value=eq["sede"], key=f"eq_e_sede_{eid}")
    e_ubi = ec5.text_input("Ubicación", value=eq["ubicacion"], key=f"eq_e_ubi_{eid}")
    e_fund = ec6.date_input(
        "Fundado en",
        value=eq["fundado_en"].date(),
        min_value=date(1990, 1, 1),
        max_value=date.today(),
        key=f"eq_e_fund_{eid}",
    )

    ce1, ce2 = st.columns(2)
    est_actual = eq.get("estado", "Activo")
    est_idx = ESTADOS_EQUIPO.index(est_actual) if est_actual in ESTADOS_EQUIPO else 0
    e_estado = ce1.selectbox("Estado", ESTADOS_EQUIPO, index=est_idx, key=f"eq_e_est_{eid}")
    e_nnom = (
        ce2.text_input(
            "Nuevo nombre del equipo",
            value=eq.get("nuevo_nombre") or "",
            key=f"eq_e_nnom_{eid}",
        )
        if e_estado == "Cambio de nombre"
        else None
    )

    e_esp = st.text_input(
        "Esponsores (separados por coma)",
        value=", ".join(eq.get("esponsores", [])),
        key=f"eq_e_esp_{eid}",
    )

    if st.button("Guardar cambios", type="primary", key=f"eq_u_btn_{eid}"):
        try:
            actualizar_equipo(
                client,
                db,
                eq["_id"],
                {
                    "nombre": e_nom,
                    "acronimo": e_acr,
                    "sede": e_sede,
                    "ubicacion": e_ubi,
                    "fundado_en": date_a_datetime(e_fund),
                    "region_id": mapa_reg_label[e_reg],
                    "esponsores": e_esp,
                    "estado": e_estado,
                    "nuevo_nombre": e_nnom,
                },
            )
            set_flash("success", f"Equipo '{e_nom.strip()}' actualizado.")
            st.rerun()
        except ERRORES_NEGOCIO as e:
            st.error(str(e))


def _render_gestion_roster(client, db, eq: dict, puede_escribir: bool = True) -> None:
    """Subvista de asignación y liberación atómica (ACID) de las 5 posiciones del roster."""
    eid = str(eq["_id"])
    titulo_roster = (
        "#### Alineación actual (Transacción ACID Equipo ↔ Jugador)"
        if puede_escribir
        else "#### Alineación actual"
    )
    st.markdown(titulo_roster)
    roster_rows = [
        {"Posición": rol, "Jugador": eq["roster_detallado"][rol]} for rol in ROLES_JUGADOR
    ]
    st.dataframe(pd.DataFrame(roster_rows), width="stretch", hide_index=True)

    if not puede_escribir:
        return

    jugadores = listar_jugadores(db)
    if not jugadores:
        st.warning(
            "No hay jugadores registrados. Añade jugadores primero en la pestaña **Jugadores**."
        )
        return

    st.markdown("#### Asignar o cambiar jugador en una posición")
    rc1, rc2 = st.columns(2)
    posicion = rc1.selectbox("Posición del roster", ROLES_JUGADOR, key=f"ros_pos_{eid}")
    opciones_jug = {
        f"{j['alias']} ({j['rol']}) — {j['estado']} [{j['region_acronimo']}]": j
        for j in jugadores
    }
    jug_lbl = rc2.selectbox("Jugador a asignar", list(opciones_jug.keys()), key=f"ros_jug_{eid}")
    jugador_sel = opciones_jug[jug_lbl]

    if jugador_sel["rol"] != posicion:
        st.caption(
            f"Nota: el rol principal de **{jugador_sel['alias']}** es **{jugador_sel['rol']}**, "
            f"pero se asignará en **{posicion}**."
        )

    col_a, col_l = st.columns(2)
    if col_a.button("Asignar al roster", type="primary", key=f"ros_btn_asig_{eid}"):
        try:
            asignar_jugador_a_roster(client, db, eq["_id"], posicion, jugador_sel["_id"])
            set_flash(
                "success",
                f"'{jugador_sel['alias']}' asignado como {posicion} en '{eq['nombre']}'.",
            )
            st.rerun()
        except ERRORES_NEGOCIO as e:
            st.error(str(e))

    ocupante_actual = eq["roster_detallado"][posicion]
    if col_l.button(
        f"Liberar {posicion} ({ocupante_actual})",
        disabled=(ocupante_actual == "Vacante"),
        key=f"ros_btn_lib_{eid}",
    ):
        try:
            liberar_posicion_roster(client, db, eq["_id"], posicion)
            set_flash(
                "success",
                f"Posición {posicion} liberada; '{ocupante_actual}' ahora es Free Agent.",
            )
            st.rerun()
        except ERRORES_NEGOCIO as e:
            st.error(str(e))


def vista_equipos(client, db, puede_escribir: bool = True) -> None:
    """Renderiza el catálogo de equipos con filtros, edición, gestión de roster y baja."""
    st.header("Equipos y Rosters")
    regiones = listar_regiones(db)
    mapa_reg_label = {f"{r['acronimo']} - {r['nombre']}": r["_id"] for r in regiones}

    c1, c2, c3 = st.columns([1, 1, 2])
    filtro_reg_opciones = {"Todas": None, **mapa_reg_label}
    f_reg_lbl = c1.selectbox("Región", list(filtro_reg_opciones.keys()), key="eq_f_reg")
    f_est = c2.selectbox("Estado", ["Todos"] + ESTADOS_EQUIPO, key="eq_f_est")
    f_q = c3.text_input(
        "Buscar por nombre, acrónimo, sede, ubicación, nuevo nombre o esponsor", key="eq_f_q"
    )

    equipos = listar_equipos(
        db, region_id=filtro_reg_opciones[f_reg_lbl], busqueda=f_q, estado=f_est
    )
    sel_idx = None

    if not equipos:
        st.info("No hay equipos que coincidan con los filtros.")
    else:
        st.caption(
            "Haz clic en un equipo de la cuadrícula para modificar sus datos, gestionar su roster o eliminarlo."
            if puede_escribir
            else "Haz clic en un equipo de la cuadrícula para consultar su alineación."
        )
        filas = []
        for eq in equipos:
            r = eq["roster_detallado"]
            filas.append(
                {
                    "Acrónimo": eq["acronimo"],
                    "Nombre": eq["nombre"],
                    "Estado": eq.get("estado_etiqueta", eq.get("estado", "Activo")),
                    "Región": eq["region_acronimo"],
                    "Sede": eq["sede"],
                    "Ubicación": eq["ubicacion"],
                    "Fundado en": eq["fundado_en"].strftime("%Y-%m-%d"),
                    "Esponsores": ", ".join(eq.get("esponsores", [])),
                    "Top Laner": r["Top Laner"],
                    "Jungler": r["Jungler"],
                    "Mid Laner": r["Mid Laner"],
                    "ADCarry": r["ADCarry"],
                    "Support": r["Support"],
                }
            )
        evento = st.dataframe(
            pd.DataFrame(filas),
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="grid_equipos",
        )
        sel_idx = fila_seleccionada(evento)

    if puede_escribir and boton_crear_inferior_derecha("+ Crear equipo", key="btn_open_crear_eq"):
        dialogo_crear_equipo(client, db, mapa_reg_label)

    if sel_idx is not None and sel_idx < len(equipos):
        eq = equipos[sel_idx]
        eid = str(eq["_id"])
        with st.container(border=True):
            st.subheader(
                f"{eq['acronimo']} — {eq['nombre']} ({eq['region_acronimo']}) "
                f"[{eq.get('estado_etiqueta', eq.get('estado', 'Activo'))}]"
            )
            if not puede_escribir:
                _render_gestion_roster(client, db, eq, puede_escribir=False)
                return

            sub_eq = selector_subvista(
                f"sub_eq_det_{eid}", ["Editar equipo", "Gestionar Roster"]
            )

            if sub_eq == "Editar equipo":
                _render_editor_equipo(client, db, eq, mapa_reg_label)
            else:
                _render_gestion_roster(client, db, eq, puede_escribir=True)

            st.divider()
            st.markdown("##### Zona de peligro")
            if st.button("Eliminar equipo", key=f"eq_d_btn_{eid}"):
                try:
                    eliminar_equipo(client, db, eq["_id"])
                    set_flash(
                        "success",
                        f"Equipo '{eq['nombre']}' eliminado (sus jugadores pasaron a Free Agent).",
                    )
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))
