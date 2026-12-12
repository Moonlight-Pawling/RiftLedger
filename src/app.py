"""Punto de entrada principal de RiftLedger — Gestor de Torneos y Analítica de LoL Esports.

Este módulo actúa únicamente como orquestador ligero:
1. Configura la página Streamlit y registra el tema oscuro/dorado de Altair.
2. Inyecta el estilo Hextech y gestiona el acceso autenticado (RBAC MongoDB).
3. Abre la conexión segura ``MongoConnection`` y renderiza el Hero Header,
   el Centro de Control en el panel lateral y las 7 vistas modularizadas
   dentro de ``src/ui/``.
"""

import streamlit as st
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

try:
    from src.common import soporta_transacciones
    from src.db import MongoConnection
    from src.ui.helpers import SECCIONES_NAV, mostrar_flash, obtener_info_parches_riot
    from src.ui.sidebar import (
        buscar_global_sidebar,
        obtener_resumen_sidebar,
        panel_autenticacion,
        renderizar_sidebar_sesion,
    )
    from src.ui.theme import (
        inyectar_estilo_hextech,
        registrar_tema_altair_hextech,
        renderizar_bienvenida_sin_login,
        renderizar_hero_header,
    )
    from src.ui.vista_analitica import vista_analitica
    from src.ui.vista_campeones import vista_campeones
    from src.ui.vista_equipos import vista_equipos
    from src.ui.vista_jugadores import vista_jugadores
    from src.ui.vista_objetos import vista_objetos
    from src.ui.vista_regiones import vista_regiones
    from src.ui.vista_torneos import vista_torneos
    from src.ui.vista_usuarios import vista_usuarios
    from src.users_service import es_administrador, puede_escribir_datos
except ImportError:
    from common import soporta_transacciones
    from db import MongoConnection
    from ui.helpers import SECCIONES_NAV, mostrar_flash, obtener_info_parches_riot
    from ui.sidebar import (
        buscar_global_sidebar,
        obtener_resumen_sidebar,
        panel_autenticacion,
        renderizar_sidebar_sesion,
    )
    from ui.theme import (
        inyectar_estilo_hextech,
        registrar_tema_altair_hextech,
        renderizar_bienvenida_sin_login,
        renderizar_hero_header,
    )
    from ui.vista_analitica import vista_analitica
    from ui.vista_campeones import vista_campeones
    from ui.vista_equipos import vista_equipos
    from ui.vista_jugadores import vista_jugadores
    from ui.vista_objetos import vista_objetos
    from ui.vista_regiones import vista_regiones
    from ui.vista_torneos import vista_torneos
    from ui.vista_usuarios import vista_usuarios
    from users_service import es_administrador, puede_escribir_datos


# Configuración inicial de la página Streamlit (debe ejecutarse antes que cualquier widget)
st.set_page_config(
    page_title="RiftLedger — Gestor de Torneos y Analítica de LoL Esports",
    page_icon="🏆",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Registro global del tema Hextech oscuro para las gráficas Vega-Lite / Altair
registrar_tema_altair_hextech()

# Alias compatibles para pruebas y scripts de inspección
_obtener_resumen_sidebar = obtener_resumen_sidebar
_buscar_global_sidebar = buscar_global_sidebar


def main() -> None:
    """Ciclo principal de renderizado reactivo de Streamlit."""
    inyectar_estilo_hextech()
    parche_actual, _, api_online = obtener_info_parches_riot()

    if not panel_autenticacion():
        renderizar_hero_header(
            parche_actual=parche_actual,
            api_online=api_online,
            conectado=False,
        )
        renderizar_bienvenida_sin_login()
        return

    user = st.session_state.auth["user"]
    pwd = st.session_state.auth["pwd"]

    try:
        with MongoConnection(user, pwd) as (client, db):
            es_admin = es_administrador(db)
            puede_escribir = puede_escribir_datos(db)
            acid_activo = soporta_transacciones(client)

            renderizar_hero_header(
                parche_actual=parche_actual,
                api_online=api_online,
                acid_activo=acid_activo,
                conectado=True,
            )
            mostrar_flash()

            renderizar_sidebar_sesion(
                client=client,
                db=db,
                user=user,
                es_admin=es_admin,
                parche_actual=parche_actual,
                api_online=api_online,
                acid_activo=acid_activo,
            )

            # Navegación horizontal principal entre las 8 vistas del sistema
            seccion = st.segmented_control(
                "Navegación principal",
                SECCIONES_NAV,
                default=st.session_state.get("nav_principal", "Regiones"),
                selection_mode="single",
                required=True,
                width="stretch",
                label_visibility="collapsed",
                key="nav_principal",
            )
            st.divider()

            if seccion == "Regiones":
                vista_regiones(client, db, puede_escribir=puede_escribir)
            elif seccion == "Equipos y Rosters":
                vista_equipos(client, db, puede_escribir=puede_escribir)
            elif seccion == "Jugadores":
                vista_jugadores(client, db, puede_escribir=puede_escribir)
            elif seccion == "Campeones":
                vista_campeones(client, db, puede_escribir=puede_escribir)
            elif seccion == "Objetos":
                vista_objetos(client, db, puede_escribir=puede_escribir)
            elif seccion == "Torneos":
                vista_torneos(client, db, es_admin=es_admin, puede_escribir=puede_escribir)
            elif seccion == "Analítica y Consultas":
                vista_analitica(db)
            elif seccion == "Usuarios (RBAC)":
                vista_usuarios(db, user)

    except ServerSelectionTimeoutError:
        st.error("Se perdió la conexión con MongoDB. Verifica que el contenedor esté activo.")
    except OperationFailure as e:
        st.error(f"Error de operación/permisos en MongoDB: {e}")


if __name__ == "__main__":
    main()
