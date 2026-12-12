"""Servicio de Objetos y Baratijas con sincronización en vivo desde Riot Data Dragon."""

import re
from bson import ObjectId

try:
    from src.common import (
        CATEGORIAS_OBJETO,
        IntegridadReferencialError,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )
    from src.ddragon_sync import (
        descargar_objetos_api,
        obtener_parche_actual,
    )
except ImportError:
    from common import (
        CATEGORIAS_OBJETO,
        IntegridadReferencialError,
        ejecutar_en_transaccion,
        traducir_error_mongo,
    )
    from ddragon_sync import (
        descargar_objetos_api,
        obtener_parche_actual,
    )


def _validar_categoria_objeto(categoria: str, es_baratija: bool):
    """Verifica que la categoría pertenezca al catálogo cerrado y sea coherente con ``es_baratija``."""
    if categoria not in CATEGORIAS_OBJETO:
        raise ValueError(
            f"Categoría inválida. Debe ser una de: {', '.join(CATEGORIAS_OBJETO)}."
        )
    if es_baratija and categoria != "Baratija":
        raise ValueError("Una baratija debe pertenecer a la categoría 'Baratija'.")


def crear_objeto(client, db, datos: dict) -> ObjectId:
    """Crea un objeto o baratija validando categoría, costo en oro, descripción y miniatura."""
    es_baratija = bool(datos.get("es_baratija", False))
    categoria = datos["categoria"]
    _validar_categoria_objeto(categoria, es_baratija)

    nombre = datos["nombre"].strip()
    id_riot = str(datos.get("id_riot") or "").strip()
    if not id_riot:
        raise ValueError("El identificador de Riot (`id_riot`) es obligatorio.")

    miniatura_url = (datos.get("miniatura_url") or "").strip()
    if not miniatura_url.startswith(("http://", "https://")):
        raise ValueError("La URL de la miniatura debe comenzar con http:// o https://.")

    costo_oro = int(datos.get("costo_oro", 0))
    if costo_oro < 0:
        raise ValueError("El costo en oro no puede ser negativo.")

    version_dd = (datos.get("version_ddragon") or obtener_parche_actual()).strip()
    tags = [str(t).strip() for t in (datos.get("tags") or []) if str(t).strip()]

    doc = {
        "id_riot": id_riot,
        "nombre": nombre,
        "categoria": categoria,
        "es_baratija": es_baratija,
        "costo_oro": costo_oro,
        "descripcion": (datos.get("descripcion") or "").strip(),
        "tags": tags,
        "miniatura_url": miniatura_url,
        "version_ddragon": version_dd,
    }

    def _op(session):
        res = db.objetos.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="objeto")


def listar_objetos(
    db,
    categoria: str = "Todas",
    tipo: str = "Todos",
    busqueda: str = "",
) -> list[dict]:
    """Lista objetos y baratijas ordenados alfabéticamente con filtros por categoría, tipo y texto."""
    filtro: dict = {}
    if categoria != "Todas":
        filtro["categoria"] = categoria
    if tipo == "Objetos":
        filtro["es_baratija"] = False
    elif tipo == "Baratijas":
        filtro["es_baratija"] = True
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"descripcion": {"$regex": patron, "$options": "i"}},
            {"id_riot": {"$regex": patron, "$options": "i"}},
        ]
    return list(db.objetos.find(filtro).sort([("es_baratija", 1), ("nombre", 1)]))


def actualizar_objeto(client, db, objeto_id: ObjectId, campos: dict) -> int:
    """Actualiza datos de un objeto o baratija validando su categoría y costo."""

    def _op(session):
        actual = db.objetos.find_one({"_id": objeto_id}, session=session)
        if not actual:
            raise ValueError("El objeto seleccionado no existe.")

        es_baratija = bool(campos.get("es_baratija", actual.get("es_baratija", False)))
        categoria = campos.get("categoria", actual["categoria"])
        _validar_categoria_objeto(categoria, es_baratija)

        upd: dict = {"categoria": categoria, "es_baratija": es_baratija}
        for k in ("nombre", "descripcion", "miniatura_url", "version_ddragon"):
            if k in campos:
                upd[k] = campos[k].strip()
        if "costo_oro" in campos:
            costo = int(campos["costo_oro"])
            if costo < 0:
                raise ValueError("El costo en oro no puede ser negativo.")
            upd["costo_oro"] = costo
        if "tags" in campos:
            upd["tags"] = [str(t).strip() for t in (campos["tags"] or []) if str(t).strip()]

        res = db.objetos.update_one({"_id": objeto_id}, {"$set": upd}, session=session)
        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="objeto")


def eliminar_objeto(client, db, objeto_id: ObjectId) -> int:
    """Elimina un objeto/baratija solo si no aparece equipado en el build de alguna partida."""

    def _op(session):
        en_partidas = db.torneos.count_documents(
            {
                "$or": [
                    {"fases.series.partidas.draft_a.objetos.objeto_id": objeto_id},
                    {"fases.series.partidas.draft_b.objetos.objeto_id": objeto_id},
                    {"fases.series.partidas.draft_a.baratija.objeto_id": objeto_id},
                    {"fases.series.partidas.draft_b.baratija.objeto_id": objeto_id},
                ]
            },
            session=session,
        )
        if en_partidas > 0:
            raise IntegridadReferencialError(
                f"No se puede eliminar este objeto porque está equipado en {en_partidas} torneo(s)."
            )
        res = db.objetos.delete_one({"_id": objeto_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="objeto")


def sincronizar_objetos_desde_api(
    client,
    db,
    parche: str | None = None,
    idioma: str = "es_MX",
) -> dict:
    """
    Descarga dinámicamente los objetos y baratijas oficiales de la Grieta del Invocador
    desde Riot Data Dragon para `parche` (o `parche_actual`), e inserta/actualiza
    `db.objetos` en una transacción ACID (actualizando también la URL del ícono al parche).
    """
    parche_usado, objetos_api = descargar_objetos_api(parche=parche, idioma=idioma)

    def _op(session):
        existentes = {
            o["id_riot"]: o
            for o in db.objetos.find({}, {"_id": 1, "id_riot": 1}, session=session)
        }
        insertados = 0
        actualizados = 0
        nuevos: list[str] = []

        for item in objetos_api:
            _validar_categoria_objeto(item["categoria"], item["es_baratija"])
            if item["id_riot"] not in existentes:
                db.objetos.insert_one(dict(item), session=session)
                insertados += 1
                nuevos.append(item["nombre"])
            else:
                res = db.objetos.update_one(
                    {"id_riot": item["id_riot"]},
                    {
                        "$set": {
                            "nombre": item["nombre"],
                            "categoria": item["categoria"],
                            "es_baratija": item["es_baratija"],
                            "costo_oro": item["costo_oro"],
                            "descripcion": item["descripcion"],
                            "tags": item["tags"],
                            "miniatura_url": item["miniatura_url"],
                            "version_ddragon": item["version_ddragon"],
                        }
                    },
                    session=session,
                )
                if res.modified_count:
                    actualizados += 1

        total_baratijas = sum(1 for o in objetos_api if o["es_baratija"])
        return {
            "parche_actual": parche_usado,
            "total_api": len(objetos_api),
            "total_objetos": len(objetos_api) - total_baratijas,
            "total_baratijas": total_baratijas,
            "insertados": insertados,
            "actualizados": actualizados,
            "nuevos": nuevos,
        }

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="objeto")
