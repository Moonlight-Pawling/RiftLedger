"""Vista 1: Gestión CRUD de Regiones y Ligas competitivas."""

import pandas as pd
import streamlit as st

try:
    from src.common import CATEGORIAS_REGION
    from src.regiones_service import (
        actualizar_region,
        eliminar_region,
        listar_regiones_con_estadisticas,
    )
    from src.ui.dialogs import dialogo_crear_region
    from src.ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        fila_seleccionada,
        set_flash,
    )
except ImportError:
    from common import CATEGORIAS_REGION
    from regiones_service import (
        actualizar_region,
        eliminar_region,
        listar_regiones_con_estadisticas,
    )
    from ui.dialogs import dialogo_crear_region
    from ui.helpers import (
        ERRORES_NEGOCIO,
        boton_crear_inferior_derecha,
        fila_seleccionada,
        set_flash,
    )


def vista_regiones(client, db, puede_escribir: bool = True) -> None:
    """Renderiza el catálogo interactivo de regiones con filtros, edición y eliminación."""
    st.header("Regiones y Ligas")

    c1, c2 = st.columns([1, 2])
    f_cat = c1.selectbox("Categoría", ["Todas"] + CATEGORIAS_REGION, key="reg_f_cat")
    f_q = c2.text_input("Buscar por nombre, acrónimo, sede u organizador", key="reg_f_q")

    regiones = listar_regiones_con_estadisticas(db, f_cat, f_q)
    sel_idx = None

    if not regiones:
        st.info("No hay regiones registradas que coincidan con los filtros.")
    else:
        if puede_escribir:
            st.caption("Haz clic en una región de la cuadrícula para editarla o eliminarla.")
        filas = [
            {
                "Acrónimo": r["acronimo"],
                "Nombre": r["nombre"],
                "Categoría": r["categoria"],
                "Sede": r["sede"],
                "Organizador": r["organizador"],
                "Último Campeón": r["ultimo_campeon"],
                "Más Campeonatos": r["mas_campeonatos"],
                "Equipos": r["total_equipos"],
                "Jugadores": r["total_jugadores"],
                "Torneos": r["total_torneos"],
            }
            for r in regiones
        ]
        if puede_escribir:
            evento = st.dataframe(
                pd.DataFrame(filas),
                width="stretch",
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="grid_regiones",
            )
            sel_idx = fila_seleccionada(evento)
        else:
            st.dataframe(
                pd.DataFrame(filas),
                width="stretch",
                hide_index=True,
                key="grid_regiones",
            )

    if puede_escribir and boton_crear_inferior_derecha("+ Crear región", key="btn_open_crear_reg"):
        dialogo_crear_region(client, db)

    if puede_escribir and sel_idx is not None and sel_idx < len(regiones):
        reg = regiones[sel_idx]
        rid = str(reg["_id"])
        with st.container(border=True):
            st.subheader(f"Editar región: {reg['acronimo']} — {reg['nombre']}")

            ec1, ec2 = st.columns(2)
            e_nombre = ec1.text_input("Nombre", value=reg["nombre"], key=f"reg_e_nom_{rid}")
            e_acronimo = ec2.text_input("Acrónimo", value=reg["acronimo"], key=f"reg_e_acr_{rid}")
            ec3, ec4, ec5 = st.columns(3)
            e_sede = ec3.text_input("Sede", value=reg["sede"], key=f"reg_e_sede_{rid}")
            e_cat = ec4.selectbox(
                "Categoría",
                CATEGORIAS_REGION,
                index=CATEGORIAS_REGION.index(reg["categoria"]),
                key=f"reg_e_cat_{rid}",
            )
            e_org = ec5.text_input(
                "Organizador", value=reg["organizador"], key=f"reg_e_org_{rid}"
            )

            if st.button("Guardar cambios", type="primary", key=f"reg_u_btn_{rid}"):
                try:
                    actualizar_region(
                        client,
                        db,
                        reg["_id"],
                        {
                            "nombre": e_nombre,
                            "acronimo": e_acronimo,
                            "sede": e_sede,
                            "categoria": e_cat,
                            "organizador": e_org,
                        },
                    )
                    set_flash("success", f"Región '{e_acronimo.strip().upper()}' actualizada.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))

            st.divider()
            st.markdown("##### Zona de peligro")
            if st.button("Eliminar región", key=f"reg_d_btn_{rid}"):
                try:
                    eliminar_region(client, db, reg["_id"])
                    set_flash("success", f"Región '{reg['acronimo']}' eliminada.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))
