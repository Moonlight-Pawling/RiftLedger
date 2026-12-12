"""Inicializador idempotente de MongoDB 8: Replica Set rs0, $jsonSchema, 26 índices y admin RBAC.

Se ejecuta automáticamente en ``make init-db`` / ``make bootstrap`` / ``make pelado``.
"""

import argparse
import getpass
import os
import time
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import CollectionInvalid, OperationFailure, PyMongoError

load_dotenv()

MONGO_URI = os.getenv(
    "MONGO_URI", "mongodb://root:RootRiftLedger2026@localhost:27017/?authSource=admin"
)
DB_NAME = os.getenv("DB_NAME", "rift_ledger_db")
REPLICA_SET_HOST = os.getenv("MONGO_RS_HOST", "localhost:27017")
COLLATION_CI = {"locale": "en", "strength": 2}

ROLES_ENUM = ["Top Laner", "Jungler", "Mid Laner", "ADCarry", "Support"]
CLASES_CAMPEON_ENUM = [
    "Controlador",
    "Luchador",
    "Mago",
    "Tirador",
    "Asesino",
    "Tanque",
    "Especialista",
]
SUBCLASES_CAMPEON_ENUM = [
    "Encantador",
    "Atrapador",
    "Coloso",
    "Embestidor",
    "Mago de Ráfaga",
    "Mago de Batalla",
    "Mago de Artillería",
    "Tirador",
    "Asesino",
    "Escaramuzador",
    "Vanguardia",
    "Guardián",
    "Especialista",
]
CATEGORIAS_OBJETO_ENUM = [
    "Baratija",
    "Botas",
    "Daño Físico",
    "Poder de Habilidad",
    "Tanque y Defensa",
    "Soporte y Utilidad",
    "Jungla y Consumibles",
]
TIPOS_FASE_LOCAL_ENUM = [
    "Liga (Round Robin)",
    "Fase de Grupos",
    "Swiss Stage",
    "Playoffs (Eliminación Directa)",
    "Playoffs (Doble Eliminación)",
]
TIPOS_FASE_INTL_ENUM = ["Play-In"] + TIPOS_FASE_LOCAL_ENUM

BUILD_OBJETO_SCHEMA = {
    "bsonType": "object",
    "required": ["objeto_id", "nombre", "miniatura_url"],
    "properties": {
        "objeto_id": {"bsonType": "objectId"},
        "nombre": {"bsonType": "string", "minLength": 1},
        "miniatura_url": {"bsonType": "string", "minLength": 5},
    },
}

DRAFT_PICK_SCHEMA = {
    "bsonType": "object",
    "required": ["posicion", "jugador_alias", "campeon_id", "campeon_nombre", "miniatura_url"],
    "properties": {
        "posicion": {"enum": ROLES_ENUM},
        "jugador_alias": {"bsonType": "string", "minLength": 1},
        "campeon_id": {"bsonType": "objectId"},
        "campeon_nombre": {"bsonType": "string", "minLength": 1},
        "miniatura_url": {"bsonType": "string", "minLength": 5},
        "objetos": {
            "bsonType": "array",
            "maxItems": 6,
            "items": BUILD_OBJETO_SCHEMA,
        },
        "baratija": {
            "oneOf": [
                {"bsonType": "null"},
                BUILD_OBJETO_SCHEMA,
            ]
        },
    },
}

REGIONES_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["nombre", "acronimo", "sede", "categoria", "organizador"],
        "properties": {
            "nombre": {"bsonType": "string", "minLength": 2},
            "acronimo": {"bsonType": "string", "minLength": 2},
            "sede": {"bsonType": "string", "minLength": 2},
            "categoria": {"enum": ["Tier 1", "Tier 2", "Tier 3"]},
            "organizador": {"bsonType": "string", "minLength": 2},
        },
    }
}

