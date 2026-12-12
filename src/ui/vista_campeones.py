"""Vista 4: Catálogo oficial de Campeones (solo lectura, sincronizado con Riot Data Dragon)."""

import pandas as pd
import streamlit as st

try:
    from src.campeones_service import listar_campeones, sincronizar_campeones_desde_api
    from src.common import CLASES_CAMPEON, SUBCLASES_POR_CLASE
    from src.ui.helpers import ERRORES_NEGOCIO, obtener_info_parches_riot, set_flash
except ImportError:
    from campeones_service import listar_campeones, sincronizar_campeones_desde_api
    from common import CLASES_CAMPEON, SUBCLASES_POR_CLASE
    from ui.helpers import ERRORES_NEGOCIO, obtener_info_parches_riot, set_flash


def vista_campeones(client, db, puede_escribir: bool = True) -> None:
    """Muestra el catálogo de campeones en tarjetas o tabla y permite sincronizar con Riot API."""
    st.header("Campeones de League of Legends")
    parche_actual, _, api_online = obtener_info_parches_riot()

    versiones_bd = sorted(
        [v for v in db.campeones.distinct("version_ddragon") if isinstance(v, str) and v.strip()],
        reverse=True,
    )
    parche_bd_lbl = ", ".join(versiones_bd) if versiones_bd else "Sin sincronizar"

    estado_api_lbl = "en línea" if api_online else "sin conexión a Riot API"
    info_parche = (
        f"**Parche actual Riot API (`parche_actual`):** `{parche_actual}` ({estado_api_lbl}) · "
        f"**Catálogo en BD:** `{parche_bd_lbl}` · *Catálogo de solo lectura sincronizado desde Data Dragon.*"
    )
    if puede_escribir:
        cs1, cs2 = st.columns([3, 1.5])
        cs1.info(info_parche)
        if cs2.button(
            f"Sincronizar desde Riot API ({parche_actual})",
            type="primary",
            width="stretch",
            key="camp_sync_api_btn",
        ):
            with st.spinner(
                f"Consultando Riot Data Dragon ({parche_actual}) y sincronizando MongoDB..."
            ):
                try:
                    res = sincronizar_campeones_desde_api(client, db)
                    obtener_info_parches_riot.clear()
                    detalle_nuevos = (
                        f" Nuevos: {', '.join(res['nuevos'])}." if res["nuevos"] else ""
                    )
                    set_flash(
                        "success",
                        f"Catálogo sincronizado con Riot Data Dragon **{res['parche_actual']}** "
                        f"({res['total_api']} campeones en API · {res['insertados']} nuevos · "
                        f"{res['actualizados']} actualizados).{detalle_nuevos}",
                    )
                    st.rerun()
                except (ConnectionError, *ERRORES_NEGOCIO) as e:
                    st.error(str(e))
    else:
        st.info(info_parche)

    total_en_bd = db.campeones.count_documents({})
    if total_en_bd == 0:
        if puede_escribir:
            st.warning(
                "Aún no hay campeones sincronizados en la base de datos. "
                f"Haz clic en **Sincronizar desde Riot API ({parche_actual})** para descargar el catálogo oficial."
            )
        else:
            st.warning(
                "Aún no hay campeones sincronizados en la base de datos. "
                "Un usuario con permisos de escritura debe sincronizar el catálogo desde Riot Data Dragon."
            )
        return

    c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
    f_clase = c1.selectbox("Clase", ["Todas"] + CLASES_CAMPEON, key="camp_f_cls")
    subclases_disp = (
        SUBCLASES_POR_CLASE[f_clase]
        if f_clase != "Todas"
        else [sc for lista in SUBCLASES_POR_CLASE.values() for sc in lista]
    )
    subclases_unicas = list(dict.fromkeys(subclases_disp))
    f_subclase = c2.selectbox("Subclase", ["Todas"] + subclases_unicas, key="camp_f_sub")
    f_q = c3.text_input("Buscar por nombre, título o biografía", key="camp_f_q")
    modo = c4.selectbox("Modo visual", ["Tarjetas", "Tabla"], key="camp_f_modo")

    campeones = listar_campeones(db, clase=f_clase, subclase=f_subclase, busqueda=f_q)
    st.caption(f"Mostrando **{len(campeones)}** de **{total_en_bd}** campeón(es) oficial(es).")

    if not campeones:
        st.warning("No hay campeones que coincidan con los filtros actuales.")
    elif modo == "Tabla":
        filas = [
            {
                "Miniatura": c["miniatura_url"],
                "Nombre": c["nombre"],
                "Título": c.get("titulo", ""),
                "Clase": c["clase"],
                "Subclase": c["subclase"],
                "Parche": c.get("version_ddragon", "-"),
                "Biografía": c["descripcion"],
            }
            for c in campeones
        ]
        st.dataframe(
            pd.DataFrame(filas),
            width="stretch",
            hide_index=True,
            column_config={
                "Miniatura": st.column_config.ImageColumn("Miniatura", width="small"),
            },
        )
    else:
        por_pagina = 24
        total_pags = max(1, (len(campeones) + por_pagina - 1) // por_pagina)
        pag = (
            st.number_input(
                f"Página (1 a {total_pags})",
                min_value=1,
                max_value=total_pags,
                value=1,
                step=1,
                key="camp_pag",
            )
            if total_pags > 1
            else 1
        )
        inicio = (int(pag) - 1) * por_pagina
        lote = campeones[inicio : inicio + por_pagina]

        for i in range(0, len(lote), 3):
            cols = st.columns(3)
            for col, camp in zip(cols, lote[i : i + 3]):
                with col.container(border=True):
                    ci, ct = st.columns([1, 3])
                    ci.image(camp["miniatura_url"], width=68)
                    ct.markdown(f"**{camp['nombre']}**")
                    if camp.get("titulo"):
                        ct.caption(camp["titulo"])
                    ct.markdown(f"`{camp['clase']}` · `{camp['subclase']}`")
                    st.write(camp["descripcion"])
