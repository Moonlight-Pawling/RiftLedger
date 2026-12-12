"""Vista 7: Administración de Usuarios y Roles nativos en MongoDB (RBAC)."""

import pandas as pd
import streamlit as st

try:
    from src.common import PermisoDenegadoError
    from src.ui.helpers import ERRORES_NEGOCIO, obtener_version_form, resetear_form, set_flash
    from src.users_service import (
        ROLES_DISPONIBLES,
        crear_usuario_db,
        eliminar_usuario_db,
        listar_usuarios,
    )
except ImportError:
    from common import PermisoDenegadoError
    from ui.helpers import ERRORES_NEGOCIO, obtener_version_form, resetear_form, set_flash
    from users_service import (
        ROLES_DISPONIBLES,
        crear_usuario_db,
        eliminar_usuario_db,
        listar_usuarios,
    )


def vista_usuarios(db, user: str) -> None:
    """Permite a usuarios con rol ``userAdmin`` listar, crear y eliminar cuentas RBAC."""
    st.header("Administración de Usuarios y Roles (MongoDB RBAC)")
    try:
        usuarios = listar_usuarios(db)
        filas_u = [
            {
                "Usuario": u["user"],
                "Base": u["db"],
                "Roles": ", ".join(r["role"] for r in u.get("roles", [])),
            }
            for u in usuarios
        ]
        st.dataframe(pd.DataFrame(filas_u), width="stretch", hide_index=True)

        st.markdown("#### Crear nuevo usuario")
        v = obtener_version_form("rb")
        c1, c2, c3 = st.columns(3)
        nuevo_user = c1.text_input("Nuevo usuario", key=f"rb_user_{v}")
        nueva_pwd = c2.text_input("Contraseña", type="password", key=f"rb_pwd_{v}")
        perfil = c3.selectbox(
            "Perfil de permisos", list(ROLES_DISPONIBLES.keys()), key=f"rb_perf_{v}"
        )

        if st.button("Crear usuario", type="primary", key=f"rb_btn_c_{v}"):
            try:
                crear_usuario_db(db, nuevo_user, nueva_pwd, perfil)
                resetear_form("rb")
                set_flash("success", f"Usuario '{nuevo_user.strip()}' creado con éxito.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))

        st.markdown("#### Eliminar usuario")
        otros = [u["user"] for u in usuarios if u["user"] != user]
        if otros:
            u_del = st.selectbox("Selecciona usuario a eliminar", otros, key="rb_del_sel")
            if st.button("Eliminar usuario seleccionado", key="rb_btn_d"):
                try:
                    eliminar_usuario_db(db, u_del, user)
                    set_flash("success", f"Usuario '{u_del}' eliminado.")
                    st.rerun()
                except ERRORES_NEGOCIO as e:
                    st.error(str(e))
        else:
            st.caption("No hay otros usuarios para eliminar.")

    except PermisoDenegadoError as e:
        st.warning(str(e))