EQUIPOS_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "nombre",
            "acronimo",
            "sede",
            "fundado_en",
            "ubicacion",
            "region_id",
            "esponsores",
            "estado",
            "roster",
        ],
        "properties": {
            "nombre": {"bsonType": "string", "minLength": 2},
            "acronimo": {"bsonType": "string", "minLength": 2},
            "sede": {"bsonType": "string", "minLength": 2},
            "fundado_en": {"bsonType": "date"},
            "ubicacion": {"bsonType": "string", "minLength": 2},
            "region_id": {"bsonType": "objectId"},
            "esponsores": {
                "bsonType": "array",
                "minItems": 1,
                "items": {"bsonType": "string", "minLength": 1},
            },
            "estado": {"enum": ["Activo", "Disuelto", "Cambio de nombre"]},
            "nuevo_nombre": {"bsonType": ["string", "null"]},
            "roster": {
                "bsonType": "object",
                "required": ROLES_ENUM,
                "properties": {
                    rol: {"bsonType": ["objectId", "null"]} for rol in ROLES_ENUM
                },
                "additionalProperties": False,
            },
        },
        "oneOf": [
            {
                "properties": {
                    "estado": {"enum": ["Activo", "Disuelto"]},
                }
            },
            {
                "properties": {
                    "estado": {"enum": ["Cambio de nombre"]},
                    "nuevo_nombre": {"bsonType": "string", "minLength": 2},
                },
                "required": ["nuevo_nombre"],
            },
        ],
    }
}

JUGADORES_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "nombre",
            "alias",
            "rol",
            "pais_nacimiento",
            "pais_residencia",
            "region_id",
            "fecha_nacimiento",
            "estado",
        ],
        "properties": {
            "nombre": {"bsonType": "string", "minLength": 2},
            "alias": {"bsonType": "string", "minLength": 2},
            "rol": {"enum": ROLES_ENUM},
            "pais_nacimiento": {"bsonType": "string", "minLength": 2},
            "pais_residencia": {"bsonType": "string", "minLength": 2},
            "region_id": {"bsonType": "objectId"},
            "fecha_nacimiento": {"bsonType": "date"},
            "estado": {"bsonType": "string", "minLength": 2},
            "equipo_actual_id": {"bsonType": ["objectId", "null"]},
        },
    }
}

CAMPEONES_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "id_riot",
            "nombre",
            "clase",
            "subclase",
            "descripcion",
            "miniatura_url",
        ],
        "properties": {
            "id_riot": {"bsonType": "string", "minLength": 2},
            "nombre": {"bsonType": "string", "minLength": 2},
            "titulo": {"bsonType": "string"},
            "clase": {"enum": CLASES_CAMPEON_ENUM},
            "subclase": {"enum": SUBCLASES_CAMPEON_ENUM},
            "descripcion": {"bsonType": "string", "minLength": 10},
            "miniatura_url": {"bsonType": "string", "minLength": 10},
            "version_ddragon": {"bsonType": "string"},
        },
    }
}

OBJETOS_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "id_riot",
            "nombre",
            "categoria",
            "es_baratija",
            "costo_oro",
            "descripcion",
            "miniatura_url",
        ],
        "properties": {
            "id_riot": {"bsonType": "string", "minLength": 1},
            "nombre": {"bsonType": "string", "minLength": 2},
            "categoria": {"enum": CATEGORIAS_OBJETO_ENUM},
            "es_baratija": {"bsonType": "bool"},
            "costo_oro": {"bsonType": "int", "minimum": 0},
            "descripcion": {"bsonType": "string", "minLength": 10},
            "tags": {
                "bsonType": "array",
                "items": {"bsonType": "string"},
            },
            "miniatura_url": {"bsonType": "string", "minLength": 10},
            "version_ddragon": {"bsonType": "string"},
        },
    }
}

