"""Diálogos modales ``@st.dialog`` para creación de entidades principales.

Agrupa los cuatro formularios modales que se abren desde el botón primario
inferior derecho de cada catálogo:
- ``dialogo_crear_region``
- ``dialogo_crear_equipo``
- ``dialogo_crear_jugador``
- ``dialogo_crear_torneo``
"""

from datetime import date
import streamlit as st
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

try:
    from src.common import (
        CATEGORIAS_REGION,
        ESTACIONES_TORNEO,
        ESTADOS_EQUIPO,
        FASES_TORNEO,
        PLANTILLAS_TORNEO,
        PermisoDenegadoError,
        ROLES_JUGADOR,
        SPLITS_TORNEO,
    )
    from src.db import MongoConnection
    from src.equipos_service import crear_equipo
    from src.jugadores_service import crear_jugador
    from src.regiones_service import crear_region
    from src.torneos_service import (
        aplicar_plantilla_fases,
        construir_nombre_torneo_local,
        crear_torneo,
    )
    from src.ui.helpers import (
        ERRORES_NEGOCIO,
        date_a_datetime,
        obtener_version_form,
        resetear_form,
        set_flash,
    )
except ImportError:
    from common import (
        CATEGORIAS_REGION,
        ESTACIONES_TORNEO,
        ESTADOS_EQUIPO,
        FASES_TORNEO,
        PLANTILLAS_TORNEO,
        PermisoDenegadoError,
        ROLES_JUGADOR,
        SPLITS_TORNEO,
    )
    from db import MongoConnection
    from equipos_service import crear_equipo
    from jugadores_service import crear_jugador
    from regiones_service import crear_region
    from torneos_service import (
        aplicar_plantilla_fases,
        construir_nombre_torneo_local,
        crear_torneo,
    )
    from ui.helpers import (
        ERRORES_NEGOCIO,
        date_a_datetime,
        obtener_version_form,
        resetear_form,
        set_flash,
    )


def _abrir_conexion_dialogo() -> MongoConnection:
    """Abre una conexión MongoDB activa usando las credenciales de la sesión actual.

    Los diálogos ``@st.dialog`` se re-ejecutan como fragmentos independientes después de que
    el context manager ``MongoConnection`` de ``app.py`` cerró su cliente.
    """
    auth = st.session_state.get("auth")
    if not auth:
        raise PermisoDenegadoError("La sesión ha expirado. Inicia sesión nuevamente.")
    return MongoConnection(auth["user"], auth["pwd"])


@st.dialog("Registrar nueva región", width="large")
def dialogo_crear_region(client, db) -> None:
    """Modal para dar de alta una nueva región o liga competitiva."""
    v = obtener_version_form("reg")
    c1, c2 = st.columns(2)
    nombre = c1.text_input(
        "Nombre oficial",
        placeholder="Ej. League of Legends Champions Korea",
        key=f"reg_c_nom_{v}",
    )
    acronimo = c2.text_input(
        "Acrónimo", placeholder="Ej. LCK, LEC, LPL, LCS", key=f"reg_c_acr_{v}"
    )

    c3, c4, c5 = st.columns(3)
    sede = c3.text_input("Sede", placeholder="Ej. Seúl, Corea del Sur", key=f"reg_c_sede_{v}")
    categoria = c4.selectbox("Categoría", CATEGORIAS_REGION, key=f"reg_c_cat_{v}")
    organizador = c5.text_input(
        "Organizador", placeholder="Ej. Riot Games", key=f"reg_c_org_{v}"
    )

    if st.button("Guardar región", type="primary", width="stretch", key=f"reg_c_btn_{v}"):
        if not all([nombre.strip(), acronimo.strip(), sede.strip(), organizador.strip()]):
            st.error("Todos los campos de la región son obligatorios.")
        else:
            try:
                with _abrir_conexion_dialogo() as (dlg_client, dlg_db):
                    crear_region(
                        dlg_client,
                        dlg_db,
                        {
                            "nombre": nombre,
                            "acronimo": acronimo,
                            "sede": sede,
                            "categoria": categoria,
                            "organizador": organizador,
                        },
                    )
                resetear_form("reg")
                set_flash(
                    "success",
                    f"Región '{acronimo.strip().upper()} - {nombre.strip()}' creada.",
                )
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))
            except ServerSelectionTimeoutError:
                st.error("Se perdió la conexión con MongoDB. Verifica que el contenedor esté activo.")
            except OperationFailure as e:
                st.error(f"Error de operación/permisos en MongoDB: {e}")


