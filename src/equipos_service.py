"""Servicio CRUD de Equipos y gestión atómica (ACID) de Rosters 5v5."""

import re
from bson import ObjectId

try:
    from src.common import (
        ESTADOS_EQUIPO,
        IntegridadReferencialError,
        ROLES_JUGADOR,
        RecursoNoEncontradoError,
        asegurar_utc,
        ejecutar_en_transaccion,
        traducir_error_mongo,
        validar_region_existente,
    )
except ImportError:
    from common import (
        ESTADOS_EQUIPO,
        IntegridadReferencialError,
        ROLES_JUGADOR,
        RecursoNoEncontradoError,
        asegurar_utc,
        ejecutar_en_transaccion,
        traducir_error_mongo,
        validar_region_existente,
    )


def _validar_estado_equipo(estado: str | None, nuevo_nombre: str | None) -> tuple[str, str | None]:
    """Valida el estado del equipo y exige ``nuevo_nombre`` cuando el estado es 'Cambio de nombre'."""
    est = (estado or "Activo").strip()
    if est not in ESTADOS_EQUIPO:
        raise ValueError(f"Estado de equipo inválido. Debe ser uno de: {', '.join(ESTADOS_EQUIPO)}.")
    if est == "Cambio de nombre":
        nuevo = (nuevo_nombre or "").strip()
        if len(nuevo) < 2:
            raise ValueError(
                "Cuando el estado del equipo es 'Cambio de nombre', debes indicar el nuevo nombre (mínimo 2 caracteres)."
            )
        return est, nuevo
    return est, None


def parsear_esponsores(esponsores) -> list[str]:
    """Convierte una cadena separada por comas o una lista en una lista limpia de esponsores."""
    if isinstance(esponsores, str):
        crudos = esponsores.split(",")
    elif isinstance(esponsores, list):
        crudos = esponsores
    else:
        raise ValueError("Formato de esponsores inválido.")

    limpios = []
    vistos = set()
    for item in crudos:
        val = str(item).strip()
        if val and val.lower() not in vistos:
            vistos.add(val.lower())
            limpios.append(val)

    if not limpios:
        raise ValueError("Debes ingresar al menos un esponsor (separados por coma si son varios).")
    return limpios


def crear_equipo(client, db, datos: dict) -> ObjectId:
    """Crea un equipo validando que pertenezca a una región preexistente y su estado."""
    esponsores = parsear_esponsores(datos.get("esponsores", ""))
    estado, nuevo_nombre = _validar_estado_equipo(
        datos.get("estado", "Activo"), datos.get("nuevo_nombre")
    )

    def _op(session):
        region = validar_region_existente(db, datos.get("region_id"), session=session)
        doc = {
            "nombre": datos["nombre"].strip(),
            "acronimo": datos["acronimo"].strip().upper(),
            "sede": datos["sede"].strip(),
            "fundado_en": asegurar_utc(datos["fundado_en"]),
            "ubicacion": datos["ubicacion"].strip(),
            "region_id": region["_id"],
            "esponsores": esponsores,
            "estado": estado,
            "nuevo_nombre": nuevo_nombre,
            "roster": {rol: None for rol in ROLES_JUGADOR},
        }
        res = db.equipos.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="equipo")


def listar_equipos(
    db,
    region_id: ObjectId | None = None,
    busqueda: str = "",
    estado: str = "Todos",
) -> list[dict]:
    """Lista equipos con los datos de su región, estado y detalle de su roster actual."""
    filtro = {}
    if region_id is not None:
        filtro["region_id"] = region_id
    if estado != "Todos" and estado in ESTADOS_EQUIPO:
        filtro["estado"] = estado
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"acronimo": {"$regex": patron, "$options": "i"}},
            {"nuevo_nombre": {"$regex": patron, "$options": "i"}},
            {"ubicacion": {"$regex": patron, "$options": "i"}},
            {"sede": {"$regex": patron, "$options": "i"}},
            {"esponsores": {"$regex": patron, "$options": "i"}},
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
            "$lookup": {
                "from": "jugadores",
                "localField": "_id",
                "foreignField": "equipo_actual_id",
                "as": "_jugadores_roster",
            }
        },
        {
            "$addFields": {
                "region_info": {"$arrayElemAt": ["$_region", 0]},
            }
        },
        {"$project": {"_region": 0}},
        {"$sort": {"nombre": 1}},
    ]

    equipos = list(db.equipos.aggregate(pipeline))
    for eq in equipos:
        reg = eq.get("region_info") or {}
        eq["region_acronimo"] = reg.get("acronimo", "-")
        eq["region_nombre"] = reg.get("nombre", "-")
        eq["estado"] = eq.get("estado") or "Activo"
        eq["estado_etiqueta"] = (
            f"Cambio de nombre → {eq['nuevo_nombre']}"
            if eq["estado"] == "Cambio de nombre" and eq.get("nuevo_nombre")
            else eq["estado"]
        )

        mapa_jugadores = {j["_id"]: j for j in eq.pop("_jugadores_roster", [])}
        roster_detallado = {}
        for rol in ROLES_JUGADOR:
            jid = (eq.get("roster") or {}).get(rol)
            jugador = mapa_jugadores.get(jid) if jid else None
            roster_detallado[rol] = jugador["alias"] if jugador else "Vacante"
        eq["roster_detallado"] = roster_detallado

    return equipos


