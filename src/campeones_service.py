"""Servicio de Campeones con sincronización en vivo desde Riot Data Dragon."""

import re
from bson import ObjectId

try:
    from src.common import (
        CLASES_CAMPEON,
        IntegridadReferencialError,
        SUBCLASES_POR_CLASE,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )
    from src.ddragon_sync import (
        descargar_campeones_api,
        obtener_parche_actual,
    )
except ImportError:
    from common import (
        CLASES_CAMPEON,
        IntegridadReferencialError,
        SUBCLASES_POR_CLASE,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )
    from ddragon_sync import (
        descargar_campeones_api,
        obtener_parche_actual,
    )


def _validar_clase_subclase(clase: str, subclase: str):
    """Verifica que la pareja ``(clase, subclase)`` exista en la taxonomía oficial de Riot."""
    if clase not in CLASES_CAMPEON:
        raise ValueError(f"Clase inválida. Debe ser una de: {', '.join(CLASES_CAMPEON)}.")
    permitidas = SUBCLASES_POR_CLASE[clase]
    if subclase not in permitidas:
        raise ValueError(
            f"La subclase '{subclase}' no pertenece a la clase '{clase}'. "
            f"Permitidas: {', '.join(permitidas)}."
        )


def crear_campeon(client, db, datos: dict) -> ObjectId:
    """Crea un campeón validando clase, subclase, descripción de biografía y miniatura."""
    clase = datos["clase"]
    subclase = datos["subclase"]
    _validar_clase_subclase(clase, subclase)

    nombre = datos["nombre"].strip()
    id_riot = (datos.get("id_riot") or re.sub(r"[^A-Za-z0-9]", "", nombre)).strip()
    miniatura_url = (datos.get("miniatura_url") or "").strip()
    if not miniatura_url.startswith(("http://", "https://")):
        raise ValueError("La URL de la miniatura debe comenzar con http:// o https://.")

    version_dd = (datos.get("version_ddragon") or obtener_parche_actual()).strip()
    doc = {
        "id_riot": id_riot,
        "nombre": nombre,
        "titulo": (datos.get("titulo") or "").strip(),
        "clase": clase,
        "subclase": subclase,
        "descripcion": datos["descripcion"].strip(),
        "miniatura_url": miniatura_url,
        "version_ddragon": version_dd,
    }

    def _op(session):
        res = db.campeones.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="campeón")


def listar_campeones(
    db, clase: str = "Todas", subclase: str = "Todas", busqueda: str = ""
) -> list[dict]:
    """Lista campeones ordenados alfabéticamente con filtros por clase, subclase y texto."""
    filtro = {}
    if clase != "Todas":
        filtro["clase"] = clase
    if subclase != "Todas":
        filtro["subclase"] = subclase
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"titulo": {"$regex": patron, "$options": "i"}},
            {"descripcion": {"$regex": patron, "$options": "i"}},
        ]
    return list(db.campeones.find(filtro).sort("nombre", 1))


def actualizar_campeon(client, db, campeon_id: ObjectId, campos: dict) -> int:
    """Actualiza datos de un campeón validando coherencia clase/subclase."""

    def _op(session):
        actual = db.campeones.find_one({"_id": campeon_id}, session=session)
        if not actual:
            raise ValueError("El campeón seleccionado no existe.")

        clase = campos.get("clase", actual["clase"])
        subclase = campos.get("subclase", actual["subclase"])
        _validar_clase_subclase(clase, subclase)

        upd = {"clase": clase, "subclase": subclase}
        for k in ("nombre", "titulo", "descripcion", "miniatura_url", "version_ddragon"):
            if k in campos:
                upd[k] = campos[k].strip()

        res = db.campeones.update_one({"_id": campeon_id}, {"$set": upd}, session=session)
        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="campeón")


def eliminar_campeon(client, db, campeon_id: ObjectId) -> int:
    """Elimina un campeón solo si no aparece registrado en el draft de alguna partida."""

    def _op(session):
        en_partidas = db.torneos.count_documents(
            {
                "$or": [
                    {"fases.series.partidas.draft_a.campeon_id": campeon_id},
                    {"fases.series.partidas.draft_b.campeon_id": campeon_id},
                ]
            },
            session=session,
        )
        if en_partidas > 0:
            raise IntegridadReferencialError(
                f"No se puede eliminar este campeón porque fue jugado en {en_partidas} torneo(s)."
            )
        res = db.campeones.delete_one({"_id": campeon_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="campeón")


def sincronizar_campeones_desde_api(
    client,
    db,
    parche: str | None = None,
    idioma: str = "es_MX",
) -> dict:
    """
    Descarga dinámicamente los campeones oficiales desde Riot Data Dragon para el parche
    más reciente (`parche_actual`) o uno específico, e inserta/actualiza `db.campeones`
    en una transacción ACID (actualizando también la URL de miniatura al nuevo parche).
    """
    parche_usado, campeones_api = descargar_campeones_api(parche=parche, idioma=idioma)

    def _op(session):
        existentes = {
            c["id_riot"]: c
            for c in db.campeones.find({}, {"_id": 1, "id_riot": 1}, session=session)
        }
        insertados = 0
        actualizados = 0
        nuevos: list[str] = []

        for item in campeones_api:
            _validar_clase_subclase(item["clase"], item["subclase"])
            if item["id_riot"] not in existentes:
                db.campeones.insert_one(dict(item), session=session)
                insertados += 1
                nuevos.append(item["nombre"])
            else:
                res = db.campeones.update_one(
                    {"id_riot": item["id_riot"]},
                    {
                        "$set": {
                            "nombre": item["nombre"],
                            "titulo": item["titulo"],
                            "descripcion": item["descripcion"],
                            "miniatura_url": item["miniatura_url"],
                            "version_ddragon": item["version_ddragon"],
                        }
                    },
                    session=session,
                )
                if res.modified_count:
                    actualizados += 1

        return {
            "parche_actual": parche_usado,
            "total_api": len(campeones_api),
            "insertados": insertados,
            "actualizados": actualizados,
            "nuevos": nuevos,
        }

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="campeón")