@st.dialog("Registrar nuevo equipo", width="large")
def dialogo_crear_equipo(client, db, mapa_reg_label: dict) -> None:
    """Modal para registrar un nuevo equipo vinculado a una región existente."""
    if not mapa_reg_label:
        st.warning("Debes crear al menos una **Región** antes de registrar un equipo.")
        return

    v = obtener_version_form("eq")
    c1, c2, c3 = st.columns(3)
    nombre = c1.text_input("Nombre del equipo", placeholder="Ej. T1", key=f"eq_c_nom_{v}")
    acronimo = c2.text_input("Acrónimo", placeholder="Ej. T1, GEN, G2", key=f"eq_c_acr_{v}")
    reg_lbl = c3.selectbox(
        "Región preexistente", list(mapa_reg_label.keys()), key=f"eq_c_reg_{v}"
    )

    c4, c5, c6 = st.columns(3)
    sede = c4.text_input("Sede", placeholder="Ej. Seúl, Corea del Sur", key=f"eq_c_sede_{v}")
    ubicacion = c5.text_input(
        "Ubicación del equipo", placeholder="Ej. Gangnam-gu, Seúl", key=f"eq_c_ubi_{v}"
    )
    fundado = c6.date_input(
        "Fundado en",
        value=date(2015, 1, 1),
        min_value=date(1990, 1, 1),
        max_value=date.today(),
        key=f"eq_c_fund_{v}",
    )

    ce1, ce2 = st.columns(2)
    estado_eq = ce1.selectbox("Estado del equipo", ESTADOS_EQUIPO, key=f"eq_c_est_{v}")
    nuevo_nombre_eq = (
        ce2.text_input(
            "Nuevo nombre del equipo",
            placeholder="Ej. Shifters, DN SOOPers, MVK Esports",
            key=f"eq_c_nnom_{v}",
        )
        if estado_eq == "Cambio de nombre"
        else None
    )

    esponsores = st.text_input(
        "Esponsor(es) (uno o varios separados por coma ',')",
        placeholder="Ej. SK Telecom, Red Bull, Mercedes-Benz, Nike",
        key=f"eq_c_esp_{v}",
    )

    if st.button("Guardar equipo", type="primary", width="stretch", key=f"eq_c_btn_{v}"):
        if not all([nombre.strip(), acronimo.strip(), sede.strip(), ubicacion.strip()]):
            st.error("Completa todos los campos obligatorios del equipo.")
        else:
            try:
                with _abrir_conexion_dialogo() as (dlg_client, dlg_db):
                    crear_equipo(
                        dlg_client,
                        dlg_db,
                        {
                            "nombre": nombre,
                            "acronimo": acronimo,
                            "sede": sede,
                            "ubicacion": ubicacion,
                            "fundado_en": date_a_datetime(fundado),
                            "region_id": mapa_reg_label[reg_lbl],
                            "esponsores": esponsores,
                            "estado": estado_eq,
                            "nuevo_nombre": nuevo_nombre_eq,
                        },
                    )
                resetear_form("eq")
                set_flash("success", f"Equipo '{nombre.strip()}' registrado con éxito.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))
            except ServerSelectionTimeoutError:
                st.error("Se perdió la conexión con MongoDB. Verifica que el contenedor esté activo.")
            except OperationFailure as e:
                st.error(f"Error de operación/permisos en MongoDB: {e}")


@st.dialog("Registrar nuevo jugador", width="large")
def dialogo_crear_jugador(client, db, mapa_reg_label: dict) -> None:
    """Modal para dar de alta un nuevo jugador profesional (inicia como Free Agent)."""
    if not mapa_reg_label:
        st.warning("Debes crear al menos una **Región** antes de registrar un jugador.")
        return

    v = obtener_version_form("jug")
    st.caption(
        "Todo jugador se registra inicialmente como **Free Agent**. "
        "Para vincularlo a un equipo, haz clic en un equipo en **Equipos y Rosters → Gestionar Roster**."
    )
    c1, c2, c3 = st.columns(3)
    nombre = c1.text_input(
        "Nombre real", placeholder="Ej. Lee Sang-hyeok", key=f"jug_c_nom_{v}"
    )
    alias = c2.text_input("Alias (IGN)", placeholder="Ej. Faker", key=f"jug_c_alias_{v}")
    rol = c3.selectbox("Rol principal", ROLES_JUGADOR, key=f"jug_c_rol_{v}")

    c4, c5, c6, c7 = st.columns(4)
    pais_nac = c4.text_input(
        "País de nacimiento", placeholder="Ej. Corea del Sur", key=f"jug_c_pnac_{v}"
    )
    pais_res = c5.text_input(
        "País de residencia", placeholder="Ej. Corea del Sur", key=f"jug_c_pres_{v}"
    )
    reg_lbl = c6.selectbox(
        "Región preexistente", list(mapa_reg_label.keys()), key=f"jug_c_reg_{v}"
    )
    fecha_nac = c7.date_input(
        "Fecha de nacimiento",
        value=date(2000, 1, 1),
        min_value=date(1975, 1, 1),
        max_value=date.today(),
        key=f"jug_c_fnac_{v}",
    )

    if st.button("Guardar jugador", type="primary", width="stretch", key=f"jug_c_btn_{v}"):
        if not all([nombre.strip(), alias.strip(), pais_nac.strip(), pais_res.strip()]):
            st.error("Todos los campos del jugador son obligatorios.")
        else:
            try:
                with _abrir_conexion_dialogo() as (dlg_client, dlg_db):
                    crear_jugador(
                        dlg_client,
                        dlg_db,
                        {
                            "nombre": nombre,
                            "alias": alias,
                            "rol": rol,
                            "pais_nacimiento": pais_nac,
                            "pais_residencia": pais_res,
                            "region_id": mapa_reg_label[reg_lbl],
                            "fecha_nacimiento": date_a_datetime(fecha_nac),
                        },
                    )
                resetear_form("jug")
                set_flash("success", f"Jugador '{alias.strip()}' registrado como Free Agent.")
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))
            except ServerSelectionTimeoutError:
                st.error("Se perdió la conexión con MongoDB. Verifica que el contenedor esté activo.")
            except OperationFailure as e:
                st.error(f"Error de operación/permisos en MongoDB: {e}")


