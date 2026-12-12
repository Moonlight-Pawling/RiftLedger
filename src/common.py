"""Constantes de dominio, excepciones tipadas y utilidades ACID compartidas.

Centraliza los catálogos cerrados del ecosistema de League of Legends Esports
(categorías, roles, estados, clases/subclases, plantillas de torneos, formatos
y rondas), así como el wrapper ``ejecutar_en_transaccion`` para transacciones
multi-documento ACID en Replica Set ``rs0`` y el traductor de errores PyMongo.
"""

from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError, OperationFailure, WriteError

COLLATION_CI = {"locale": "en", "strength": 2}

CATEGORIAS_REGION = ["Tier 1", "Tier 2", "Tier 3"]
ROLES_JUGADOR = ["Top Laner", "Jungler", "Mid Laner", "ADCarry", "Support"]
ESTADOS_EQUIPO = ["Activo", "Disuelto", "Cambio de nombre"]

CLASES_CAMPEON = [
    "Controlador",
    "Luchador",
    "Mago",
    "Tirador",
    "Asesino",
    "Tanque",
    "Especialista",
]
SUBCLASES_POR_CLASE = {
    "Controlador": ["Encantador", "Atrapador"],
    "Luchador": ["Coloso", "Embestidor"],
    "Mago": ["Mago de Ráfaga", "Mago de Batalla", "Mago de Artillería"],
    "Tirador": ["Tirador"],
    "Asesino": ["Asesino", "Escaramuzador"],
    "Tanque": ["Vanguardia", "Guardián"],
    "Especialista": ["Especialista"],
}
SUBCLASES_CAMPEON = [s for subs in SUBCLASES_POR_CLASE.values() for s in subs]

CATEGORIAS_OBJETO = [
    "Baratija",
    "Botas",
    "Daño Físico",
    "Poder de Habilidad",
    "Tanque y Defensa",
    "Soporte y Utilidad",
    "Jungla y Consumibles",
]

ESTACIONES_TORNEO = ["Winter", "Spring", "Summer", "Autumn"]
SPLITS_TORNEO = ["Split 1", "Split 2", "Split 3", "Split 4"]
FASES_TORNEO = ["Fase regular", "Playoffs", "Qualifier"]

TIPOS_FASE_LOCAL = [
    "Liga (Round Robin)",
    "Fase de Grupos",
    "Swiss Stage",
    "Playoffs (Eliminación Directa)",
    "Playoffs (Doble Eliminación)",
]
TIPOS_FASE_INTERNACIONAL = ["Play-In"] + TIPOS_FASE_LOCAL
FORMATOS_SERIE = ["Bo1", "Bo3", "Bo5"]
VICTORIAS_POR_FORMATO = {"Bo1": 1, "Bo3": 2, "Bo5": 3}

RONDAS_POR_TIPO_FASE = {
    "Play-In": ["Upper R1", "Upper Final", "Lower R1", "Lower Final", "Play-In Final"],
    "Liga (Round Robin)": [
        "Semana 1",
        "Semana 2",
        "Semana 3",
        "Semana 4",
        "Semana 5",
        "Semana 6",
        "Semana 7",
        "Semana 8",
        "Semana 9",
        "Desempate",
    ],
    "Fase de Grupos": [
        "Grupo A",
        "Grupo B",
        "Grupo Ascend",
        "Grupo Perseverance",
        "Grupo Nirvana",
        "Grupo Baron",
        "Grupo Elder",
        "Grupo Legend",
        "Grupo Rise",
        "Grupo Único",
    ],
    "Swiss Stage": ["0-0", "1-0", "0-1", "2-0", "1-1", "0-2", "2-1", "1-2", "2-2"],
    "Playoffs (Eliminación Directa)": ["Cuartos de Final", "Semifinales", "Gran Final"],
    "Playoffs (Doble Eliminación)": [
        "Upper R1",
        "Upper Semifinals",
        "Upper Final",
        "Lower R1",
        "Lower R2",
        "Lower Semifinals",
        "Lower Final",
        "Gran Final",
    ],
}

