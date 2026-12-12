"""Vista 3: Gestión CRUD de Jugadores profesionales y agentes libres."""

from datetime import date
import pandas as pd
import streamlit as st

try:
    from src.common import ROLES_JUGADOR
    from src.jugadores_service import (
        actualizar_jugador,
        eliminar_jugador,
        listar_jugadores,
    )
    from src.regiones_service import listar_regiones
    from src.ui.dialogs import dialogo_crear_jugador
    from src.ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        set_flash,
    )
except ImportError:
    from common import ROLES_JUGADOR
    from jugadores_service import (
        actualizar_jugador,
        eliminar_jugador,
        listar_jugadores,
    )
    from regiones_service import listar_regiones
    from ui.dialogs import dialogo_crear_jugador
    from ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        date_a_datetime,
        fila_seleccionada,
        set_flash,
    )


def vista_jugadores(client, db, puede_escribir: bool = True) -> None:
    """Renderiza el catálogo de jugadores con filtros por región, rol, estado y texto libre."""
    st.header("Jugadores")
    regiones = listar_regiones(db)
    mapa_reg_label = {f"{r['acronimo']} - {r['nombre']}": r["_id"] for r in regiones}

    c1, c2, c3, c4 = st.columns(4)
    filtro_reg_opciones = {"Todas": None, **mapa_reg_label}
    f_reg = c1.selectbox("Región", list(filtro_reg_opciones.keys()), key="jug_f_reg")
    f_rol = c2.selectbox("Rol", ["Todos"] + ROLES_JUGADOR, key="jug_f_rol")
    f_est = c3.selectbox("Estado", ["Todos", "Free Agent", "Con equipo"], key="jug_f_est")
    f_q = c4.text_input("Buscar por alias, nombre, país o equipo", key="jug_f_q")

    jugadores = listar_jugadores(
        db,
        region_id=filtro_reg_opciones[f_reg],
        rol=f_rol,
        estado_filtro=f_est,
        busqueda=f_q,
    )
    sel_idx = None

    if not jugadores:
        st.info("No hay jugadores que coincidan con los filtros.")
    else:
        if puede_escribir:
            st.caption("Haz clic en un jugador de la cuadrícula para editarlo o eliminarlo.")
        filas = [
            {
                "Alias": j["alias"],
                "Nombre": j["nombre"],
                "Rol": j["rol"],
                "Estado": j["estado"],
                "Región": j["region_acronimo"],
                "País nacimiento": j["pais_nacimiento"],
                "País residencia": j["pais_residencia"],
                "Fecha nacimiento": j["fecha_nacimiento"].strftime("%Y-%m-%d"),
            }
            for j in jugadores
        ]
        if puede_escribir:
            evento = st.dataframe(
                pd.DataFrame(filas),
                width="stretch",
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="grid_jugadores",
            )
            sel_idx = fila_seleccionada(evento)
        else:
            st.dataframe(
                pd.DataFrame(filas),
                width="stretch",
                hide_index=True,
                key="grid_jugadores",
            )

    if puede_escribir and boton_crear_inferior_derecha(
        "+ Añadir jugador", key="btn_open_crear_jug"
    ):
        dialogo_crear_jugador(client, db, mapa_reg_label)

    if puede_escribir and sel_idx is not None and sel_idx < len(jugadores):
        jug = jugadores[sel_idx]
        jid = str(jug["_id"])
        with st.container(border=True):
            st.subheader(f"Editar jugador: {jug['alias']} ({jug['rol']})")

            reg_labels = list(mapa_reg_label.keys())
            reg_ids = list(mapa_reg_label.values())
            reg_idx = reg_ids.index(jug["region_id"]) if jug["region_id"] in reg_ids else 0

            jc1, jc2, jc3 = st.columns(3)
            e_nom = jc1.text_input("Nombre real", value=jug["nombre"], key=f"jug_e_nom_{jid}")
            e_alias = jc2.text_input("Alias", value=jug["alias"], key=f"jug_e_alias_{jid}")
            e_rol = jc3.selectbox(
                "Rol",
                ROLES_JUGADOR,
                index=ROLES_JUGADOR.index(jug["rol"]),
                key=f"jug_e_rol_{jid}",
            )

            jc4, jc5, jc6, jc7 = st.columns(4)
            e_pnac = jc4.text_input(
                "País de nacimiento", value=jug["pais_nacimiento"], key=f"jug_e_pnac_{jid}"
            )
            e_pres = jc5.text_input(
                "País de residencia", value=jug["pais_residencia"], key=f"jug_e_pres_{jid}"
            )
            e_reg = jc6.selectbox("Región", reg_labels, index=reg_idx, key=f"jug_e_reg_{jid}")
            e_fnac = jc7.date_input(
                "Fecha de nacimiento",
                value=jug["fecha_nacimiento"].date(),
                min_value=date(1975, 1, 1),
                max_value=date.today(),
                key=f"jug_e_fnac_{jid}",
            )
            st.text_input(
                "Estado actual (gestionado desde Equipos y Rosters)",
                value=jug["estado"],
                disabled=True,
                key=f"jug_e_est_{jid}",
            )

            if st.button("Guardar cambios", type="primary", key=f"jug_u_btn_{jid}"):
                try:
                    actualizar_jugador(
                        client,
                        db,
                        jug["_id"],
                        {
                            "nombre": e_nom,
                            "alias": e_alias,
                            "rol": e_rol,
                            "pais_nacimiento": e_pnac,
                            "pais_residencia": e_pres,
                            "region_id": mapa_reg_label[e_reg],
                            "fecha_nacimiento": date_a_datetime(e_fnac),
                        },
                    )
                    set_flash("success", f"Jugador '{e_alias.strip()}' actualizado.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))

            st.divider()
            st.markdown("##### Zona de peligro")
            if st.button("Eliminar jugador", key=f"jug_d_btn_{jid}"):
                try:
                    eliminar_jugador(client, db, jug["_id"])
                    set_flash("success", f"Jugador '{jug['alias']}' eliminado.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))