@st.dialog("Registrar nuevo torneo", width="large")
def dialogo_crear_torneo(client, db, mapa_reg: dict, es_admin: bool, parche_actual: str) -> None:
    """Modal para crear torneos locales o internacionales con plantilla inicial opcional."""
    v = obtener_version_form("tor")
    alcance = st.radio(
        "Alcance del torneo",
        ["local", "internacional"],
        horizontal=True,
        key=f"tor_c_alc_{v}",
    )

    if alcance == "local" and not mapa_reg:
        st.warning("Debes crear al menos una **Región** antes de registrar un torneo local.")
        return

    col_a, col_p, col_b = st.columns([2, 1, 1.2])
    region_sel = None
    if alcance == "local":
        reg_lbl = col_a.selectbox(
            "Región / Liga preexistente",
            list(mapa_reg.keys()),
            key=f"tor_c_reg_{v}",
        )
        region_sel = mapa_reg[reg_lbl]
        nombre_int = ""
    else:
        nombre_int = col_a.text_input(
            "Nombre del torneo internacional",
            placeholder="Ej. Worlds 2026, MSI 2026, First Stand 2026",
            key=f"tor_c_nint_{v}",
        )
    parche_torneo = col_p.text_input(
        "Parche del torneo",
        value=parche_actual,
        placeholder=f"Ej. {parche_actual}",
        help=f"Parche actual oficial de Riot Data Dragon: {parche_actual}",
        key=f"tor_c_par_{v}",
    )
    prize_pool = col_b.number_input(
        "Prize Pool (USD)",
        min_value=0.0,
        step=5000.0,
        value=100000.0,
        key=f"tor_c_prize_{v}",
    )

    col_c, col_d = st.columns(2)
    fecha_inicio = col_c.date_input(
        "Fecha de inicio (obligatoria)",
        value=date.today(),
        min_value=date(2011, 1, 1),
        key=f"tor_c_ini_{v}",
    )
    tiene_fin = col_d.checkbox("Definir fecha de finalización", key=f"tor_c_tfin_{v}")
    fecha_fin = (
        col_d.date_input(
            "Fecha de fin",
            value=fecha_inicio,
            min_value=date(2011, 1, 1),
            key=f"tor_c_fin_{v}",
        )
        if tiene_fin
        else None
    )

    plantillas_validas = [
        k for k, info in PLANTILLAS_TORNEO.items() if info["alcance"] == alcance
    ]
    plantilla_sel = st.selectbox(
        "Estructura inicial de fases (opcional)",
        ["Sin fases por ahora"] + plantillas_validas,
        key=f"tor_c_plt_{v}_{alcance}",
    )
    st.caption(
        "El formato **Fearless Draft** se configura individualmente en cada enfrentamiento "
        "(disponible para partidos desde el 14 de julio de 2022)."
    )

    detalles_locales = None
    nombre_personalizado = None
    if alcance == "local":
        tipo_etiqueta = st.radio(
            "Tipo de etiqueta del periodo",
            ["Por estación", "Por número de split"],
            horizontal=True,
            key=f"tor_c_tper_{v}",
        )
        c1, c2 = st.columns(2)
        if tipo_etiqueta == "Por estación":
            etiqueta = c1.selectbox("Estación", ESTACIONES_TORNEO, key=f"tor_c_est_{v}")
            detalles_locales = {"estacion": etiqueta}
        else:
            etiqueta = c1.selectbox("Número de split", SPLITS_TORNEO, key=f"tor_c_split_{v}")
            detalles_locales = {"split": etiqueta}

        fase = c2.selectbox("Fase", FASES_TORNEO, key=f"tor_c_fase_{v}")
        detalles_locales["fase"] = fase

        nombre_auto = construir_nombre_torneo_local(
            region_sel["acronimo"], etiqueta, fecha_inicio.year, fase
        )
        desbloquear_manual = (
            st.toggle(
                "Modificar nombre manualmente (Admin)",
                value=False,
                key=f"tor_c_unlock_{v}",
            )
            if es_admin
            else False
        )
        if desbloquear_manual:
            st.warning(
                "Modificar manualmente el nombre autogenerado altera la convención estándar "
                "(**Región + Estación/Split + Año + Fase**)."
            )
            nombre_editado = st.text_input(
                "Nombre del torneo (editable)",
                value=nombre_auto,
                key=f"tor_c_custom_{v}",
            )
            nombre_personalizado = nombre_editado.strip()
            nombre_final = nombre_personalizado
        else:
            st.text_input(
                "Nombre autogenerado",
                value=nombre_auto,
                disabled=True,
                key=f"tor_c_preview_{v}_{nombre_auto}",
            )
            nombre_final = nombre_auto
    else:
        nombre_final = nombre_int.strip()

    if st.button("Guardar torneo", type="primary", width="stretch", key=f"tor_c_btn_{v}"):
        if not nombre_final:
            st.error("Debes ingresar un nombre válido para el torneo.")
        elif len(parche_torneo.strip()) < 2:
            st.error("Debes indicar un número de parche válido (ej. 16.24.1).")
        else:
            doc = {
                "nombre": nombre_final,
                "alcance": alcance,
                "parche": parche_torneo.strip(),
                "prize_pool_usd": float(prize_pool),
                "fecha_inicio": date_a_datetime(fecha_inicio),
                "fecha_fin": date_a_datetime(fecha_fin),
            }
            if alcance == "local":
                doc["region_id"] = region_sel["_id"]
                doc["liga"] = region_sel["acronimo"]
                doc["detalles_locales"] = detalles_locales
                if nombre_personalizado:
                    doc["nombre_personalizado"] = nombre_personalizado

            try:
                with _abrir_conexion_dialogo() as (dlg_client, dlg_db):
                    nuevo_id = crear_torneo(dlg_client, dlg_db, doc)
                    if plantilla_sel != "Sin fases por ahora":
                        aplicar_plantilla_fases(dlg_client, dlg_db, nuevo_id, plantilla_sel)
                resetear_form("tor")
                set_flash(
                    "success",
                    f"Torneo '{nombre_final}' (Parche {parche_torneo.strip()}) registrado con éxito.",
                )
                st.rerun()
            except ERRORES_NEGOCIO as e:
                st.error(str(e))
            except ServerSelectionTimeoutError:
                st.error("Se perdió la conexión con MongoDB. Verifica que el contenedor esté activo.")
            except OperationFailure as e:
                st.error(f"Error de operación/permisos en MongoDB: {e}")
