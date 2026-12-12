"""Utilidades compartidas de interfaz, manejo de estado y cache de Riot API.

Centraliza las constantes de navegación, los tipos de excepciones de negocio
capturadas por la UI y los pequeños helpers de Streamlit reutilizados en todas
las vistas (flash messages, versionado de formularios, fechas UTC y selección
en cuadrículas).
"""

from datetime import date, datetime, timezone
import streamlit as st

try:
    from src.common import (
        FECHA_PRIMER_FEARLESS_DRAFT,
        IntegridadReferencialError,
        PermisoDenegadoError,
        RecursoNoEncontradoError,
    )
    from src.ddragon_sync import obtener_parche_actual, obtener_parches_disponibles
    from src.torneos_service import TorneoBaseNoEncontradoError
except ImportError:
    from common import (
        FECHA_PRIMER_FEARLESS_DRAFT,
        IntegridadReferencialError,
        PermisoDenegadoError,
        RecursoNoEncontradoError,
    )
    from ddragon_sync import obtener_parche_actual, obtener_parches_disponibles
    from torneos_service import TorneoBaseNoEncontradoError


# Fecha histórica a partir de la cual se habilita el formato Fearless Draft (2022-07-14).
FECHA_MIN_FEARLESS = FECHA_PRIMER_FEARLESS_DRAFT.date()
NOTA_HISTORICA_FEARLESS = (
    "Fearless Draft solo está disponible para enfrentamientos del **14 de julio de 2022** en adelante "
    "(primer partido oficial: LDL — *Ultra Prime Academy vs. Young Miracles*)."
)

# Pestañas principales de la barra horizontal de navegación.
SECCIONES_NAV = [
    "Regiones",
    "Equipos y Rosters",
    "Jugadores",
    "Campeones",
    "Objetos",
    "Torneos",
    "Analítica y Consultas",
    "Usuarios (RBAC)",
]

# Tupla unificada de errores controlados del dominio que la UI muestra con st.error().
ERRORES_NEGOCIO = (
    TorneoBaseNoEncontradoError,
    RecursoNoEncontradoError,
    IntegridadReferencialError,
    PermisoDenegadoError,
    ValueError,
)


@st.cache_data(ttl=1800, show_spinner=False)
def obtener_info_parches_riot() -> tuple[str, list[str], bool]:
    """Consulta ``parche_actual`` y los 30 parches recientes en Riot Data Dragon.

    Mantiene el resultado en cache 30 minutos (``ttl=1800``) para no golpear
    la API pública de Riot en cada rerun de Streamlit. Si no hay conexión,
    retorna el último parche conocido en modo fallback (``api_online=False``).
    """
    try:
        parches = obtener_parches_disponibles(limite=30)
        return parches[0], parches, True
    except ConnectionError:
        fallback = obtener_parche_actual()
        return fallback, [fallback], False


def date_a_datetime(d: date | None) -> datetime | None:
    """Convierte un ``datetime.date`` de ``st.date_input`` a ``datetime`` UTC para BSON."""
    if d is None:
        return None
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def obtener_version_form(nombre: str) -> int:
    """Devuelve el contador de versión de un formulario para regenerar sus keys."""
    clave = f"fv_{nombre}"
    if clave not in st.session_state:
        st.session_state[clave] = 0
    return st.session_state[clave]


def resetear_form(nombre: str) -> None:
    """Incrementa la versión del formulario para limpiar todos sus widgets en el siguiente rerun."""
    clave = f"fv_{nombre}"
    st.session_state[clave] = st.session_state.get(clave, 0) + 1


def selector_subvista(clave: str, opciones: list[str]) -> str:
    """Renderiza una sub-navegación persistente que sobrevive a ``st.rerun()``."""
    if clave in st.session_state and st.session_state[clave] not in opciones:
        st.session_state[clave] = opciones[0]
    eleccion = st.segmented_control(
        "Subvista",
        opciones,
        default=opciones[0],
        selection_mode="single",
        required=True,
        label_visibility="collapsed",
        key=clave,
    )
    st.divider()
    return eleccion or opciones[0]


def set_flash(tipo: str, mensaje: str) -> None:
    """Almacena una notificación temporal (success/warning/error/info) para mostrar tras ``st.rerun()``."""
    st.session_state["flash"] = (tipo, mensaje)


def mostrar_flash() -> None:
    """Consume y muestra la notificación flash pendiente en la parte superior de la vista."""
    flash = st.session_state.pop("flash", None)
    if flash:
        tipo, mensaje = flash
        getattr(st, tipo if tipo in ("success", "warning", "error") else "info")(mensaje)


def fila_seleccionada(evento) -> int | None:
    """Extrae el índice de la fila seleccionada en un ``st.dataframe`` interactivo, o ``None``."""
    if evento and getattr(evento, "selection", None) and evento.selection.rows:
        return int(evento.selection.rows[0])
    return None


def boton_crear_inferior_derecha(etiqueta: str, key: str) -> bool:
    """Renderiza un botón primario de creación alineado abajo a la derecha de una tabla."""
    _, col_btn = st.columns([4, 1])
    return col_btn.button(etiqueta, type="primary", width="stretch", key=key)