def actualizar_equipo(client, db, equipo_id: ObjectId, campos: dict) -> int:
    """Actualiza datos de un equipo y sincroniza su nombre/acrónimo en jugadores y torneos."""

    def _op(session):
        equipo_actual = db.equipos.find_one({"_id": equipo_id}, session=session)
        if not equipo_actual:
            raise RecursoNoEncontradoError("El equipo seleccionado no existe.")

        actualizacion = {}
        for k in ("nombre", "sede", "ubicacion"):
            if k in campos:
                actualizacion[k] = campos[k].strip()
        if "acronimo" in campos:
            actualizacion["acronimo"] = campos["acronimo"].strip().upper()
        if "fundado_en" in campos:
            actualizacion["fundado_en"] = asegurar_utc(campos["fundado_en"])
        if "region_id" in campos:
            region = validar_region_existente(db, campos["region_id"], session=session)
            actualizacion["region_id"] = region["_id"]
        if "esponsores" in campos:
            actualizacion["esponsores"] = parsear_esponsores(campos["esponsores"])
        if "estado" in campos or "nuevo_nombre" in campos:
            est, nuevo = _validar_estado_equipo(
                campos.get("estado", equipo_actual.get("estado", "Activo")),
                campos.get("nuevo_nombre", equipo_actual.get("nuevo_nombre")),
            )
            actualizacion["estado"] = est
            actualizacion["nuevo_nombre"] = nuevo

        if not actualizacion:
            return 0

        res = db.equipos.update_one(
            {"_id": equipo_id}, {"$set": actualizacion}, session=session
        )

        # Sincronizar desnormalización controlada en jugadores y torneos (participantes + series)
        if "nombre" in actualizacion and actualizacion["nombre"] != equipo_actual["nombre"]:
            nuevo_nom = actualizacion["nombre"]
            db.jugadores.update_many(
                {"equipo_actual_id": equipo_id},
                {"$set": {"estado": nuevo_nom}},
                session=session,
            )
            db.torneos.update_many(
                {"participantes.equipo_id": equipo_id},
                {"$set": {"participantes.$[p].equipo_nombre": nuevo_nom}},
                array_filters=[{"p.equipo_id": equipo_id}],
                session=session,
            )
            db.torneos.update_many(
                {"fases.series.equipo_a_id": equipo_id},
                {"$set": {"fases.$[].series.$[sa].equipo_a_nombre": nuevo_nom}},
                array_filters=[{"sa.equipo_a_id": equipo_id}],
                session=session,
            )
            db.torneos.update_many(
                {"fases.series.equipo_b_id": equipo_id},
                {"$set": {"fases.$[].series.$[sb].equipo_b_nombre": nuevo_nom}},
                array_filters=[{"sb.equipo_b_id": equipo_id}],
                session=session,
            )

        if "acronimo" in actualizacion and actualizacion["acronimo"] != equipo_actual["acronimo"]:
            nuevo_acr = actualizacion["acronimo"]
            db.torneos.update_many(
                {"participantes.equipo_id": equipo_id},
                {"$set": {"participantes.$[p].equipo_acronimo": nuevo_acr}},
                array_filters=[{"p.equipo_id": equipo_id}],
                session=session,
            )
            db.torneos.update_many(
                {"fases.series.equipo_a_id": equipo_id},
                {"$set": {"fases.$[].series.$[sa].equipo_a_acronimo": nuevo_acr}},
                array_filters=[{"sa.equipo_a_id": equipo_id}],
                session=session,
            )
            db.torneos.update_many(
                {"fases.series.equipo_b_id": equipo_id},
                {"$set": {"fases.$[].series.$[sb].equipo_b_acronimo": nuevo_acr}},
                array_filters=[{"sb.equipo_b_id": equipo_id}],
                session=session,
            )

        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="equipo")