PLANTILLAS_TORNEO = {
    "Worlds (Play-In → Swiss Stage → Knockouts)": {
        "alcance": "internacional",
        "fases": [
            ("Play-In", "Play-In"),
            ("Swiss Stage", "Swiss Stage"),
            ("Knockout Stage", "Playoffs (Eliminación Directa)"),
        ],
    },
    "MSI (Play-In → Doble Eliminación)": {
        "alcance": "internacional",
        "fases": [
            ("Play-In", "Play-In"),
            ("Bracket Stage", "Playoffs (Doble Eliminación)"),
        ],
    },
    "First Stand (Grupos → Knockouts)": {
        "alcance": "internacional",
        "fases": [
            ("Group Stage", "Fase de Grupos"),
            ("Knockout Stage", "Playoffs (Eliminación Directa)"),
        ],
    },
    "Liga Local (Round Robin)": {
        "alcance": "local",
        "fases": [("Temporada Regular", "Liga (Round Robin)")],
    },
    "Liga Local (Fase de Grupos)": {
        "alcance": "local",
        "fases": [("Fase de Grupos", "Fase de Grupos")],
    },
    "Liga Local (Swiss Stage)": {
        "alcance": "local",
        "fases": [("Swiss Stage", "Swiss Stage")],
    },
    "Playoffs Local (Doble Eliminación)": {
        "alcance": "local",
        "fases": [("Playoffs", "Playoffs (Doble Eliminación)")],
    },
    "Playoffs Local (Eliminación Directa)": {
        "alcance": "local",
        "fases": [("Playoffs", "Playoffs (Eliminación Directa)")],
    },
}


class PermisoDenegadoError(PermissionError):
    """Se lanza cuando el rol de MongoDB no tiene privilegios para la operación."""


class RecursoNoEncontradoError(ValueError):
    """Se lanza cuando una referencia obligatoria (región, equipo, jugador, campeón o torneo) no existe."""


class IntegridadReferencialError(ValueError):
    """Se lanza cuando una operación violaría la integridad entre colecciones."""


# Primer enfrentamiento oficial con Fearless Draft:
# 14 de julio de 2022 (LDL - Ligas de desarrollo): Ultra Prime Academy vs. Young Miracles
FECHA_PRIMER_FEARLESS_DRAFT = datetime(2022, 7, 14, tzinfo=timezone.utc)


def asegurar_utc(dt: datetime | None) -> datetime | None:
    """Normaliza cualquier datetime (naive o con tz) a UTC para comparaciones seguras."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def permite_fearless_draft(fecha_match: datetime | None) -> bool:
    """Retorna True si la fecha del enfrentamiento es >= 14 de julio de 2022."""
    dt = asegurar_utc(fecha_match)
    if dt is None:
        return False
    return dt >= FECHA_PRIMER_FEARLESS_DRAFT


def soporta_transacciones(client) -> bool:
    """Detecta si MongoDB corre como Replica Set para habilitar transacciones ACID."""
    try:
        hello = client.admin.command("hello")
        return "setName" in hello
    except Exception:
        return False


def ejecutar_en_transaccion(client, funcion):
    """Ejecuta una operación dentro de una transacción ACID si el servidor es Replica Set."""
    if soporta_transacciones(client):
        with client.start_session() as session:
            with session.start_transaction():
                return funcion(session)
    return funcion(None)


def traducir_error_mongo(err: Exception, entidad: str = "registro"):
    """Convierte errores de PyMongo en mensajes claros para la interfaz."""
    if isinstance(err, DuplicateKeyError):
        raise ValueError(f"Ya existe un registro de {entidad} con esos datos únicos.")
    if isinstance(err, OperationFailure) and err.code == 13:
        raise PermisoDenegadoError(
            "Tu usuario de MongoDB no tiene permisos de escritura para esta acción."
        )
    if isinstance(err, WriteError) or (
        isinstance(err, OperationFailure) and err.code == 121
    ):
        detalle = err.details.get("errmsg") if getattr(err, "details", None) else str(err)
        raise ValueError(f"El documento no cumple las reglas del esquema: {detalle}")
    raise err


def validar_region_existente(db, region_id: ObjectId, session=None) -> dict:
    """Verifica que la región referenciada exista en la colección 'regiones'."""
    if not isinstance(region_id, ObjectId):
        raise RecursoNoEncontradoError("Debes seleccionar una región válida y preexistente.")
    region = db.regiones.find_one({"_id": region_id}, session=session)
    if not region:
        raise RecursoNoEncontradoError(
            "La región seleccionada no existe. Crea primero la región antes de continuar."
        )
    return region
