"""Servicio CRUD, estadísticas agregadas e integridad referencial de Regiones/Ligas."""

import re
from bson import ObjectId

try:
    from src.common import (
        CATEGORIAS_REGION,
        IntegridadReferencialError,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )
except ImportError:
    from common import (
        CATEGORIAS_REGION,
        IntegridadReferencialError,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )


def crear_region(client, db, datos: dict) -> ObjectId:
    """Registra una nueva región/liga validando sus campos obligatorios."""
    categoria = datos.get("categoria")
    if categoria not in CATEGORIAS_REGION:
        raise ValueError(f"Categoría inválida. Debe ser una de: {', '.join(CATEGORIAS_REGION)}.")

    doc = {
        "nombre": datos["nombre"].strip(),
        "acronimo": datos["acronimo"].strip().upper(),
        "sede": datos["sede"].strip(),
        "categoria": categoria,
        "organizador": datos["organizador"].strip(),
    }

    def _op(session):
        res = db.regiones.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="región")


def listar_regiones(db, categoria: str = "Todas", busqueda: str = "") -> list[dict]:
    """Lista las regiones ordenadas por categoría y acrónimo."""
    filtro = {}
    if categoria != "Todas":
        filtro["categoria"] = categoria
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"acronimo": {"$regex": patron, "$options": "i"}},
            {"sede": {"$regex": patron, "$options": "i"}},
            {"organizador": {"$regex": patron, "$options": "i"}},
        ]
    return list(db.regiones.find(filtro).sort([("categoria", 1), ("acronimo", 1)]))


def listar_regiones_con_estadisticas(
    db, categoria: str = "Todas", busqueda: str = ""
) -> list[dict]:
    """
    Lista regiones enriquecidas mediante agregación MongoDB con:
    - ultimo_campeon: ganador (1° lugar) del torneo más reciente de la región
    - mas_campeonatos: equipo con más títulos (1° lugar) en la región
    - total_equipos, total_jugadores, total_torneos
    """
    filtro = {}
    if categoria != "Todas":
        filtro["categoria"] = categoria
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"acronimo": {"$regex": patron, "$options": "i"}},
            {"sede": {"$regex": patron, "$options": "i"}},
            {"organizador": {"$regex": patron, "$options": "i"}},
        ]

    pipeline = [
        {"$match": filtro},
        {
            "$lookup": {
                "from": "torneos",
                "let": {"rid": "$_id"},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$region_id", "$$rid"]}}},
                    {"$unwind": "$participantes"},
                    {"$match": {"participantes.posicion_final": 1}},
                    {"$sort": {"fecha_inicio": -1}},
                    {
                        "$facet": {
                            "ultimo": [
                                {"$limit": 1},
                                {
                                    "$project": {
                                        "_id": 0,
                                        "equipo": "$participantes.equipo_nombre",
                                        "acronimo": "$participantes.equipo_acronimo",
                                        "torneo": "$nombre",
                                    }
                                },
                            ],
                            "ranking": [
                                {
                                    "$group": {
                                        "_id": "$participantes.equipo_nombre",
                                        "titulos": {"$sum": 1},
                                    }
                                },
                                {"$sort": {"titulos": -1, "_id": 1}},
                                {"$limit": 1},
                            ],
                        }
                    },
                ],
                "as": "stats_campeones",
            }
        },
        {
            "$lookup": {
                "from": "equipos",
                "localField": "_id",
                "foreignField": "region_id",
                "as": "_equipos",
            }
        },
        {
            "$lookup": {
                "from": "jugadores",
                "localField": "_id",
                "foreignField": "region_id",
                "as": "_jugadores",
            }
        },
        {
            "$lookup": {
                "from": "torneos",
                "localField": "_id",
                "foreignField": "region_id",
                "as": "_torneos",
            }
        },
        {
            "$addFields": {
                "total_equipos": {"$size": "$_equipos"},
                "total_jugadores": {"$size": "$_jugadores"},
                "total_torneos": {"$size": "$_torneos"},
                "_stats": {"$arrayElemAt": ["$stats_campeones", 0]},
            }
        },
        {
            "$project": {
                "_equipos": 0,
                "_jugadores": 0,
                "_torneos": 0,
                "stats_campeones": 0,
            }
        },
        {"$sort": {"categoria": 1, "acronimo": 1}},
    ]

    resultados = list(db.regiones.aggregate(pipeline))
    for r in resultados:
        stats = r.pop("_stats", None) or {}
        ultimo_list = stats.get("ultimo") or []
        ranking_list = stats.get("ranking") or []

        if ultimo_list:
            u = ultimo_list[0]
            r["ultimo_campeon"] = f"{u['equipo']} ({u['torneo']})"
        else:
            r["ultimo_campeon"] = "Sin registros"

        if ranking_list:
            top = ranking_list[0]
            plural = "título" if top["titulos"] == 1 else "títulos"
            r["mas_campeonatos"] = f"{top['_id']} ({top['titulos']} {plural})"
        else:
            r["mas_campeonatos"] = "Sin registros"

    return resultados


def actualizar_region(client, db, region_id: ObjectId, campos: dict) -> int:
    """Actualiza datos de una región y sincroniza su acrónimo en torneos locales si cambia."""
    actualizacion = {}
    for k in ("nombre", "sede", "organizador"):
        if k in campos:
            actualizacion[k] = campos[k].strip()
    if "acronimo" in campos:
        actualizacion["acronimo"] = campos["acronimo"].strip().upper()
    if "categoria" in campos:
        if campos["categoria"] not in CATEGORIAS_REGION:
            raise ValueError("Categoría inválida.")
        actualizacion["categoria"] = campos["categoria"]

    if not actualizacion:
        return 0

    def _op(session):
        res = db.regiones.update_one(
            {"_id": region_id}, {"$set": actualizacion}, session=session
        )
        if "acronimo" in actualizacion:
            db.torneos.update_many(
                {"region_id": region_id},
                {"$set": {"liga": actualizacion["acronimo"]}},
                session=session,
            )
        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="región")


def eliminar_region(client, db, region_id: ObjectId) -> int:
    """Elimina una región solo si no tiene torneos, equipos ni jugadores asociados."""

    def _op(session):
        n_equipos = db.equipos.count_documents({"region_id": region_id}, session=session)
        n_jugadores = db.jugadores.count_documents({"region_id": region_id}, session=session)
        n_torneos = db.torneos.count_documents({"region_id": region_id}, session=session)

        if n_equipos or n_jugadores or n_torneos:
            partes = []
            if n_equipos:
                partes.append(f"{n_equipos} equipo(s)")
            if n_jugadores:
                partes.append(f"{n_jugadores} jugador(es)")
            if n_torneos:
                partes.append(f"{n_torneos} torneo(s)")
            raise IntegridadReferencialError(
                "No se puede eliminar esta región porque tiene registros asociados: "
                + ", ".join(partes)
                + "."
            )

        res = db.regiones.delete_one({"_id": region_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="región")