def asignar_jugador_a_roster(
    client, db, equipo_id: ObjectId, posicion: str, jugador_id: ObjectId
):
    """
    Asigna un jugador a una posición del roster de un equipo en una transacción ACID:
    - Si había otro jugador en esa posición, pasa a 'Free Agent'.
    - Si el jugador entrante estaba en otro equipo/posición, se libera su slot previo.
    - Actualiza el estado del jugador al nombre del equipo.
    """
    if posicion not in ROLES_JUGADOR:
        raise ValueError(f"Posición inválida. Debe ser una de: {', '.join(ROLES_JUGADOR)}.")

    def _op(session):
        equipo = db.equipos.find_one({"_id": equipo_id}, session=session)
        if not equipo:
            raise RecursoNoEncontradoError("El equipo seleccionado no existe.")

        jugador = db.jugadores.find_one({"_id": jugador_id}, session=session)
        if not jugador:
            raise RecursoNoEncontradoError("El jugador seleccionado no existe.")

        # 1. Liberar al ocupante anterior de esta posición (si es diferente)
        ocupante_anterior_id = (equipo.get("roster") or {}).get(posicion)
        if ocupante_anterior_id and ocupante_anterior_id != jugador_id:
            db.jugadores.update_one(
                {"_id": ocupante_anterior_id},
                {"$set": {"estado": "Free Agent", "equipo_actual_id": None}},
                session=session,
            )

        # 2. Quitar al jugador entrante de cualquier posición previa (en otro equipo o en este)
        for rol in ROLES_JUGADOR:
            db.equipos.update_many(
                {f"roster.{rol}": jugador_id},
                {"$set": {f"roster.{rol}": None}},
                session=session,
            )

        # 3. Asignar en la nueva posición del equipo
        db.equipos.update_one(
            {"_id": equipo_id},
            {"$set": {f"roster.{posicion}": jugador_id}},
            session=session,
        )

        # 4. Actualizar estado del jugador con el nombre del equipo
        db.jugadores.update_one(
            {"_id": jugador_id},
            {"$set": {"estado": equipo["nombre"], "equipo_actual_id": equipo_id}},
            session=session,
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="equipo")


def liberar_posicion_roster(client, db, equipo_id: ObjectId, posicion: str):
    """Libera una posición del roster del equipo y devuelve al jugador a 'Free Agent'."""
    if posicion not in ROLES_JUGADOR:
        raise ValueError("Posición inválida.")

    def _op(session):
        equipo = db.equipos.find_one({"_id": equipo_id}, session=session)
        if not equipo:
            raise RecursoNoEncontradoError("El equipo seleccionado no existe.")

        jugador_id = (equipo.get("roster") or {}).get(posicion)
        if jugador_id is None:
            return

        db.equipos.update_one(
            {"_id": equipo_id},
            {"$set": {f"roster.{posicion}": None}},
            session=session,
        )
        db.jugadores.update_one(
            {"_id": jugador_id},
            {"$set": {"estado": "Free Agent", "equipo_actual_id": None}},
            session=session,
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="equipo")


def eliminar_equipo(client, db, equipo_id: ObjectId) -> int:
    """
    Elimina un equipo si no tiene participaciones ni series registradas en torneos.
    Libera automáticamente a todos los jugadores de su roster a 'Free Agent' en la misma transacción.
    """

    def _op(session):
        n_torneos = db.torneos.count_documents(
            {
                "$or": [
                    {"participantes.equipo_id": equipo_id},
                    {"equipos_ids": equipo_id},
                    {"fases.equipos_ids": equipo_id},
                    {"fases.series.equipo_a_id": equipo_id},
                    {"fases.series.equipo_b_id": equipo_id},
                ]
            },
            session=session,
        )
        if n_torneos > 0:
            raise IntegridadReferencialError(
                f"No se puede eliminar este equipo porque participa o tiene series en {n_torneos} torneo(s). "
                "Retíralo primero de esos torneos."
            )

        db.jugadores.update_many(
            {"equipo_actual_id": equipo_id},
            {"$set": {"estado": "Free Agent", "equipo_actual_id": None}},
            session=session,
        )
        res = db.equipos.delete_one({"_id": equipo_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="equipo")