TORNEOS_VALIDATOR = {
    "$and": [
        {
            "$jsonSchema": {
                "bsonType": "object",
                "required": [
                    "nombre",
                    "alcance",
                    "parche",
                    "prize_pool_usd",
                    "fecha_inicio",
                ],
                "properties": {
                    "nombre": {"bsonType": "string", "minLength": 3},
                    "liga": {"bsonType": "string", "minLength": 2},
                    "region_id": {"bsonType": "objectId"},
                    "alcance": {"enum": ["local", "internacional"]},
                    "parche": {"bsonType": "string", "minLength": 2},
                    "sede": {"bsonType": ["string", "null"]},
                    "prize_pool_usd": {
                        "bsonType": ["int", "double", "decimal"],
                        "minimum": 0,
                    },
                    "fecha_inicio": {"bsonType": "date"},
                    "fecha_fin": {"bsonType": ["date", "null"]},
                    "detalles_locales": {
                        "bsonType": "object",
                        "required": ["fase"],
                        "properties": {
                            "estacion": {
                                "enum": ["Winter", "Spring", "Summer", "Autumn"]
                            },
                            "split": {
                                "enum": ["Split 1", "Split 2", "Split 3", "Split 4"]
                            },
                            "fase": {
                                "enum": ["Fase regular", "Playoffs", "Qualifier"]
                            },
                        },
                        "oneOf": [
                            {
                                "required": ["estacion"],
                                "not": {"required": ["split"]},
                            },
                            {
                                "required": ["split"],
                                "not": {"required": ["estacion"]},
                            },
                        ],
                    },
                    "torneo_base_id": {"bsonType": "objectId"},
                    "equipos_ids": {
                        "bsonType": "array",
                        "items": {"bsonType": "objectId"},
                    },
                    "participantes": {
                        "bsonType": "array",
                        "items": {
                            "bsonType": "object",
                            "required": [
                                "equipo_id",
                                "equipo_nombre",
                                "equipo_acronimo",
                                "posicion_final",
                                "premio_usd",
                            ],
                            "properties": {
                                "equipo_id": {"bsonType": "objectId"},
                                "equipo_nombre": {"bsonType": "string", "minLength": 2},
                                "equipo_acronimo": {"bsonType": "string", "minLength": 2},
                                "posicion_final": {"bsonType": "int", "minimum": 1},
                                "premio_usd": {
                                    "bsonType": ["int", "double", "decimal"],
                                    "minimum": 0,
                                },
                            },
                        },
                    },
                    "formato_torneo": {"bsonType": ["string", "null"]},
                    "fases": {
                        "bsonType": "array",
                        "items": {
                            "bsonType": "object",
                            "required": ["nombre", "tipo", "orden", "equipos_ids", "series"],
                            "properties": {
                                "nombre": {"bsonType": "string", "minLength": 2},
                                "tipo": {"enum": TIPOS_FASE_INTL_ENUM},
                                "orden": {"bsonType": "int", "minimum": 1},
                                "cupos_playoffs": {"bsonType": ["int", "null"], "minimum": 1},
                                "modalidad_liga": {"bsonType": ["string", "null"]},
                                "equipos_ids": {
                                    "bsonType": "array",
                                    "items": {"bsonType": "objectId"},
                                },
                                "series": {
                                    "bsonType": "array",
                                    "items": {
                                        "bsonType": "object",
                                        "required": [
                                            "serie_id",
                                            "ronda",
                                            "formato",
                                            "equipo_a_id",
                                            "equipo_a_acronimo",
                                            "equipo_a_nombre",
                                            "equipo_b_id",
                                            "equipo_b_acronimo",
                                            "equipo_b_nombre",
                                            "score_a",
                                            "score_b",
                                            "estado",
                                            "fearless_draft",
                                        ],
                                        "properties": {
                                            "serie_id": {"bsonType": "string", "minLength": 2},
                                            "ronda": {"bsonType": "string", "minLength": 2},
                                            "formato": {"enum": ["Bo1", "Bo3", "Bo5"]},
                                            "fecha": {"bsonType": ["date", "null"]},
                                            "fearless_draft": {"bsonType": "bool"},
                                            "equipo_a_id": {"bsonType": "objectId"},
                                            "equipo_a_acronimo": {"bsonType": "string"},
                                            "equipo_a_nombre": {"bsonType": "string"},
                                            "equipo_b_id": {"bsonType": "objectId"},
                                            "equipo_b_acronimo": {"bsonType": "string"},
                                            "equipo_b_nombre": {"bsonType": "string"},
                                            "score_a": {"bsonType": "int", "minimum": 0, "maximum": 3},
                                            "score_b": {"bsonType": "int", "minimum": 0, "maximum": 3},
                                            "ganador_id": {"bsonType": ["objectId", "null"]},
                                            "estado": {"enum": ["pendiente", "finalizada"]},
                                            "partidas": {
                                                "bsonType": "array",
                                                "items": {
                                                    "bsonType": "object",
                                                    "required": [
                                                        "numero_mapa",
                                                        "ganador_id",
                                                        "draft_a",
                                                        "draft_b",
                                                    ],
                                                    "properties": {
                                                        "numero_mapa": {
                                                            "bsonType": "int",
                                                            "minimum": 1,
                                                            "maximum": 5,
                                                        },
                                                        "ganador_id": {"bsonType": "objectId"},
                                                        "draft_a": {
                                                            "bsonType": "array",
                                                            "minItems": 5,
                                                            "maxItems": 5,
                                                            "items": DRAFT_PICK_SCHEMA,
                                                        },
                                                        "draft_b": {
                                                            "bsonType": "array",
                                                            "minItems": 5,
                                                            "maxItems": 5,
                                                            "items": DRAFT_PICK_SCHEMA,
                                                        },
                                                    },
                                                },
                                            },
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
                "oneOf": [
                    {
                        "properties": {"alcance": {"enum": ["internacional"]}},
                        "not": {
                            "anyOf": [
                                {"required": ["liga"]},
                                {"required": ["region_id"]},
                                {"required": ["detalles_locales"]},
                                {"required": ["torneo_base_id"]},
                            ]
                        },
                    },
                    {
                        "properties": {
                            "alcance": {"enum": ["local"]},
                            "detalles_locales": {
                                "properties": {
                                    "fase": {"enum": ["Fase regular", "Qualifier"]}
                                }
                            },
                            "fases": {
                                "items": {
                                    "properties": {
                                        "tipo": {"enum": TIPOS_FASE_LOCAL_ENUM}
                                    }
                                }
                            },
                        },
                        "required": ["liga", "region_id", "detalles_locales"],
                        "not": {"required": ["torneo_base_id"]},
                    },
                    {
                        "properties": {
                            "alcance": {"enum": ["local"]},
                            "detalles_locales": {
                                "properties": {"fase": {"enum": ["Playoffs"]}}
                            },
                            "fases": {
                                "items": {
                                    "properties": {
                                        "tipo": {"enum": TIPOS_FASE_LOCAL_ENUM}
                                    }
                                }
                            },
                            "torneo_base_id": {"bsonType": "objectId"},
                        },
                        "required": [
                            "liga",
                            "region_id",
                            "detalles_locales",
                            "torneo_base_id",
                        ],
                    },
                ],
            }
        },
        {
            "$expr": {
                "$or": [
                    {"$eq": [{"$ifNull": ["$fecha_fin", None]}, None]},
                    {"$gte": ["$fecha_fin", "$fecha_inicio"]},
                ]
            }
        },
    ]
}

COLECCIONES = [
    ("regiones", REGIONES_VALIDATOR),
    ("equipos", EQUIPOS_VALIDATOR),
    ("jugadores", JUGADORES_VALIDATOR),
    ("campeones", CAMPEONES_VALIDATOR),
    ("objetos", OBJETOS_VALIDATOR),
    ("torneos", TORNEOS_VALIDATOR),
]


def asegurar_coleccion(db, nombre: str, validator: dict):
    """Crea la colección con validador estricto o actualiza su validador con collMod."""
    try:
        db.create_collection(
            nombre,
            validator=validator,
            validationLevel="strict",
            validationAction="error",
        )
        print(f"[OK] Colección '{nombre}' creada con validador $jsonSchema.")
    except CollectionInvalid:
        db.command(
            "collMod",
            nombre,
            validator=validator,
            validationLevel="strict",
            validationAction="error",
        )
        print(f"[OK] Validador de colección '{nombre}' actualizado.")


def crear_indices(db):
    """Crea todos los índices únicos, referenciales y de consulta."""
    # Regiones
    db.regiones.create_index(
        [("nombre", 1)], unique=True, collation=COLLATION_CI, name="idx_region_nombre_ci"
    )
    db.regiones.create_index(
        [("acronimo", 1)],
        unique=True,
        collation=COLLATION_CI,
        name="idx_region_acronimo_ci",
    )
    db.regiones.create_index([("categoria", 1)], name="idx_region_categoria")

    # Equipos
    db.equipos.create_index(
        [("nombre", 1)], unique=True, collation=COLLATION_CI, name="idx_equipo_nombre_ci"
    )
    db.equipos.create_index(
        [("acronimo", 1)],
        unique=True,
        collation=COLLATION_CI,
        name="idx_equipo_acronimo_ci",
    )
    db.equipos.create_index([("region_id", 1)], name="idx_equipo_region_id")
    db.equipos.create_index([("estado", 1)], name="idx_equipo_estado")

    # Jugadores
    db.jugadores.create_index(
        [("alias", 1)], unique=True, collation=COLLATION_CI, name="idx_jugador_alias_ci"
    )
    db.jugadores.create_index([("region_id", 1)], name="idx_jugador_region_id")
    db.jugadores.create_index([("rol", 1)], name="idx_jugador_rol")
    db.jugadores.create_index(
        [("equipo_actual_id", 1)], name="idx_jugador_equipo_actual"
    )
    db.jugadores.create_index(
        [("pais_nacimiento", 1)], name="idx_jugador_pais_nacimiento"
    )

    # Campeones
    db.campeones.create_index(
        [("nombre", 1)], unique=True, collation=COLLATION_CI, name="idx_campeon_nombre_ci"
    )
    db.campeones.create_index(
        [("id_riot", 1)], unique=True, name="idx_campeon_id_riot"
    )
    db.campeones.create_index(
        [("clase", 1), ("subclase", 1)], name="idx_campeon_clase_subclase"
    )

    # Objetos y Baratijas
    db.objetos.create_index(
        [("nombre", 1)], unique=True, collation=COLLATION_CI, name="idx_objeto_nombre_ci"
    )
    db.objetos.create_index(
        [("id_riot", 1)], unique=True, name="idx_objeto_id_riot"
    )
    db.objetos.create_index(
        [("es_baratija", 1), ("categoria", 1)], name="idx_objeto_categoria_baratija"
    )
    db.objetos.create_index([("costo_oro", 1)], name="idx_objeto_costo_oro")

    # Torneos
    db.torneos.create_index(
        [("nombre", 1)], unique=True, collation=COLLATION_CI, name="idx_nombre_unico_ci"
    )
    db.torneos.create_index(
        [("torneo_base_id", 1)], sparse=True, name="idx_torneo_base_id"
    )
    db.torneos.create_index([("region_id", 1)], sparse=True, name="idx_torneo_region_id")
    db.torneos.create_index(
        [("participantes.equipo_id", 1)], name="idx_torneo_participante_equipo"
    )
    db.torneos.create_index(
        [("alcance", 1), ("fecha_inicio", -1)], name="idx_torneo_alcance_fecha"
    )
    db.torneos.create_index(
        [("alcance", 1), ("detalles_locales.fase", 1), ("liga", 1)],
        name="idx_torneo_local_fase",
    )
    db.torneos.create_index([("parche", 1)], name="idx_torneo_parche")
    print("[OK] Índices de las 6 colecciones (26 índices) creados correctamente.")


def esperar_mongodb(client, intentos: int = 30, pausa: float = 1.0):
    """Espera a que MongoDB acepte conexiones (útil justo después de levantar Docker desde cero)."""
    ultimo_error = None
    for i in range(intentos):
        try:
            client.admin.command("ping")
            return
        except PyMongoError as e:
            ultimo_error = e
            if i == 0:
                print("[INFO] Esperando a que MongoDB esté disponible en el puerto 27017...")
            time.sleep(pausa)
    raise RuntimeError(f"MongoDB no respondió tras {intentos}s: {ultimo_error}")


def _esperar_primary(client, intentos: int = 30):
    for _ in range(intentos):
        hello = client.admin.command("hello")
        if hello.get("isWritablePrimary"):
            return True
        time.sleep(0.5)
    return False


def inicializar_replica_set(client):
    """Inicializa el Replica Set rs0 automáticamente si MongoDB arrancó con --replSet."""
    esperar_mongodb(client)
    try:
        status = client.admin.command("replSetGetStatus")
        if not _esperar_primary(client):
            raise RuntimeError("El Replica Set no alcanzó el estado PRIMARY a tiempo.")
        print(f"[INFO] Replica Set '{status.get('set')}' listo en estado PRIMARY.")
    except OperationFailure as e:
        if e.code == 94:  # NotYetInitialized
            print(f"[INFO] Inicializando Replica Set 'rs0' en {REPLICA_SET_HOST}...")
            client.admin.command(
                "replSetInitiate",
                {"_id": "rs0", "members": [{"_id": 0, "host": REPLICA_SET_HOST}]},
            )
            if _esperar_primary(client):
                print(
                    "[OK] Replica Set 'rs0' listo en estado PRIMARY (transacciones ACID activas)."
                )
                return
            raise RuntimeError("El Replica Set 'rs0' no alcanzó el estado PRIMARY a tiempo.")
        if e.code == 76:  # NoReplicationEnabled
            print(
                "[AVISO] MongoDB corre en modo standalone (sin Replica Set). "
                "Las transacciones ACID requieren levantar el servicio con 'make db-up'."
            )
            return
        raise


def configurar_admin_inicial(db):
    """Si la BD no tiene usuarios aún, solicita crear el primer administrador."""
    existentes = db.command("usersInfo").get("users", [])
    if existentes:
        nombres = ", ".join(u["user"] for u in existentes)
        print(f"[INFO] Ya existen usuarios en '{db.name}': {nombres}.")
        return

    print(f"\n--- Configuración inicial de administrador para '{db.name}' ---")
    while True:
        usuario = input("Nombre del usuario administrador: ").strip()
        if len(usuario) >= 3:
            break
        print("El nombre de usuario debe tener al menos 3 caracteres.")

    while True:
        pwd = getpass.getpass("Contraseña: ")
        pwd_confirm = getpass.getpass("Confirmar contraseña: ")
        if len(pwd) < 6:
            print("Usa una contraseña de al menos 6 caracteres.")
        elif pwd != pwd_confirm:
            print("Las contraseñas no coinciden. Intenta de nuevo.")
        else:
            break

    db.command(
        "createUser",
        usuario,
        pwd=pwd,
        roles=[
            {"role": "readWrite", "db": db.name},
            {"role": "userAdmin", "db": db.name},
        ],
    )
    print(f"[OK] Administrador '{usuario}' creado con roles readWrite + userAdmin.")


def main():
    parser = argparse.ArgumentParser(
        description="Inicializa Replica Set, colecciones con validadores $jsonSchema, índices y admin RBAC."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Elimina las colecciones existentes de la BD (modo pelado) conservando usuarios RBAC.",
    )
    parser.add_argument(
        "--skip-admin",
        action="store_true",
        help="Omite el asistente interactivo de creación de administrador (solo para pruebas automatizadas).",
    )
    args = parser.parse_args()

    with MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000, directConnection=True) as client:
        inicializar_replica_set(client)

        db = client[DB_NAME]

        if args.reset:
            print(f"[INFO] Reiniciando colecciones de '{DB_NAME}' (modo pelado, 0 datos, conservando RBAC)...")
            for nombre, _ in COLECCIONES:
                if nombre in db.list_collection_names():
                    db.drop_collection(nombre)

        for nombre, validator in COLECCIONES:
            asegurar_coleccion(db, nombre, validator)

        crear_indices(db)
        if not args.skip_admin:
            configurar_admin_inicial(db)
        totales = {col: db[col].count_documents({}) for col, _ in COLECCIONES}
        print(f"[OK] Base '{DB_NAME}' lista. Documentos actuales: {totales}")


if __name__ == "__main__":
    main()
