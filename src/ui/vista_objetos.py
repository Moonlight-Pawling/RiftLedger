"""Vista 5: Catálogo oficial de Objetos y Baratijas (sincronizado con Riot Data Dragon)."""

import pandas as pd
import streamlit as st

try:
    from src.common import CATEGORIAS_OBJETO
    from src.objetos_service import listar_objetos, sincronizar_objetos_desde_api
    from src.ui.helpers import ERRORES_NEGOCIO, obtener_info_parches_riot, set_flash
except ImportError:
    from common import CATEGORIAS_OBJETO
    from objetos_service import listar_objetos, sincronizar_objetos_desde_api
    from ui.helpers import ERRORES_NEGOCIO, obtener_info_parches_riot, set_flash


def vista_objetos(client, db, puede_escribir: bool = True) -> None:
    """Muestra el catálogo de objetos y baratijas en tarjetas o tabla y permite sincronizar con Riot API."""
    st.header("Objetos y Baratijas de League of Legends")
    parche_actual, _, api_online = obtener_info_parches_riot()

    versiones_bd = sorted(
        [v for v in db.objetos.distinct("version_ddragon") if isinstance(v, str) and v.strip()],
        reverse=True,
    )
    parche_bd_lbl = ", ".join(versiones_bd) if versiones_bd else "Sin sincronizar"

    estado_api_lbl = "en línea" if api_online else "sin conexión a Riot API"
    info_parche = (
        f"**Parche actual Riot API (`parche_actual`):** `{parche_actual}` ({estado_api_lbl}) · "
        f"**Catálogo en BD:** `{parche_bd_lbl}` · *Catálogo oficial de la Grieta del Invocador "
        f"(objetos y baratijas) sincronizado desde Data Dragon.*"
    )
    if puede_escribir:
        cs1, cs2 = st.columns([3, 1.5])
        cs1.info(info_parche)
        if cs2.button(
            f"Sincronizar desde Riot API ({parche_actual})",
            type="primary",
            width="stretch",
            key="obj_sync_api_btn",
        ):
            with st.spinner(
                f"Consultando Riot Data Dragon ({parche_actual}) y sincronizando objetos en MongoDB..."
            ):
                try:
                    res = sincronizar_objetos_desde_api(client, db)
                    obtener_info_parches_riot.clear()
                    set_flash(
                        "success",
                        f"Catálogo sincronizado con Riot Data Dragon **{res['parche_actual']}** "
                        f"({res['total_objetos']} objetos + {res['total_baratijas']} baratijas en API · "
                        f"{res['insertados']} nuevos · {res['actualizados']} actualizados).",
                    )
                    st.rerun()
                except (ConnectionError, *ERRORES_NEGOCIO) as e:
                    st.error(str(e))
    else:
        st.info(info_parche)

    total_en_bd = db.objetos.count_documents({})
    if total_en_bd == 0:
        if puede_escribir:
            st.warning(
                "Aún no hay objetos ni baratijas sincronizados en la base de datos. "
                f"Haz clic en **Sincronizar desde Riot API ({parche_actual})** para descargar el catálogo oficial."
            )
        else:
            st.warning(
                "Aún no hay objetos ni baratijas sincronizados en la base de datos. "
                "Un usuario con permisos de escritura debe sincronizar el catálogo desde Riot Data Dragon."
            )
        return

    c1, c2, c3, c4 = st.columns([1, 1.2, 2, 1])
    f_tipo = c1.selectbox("Tipo", ["Todos", "Objetos", "Baratijas"], key="obj_f_tipo")
    f_cat = c2.selectbox("Categoría", ["Todas"] + CATEGORIAS_OBJETO, key="obj_f_cat")
    f_q = c3.text_input("Buscar por nombre, efecto o ID Riot", key="obj_f_q")
    modo = c4.selectbox("Modo visual", ["Tarjetas", "Tabla"], key="obj_f_modo")

    objetos = listar_objetos(db, categoria=f_cat, tipo=f_tipo, busqueda=f_q)
    n_baratijas_bd = db.objetos.count_documents({"es_baratija": True})
    st.caption(
        f"Mostrando **{len(objetos)}** de **{total_en_bd}** registros "
        f"({total_en_bd - n_baratijas_bd} objetos y {n_baratijas_bd} baratijas)."
    )

    if not objetos:
        st.warning("No hay objetos ni baratijas que coincidan con los filtros actuales.")
    elif modo == "Tabla":
        filas = [
            {
                "Ícono": o["miniatura_url"],
                "Nombre": o["nombre"],
                "Tipo": "Baratija" if o.get("es_baratija") else "Objeto",
                "Categoría": o["categoria"],
                "Oro": int(o.get("costo_oro", 0)),
                "ID Riot": o["id_riot"],
                "Parche": o.get("version_ddragon", "-"),
                "Descripción": o["descripcion"],
            }
            for o in objetos
        ]
        st.dataframe(
            pd.DataFrame(filas),
            width="stretch",
            hide_index=True,
            column_config={
                "Ícono": st.column_config.ImageColumn("Ícono", width="small"),
                "Oro": st.column_config.NumberColumn("Oro", format="%d g"),
            },
        )
    else:
        por_pagina = 24
        total_pags = max(1, (len(objetos) + por_pagina - 1) // por_pagina)
        pag = (
            st.number_input(
                f"Página (1 a {total_pags})",
                min_value=1,
                max_value=total_pags,
                value=1,
                step=1,
                key="obj_pag",
            )
            if total_pags > 1
            else 1
        )
        inicio = (int(pag) - 1) * por_pagina
        lote = objetos[inicio : inicio + por_pagina]

        for i in range(0, len(lote), 3):
            cols = st.columns(3)
            for col, obj in zip(cols, lote[i : i + 3]):
                with col.container(border=True):
                    ci, ct = st.columns([1, 3])
                    ci.image(obj["miniatura_url"], width=64)
                    etiqueta_tipo = "Baratija" if obj.get("es_baratija") else f"{obj.get('costo_oro', 0)} oro"
                    ct.markdown(f"**{obj['nombre']}**")
                    ct.markdown(f"`{obj['categoria']}` · `{etiqueta_tipo}`")
                    ct.caption(f"ID Riot: {obj['id_riot']} · Parche {obj.get('version_ddragon', '-')}")
                    st.write(obj["descripcion"])
