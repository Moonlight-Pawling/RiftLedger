"""Servicio CRUD de Jugadores profesionales con sincronización segura con rosters."""

import re
from bson import ObjectId

try:
    from src.common import (
        ROLES_JUGADOR,
        asegurar_utc,
        ejecutar_en_transaccion,
        traducir_error_mongo,
        validar_region_existente,
    )
except ImportError:
    from common import (
        ROLES_JUGADOR,
        asegurar_utc,
        ejecutar_en_transaccion,
        traducir_error_mongo,
        validar_region_existente,
    )


def crear_jugador(client, db, datos: dict) -> ObjectId:
    """
    Crea un jugador validando región preexistente y rol válido.
    Todo jugador inicia como 'Free Agent' hasta que un equipo lo incorpore a su roster.
    """
    rol = datos.get("rol")
    if rol not in ROLES_JUGADOR:
        raise ValueError(f"Rol inválido. Debe ser uno de: {', '.join(ROLES_JUGADOR)}.")

    def _op(session):
        region = validar_region_existente(db, datos.get("region_id"), session=session)
        doc = {
            "nombre": datos["nombre"].strip(),
            "alias": datos["alias"].strip(),
            "rol": rol,
            "pais_nacimiento": datos["pais_nacimiento"].strip(),
            "pais_residencia": datos["pais_residencia"].strip(),
            "region_id": region["_id"],
            "fecha_nacimiento": asegurar_utc(datos["fecha_nacimiento"]),
            "estado": "Free Agent",
            "equipo_actual_id": None,
        }
        res = db.jugadores.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="jugador")


def listar_jugadores(
    db,
    region_id: ObjectId | None = None,
    rol: str = "Todos",
    estado_filtro: str = "Todos",
    busqueda: str = "",
) -> list[dict]:
    """Consulta jugadores con filtros dinámicos y datos de su región."""
    filtro = {}
    if region_id is not None:
        filtro["region_id"] = region_id
    if rol != "Todos":
        filtro["rol"] = rol
    if estado_filtro == "Free Agent":
        filtro["estado"] = "Free Agent"
    elif estado_filtro == "Con equipo":
        filtro["estado"] = {"$ne": "Free Agent"}
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"alias": {"$regex": patron, "$options": "i"}},
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"pais_nacimiento": {"$regex": patron, "$options": "i"}},
            {"pais_residencia": {"$regex": patron, "$options": "i"}},
            {"estado": {"$regex": patron, "$options": "i"}},
        ]

    pipeline = [
        {"$match": filtro},
        {
            "$lookup": {
                "from": "regiones",
                "localField": "region_id",
                "foreignField": "_id",
                "as": "_region",
            }
        },
        {
            "$addFields": {
                "region_info": {"$arrayElemAt": ["$_region", 0]},
            }
        },
        {"$project": {"_region": 0}},
        {"$sort": {"alias": 1}},
    ]

    jugadores = list(db.jugadores.aggregate(pipeline))
    for j in jugadores:
        reg = j.get("region_info") or {}
        j["region_acronimo"] = reg.get("acronimo", "-")
        j["region_nombre"] = reg.get("nombre", "-")
    return jugadores


def actualizar_jugador(client, db, jugador_id: ObjectId, campos: dict) -> int:
    """
    Actualiza datos personales/deportivos del jugador.
    El estado ('Free Agent' o nombre del equipo) se gestiona únicamente desde el roster del equipo.
    """

    def _op(session):
        actualizacion = {}
        for k in ("nombre", "alias", "pais_nacimiento", "pais_residencia"):
            if k in campos:
                actualizacion[k] = campos[k].strip()
        if "rol" in campos:
            if campos["rol"] not in ROLES_JUGADOR:
                raise ValueError("Rol inválido.")
            actualizacion["rol"] = campos["rol"]
        if "fecha_nacimiento" in campos:
            actualizacion["fecha_nacimiento"] = asegurar_utc(campos["fecha_nacimiento"])
        if "region_id" in campos:
            region = validar_region_existente(db, campos["region_id"], session=session)
            actualizacion["region_id"] = region["_id"]

        if not actualizacion:
            return 0

        res = db.jugadores.update_one(
            {"_id": jugador_id}, {"$set": actualizacion}, session=session
        )
        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="jugador")


def eliminar_jugador(client, db, jugador_id: ObjectId) -> int:
    """Elimina un jugador liberando primero su posición si pertenecía al roster de un equipo."""

    def _op(session):
        for rol in ROLES_JUGADOR:
            db.equipos.update_many(
                {f"roster.{rol}": jugador_id},
                {"$set": {f"roster.{rol}": None}},
                session=session,
            )
        res = db.jugadores.delete_one({"_id": jugador_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="jugador")
