"""Servicio de Torneos, Fases, Series, Fearless Draft, Drafts 5v5 y cálculo de tablas/brackets."""

from datetime import datetime, timezone
import re
from uuid import uuid4
from bson import ObjectId

try:
    from src.common import (
        ESTACIONES_TORNEO,
        FASES_TORNEO,
        FORMATOS_SERIE,
        IntegridadReferencialError,
        PLANTILLAS_TORNEO,
        ROLES_JUGADOR,
        RecursoNoEncontradoError,
        SPLITS_TORNEO,
        TIPOS_FASE_INTERNACIONAL,
        TIPOS_FASE_LOCAL,
        VICTORIAS_POR_FORMATO,
        asegurar_utc,
        ejecutar_en_transaccion,
        permite_fearless_draft,
        traducir_error_mongo,
        validar_region_existente,
    )
except ImportError:
    from common import (
        ESTACIONES_TORNEO,
        FASES_TORNEO,
        FORMATOS_SERIE,
        IntegridadReferencialError,
        PLANTILLAS_TORNEO,
        ROLES_JUGADOR,
        RecursoNoEncontradoError,
        SPLITS_TORNEO,
        TIPOS_FASE_INTERNACIONAL,
        TIPOS_FASE_LOCAL,
        VICTORIAS_POR_FORMATO,
        asegurar_utc,
        ejecutar_en_transaccion,
        permite_fearless_draft,
        traducir_error_mongo,
        validar_region_existente,
    )


class TorneoBaseNoEncontradoError(ValueError):
    """Se lanza al intentar registrar Playoffs sin su Fase regular correspondiente."""


def construir_nombre_torneo_local(
    acronimo_region: str, etiqueta: str, anio: int, fase: str
) -> str:
    """Construye el nombre estándar: Región + Estación/Split + Año + Fase."""
    return f"{acronimo_region.strip()} {etiqueta.strip()} {anio} {fase.strip()}"


def crear_torneo(client, db, datos: dict) -> ObjectId:
    """
    Crea un torneo local (Fase regular, Playoffs o Qualifier) validando región preexistente
    y etiqueta mutuamente excluyente (estación o split), o un torneo internacional.
    Permite opcionalmente un 'nombre_personalizado' cuando el administrador lo desbloquea.
    """

    def _op(session):
        doc = datos.copy()
        doc.pop("fearless_draft", None)
        nombre_personalizado = (doc.pop("nombre_personalizado", None) or "").strip()
        parche = str(doc.get("parche") or "").strip()
        if len(parche) < 2:
            raise ValueError("Debes indicar el parche del torneo (ej. 16.24.1 o 16.19).")
        doc["parche"] = parche
        doc.setdefault("equipos_ids", [])
        doc.setdefault("participantes", [])
        doc.setdefault("fases", [])
        doc["fecha_inicio"] = asegurar_utc(doc["fecha_inicio"])
        if "fecha_fin" in doc:
            doc["fecha_fin"] = asegurar_utc(doc["fecha_fin"])

        if doc["alcance"] == "local":
            region = validar_region_existente(db, doc.get("region_id"), session=session)
            liga = region["acronimo"]
            doc["region_id"] = region["_id"]
            doc["liga"] = liga

            detalles = (doc.get("detalles_locales") or {}).copy()
            estacion = detalles.get("estacion")
            split = detalles.get("split")
            fase = detalles.get("fase")

            if bool(estacion) == bool(split):
                raise ValueError(
                    "Un torneo local debe etiquetarse por estación O por número de split (no ambos)."
                )
            if estacion and estacion not in ESTACIONES_TORNEO:
                raise ValueError(
                    f"Estación inválida. Debe ser una de: {', '.join(ESTACIONES_TORNEO)}."
                )
            if split and split not in SPLITS_TORNEO:
                raise ValueError(
                    f"Split inválido. Debe ser uno de: {', '.join(SPLITS_TORNEO)}."
                )
            if fase not in FASES_TORNEO:
                raise ValueError(
                    f"Fase inválida. Debe ser una de: {', '.join(FASES_TORNEO)}."
                )

            if estacion:
                detalles = {"estacion": estacion, "fase": fase}
                etiqueta = estacion
                campo_periodo = "detalles_locales.estacion"
            else:
                detalles = {"split": split, "fase": fase}
                etiqueta = split
                campo_periodo = "detalles_locales.split"

            doc["detalles_locales"] = detalles
            anio = doc["fecha_inicio"].year
            nombre_auto = construir_nombre_torneo_local(liga, etiqueta, anio, fase)

            if fase == "Playoffs":
                inicio_anio = datetime(anio, 1, 1, tzinfo=timezone.utc)
                fin_anio = datetime(anio + 1, 1, 1, tzinfo=timezone.utc)
                torneo_base = db.torneos.find_one(
                    {
                        "alcance": "local",
                        "region_id": region["_id"],
                        "detalles_locales.fase": "Fase regular",
                        campo_periodo: etiqueta,
                        "fecha_inicio": {"$gte": inicio_anio, "$lt": fin_anio},
                    },
                    session=session,
                )
                if not torneo_base:
                    esperado = construir_nombre_torneo_local(
                        liga, etiqueta, anio, "Fase regular"
                    )
                    raise TorneoBaseNoEncontradoError(
                        f"No se pueden crear los Playoffs porque no existe su Fase regular ('{esperado}')."
                    )

                fecha_base = asegurar_utc(torneo_base["fecha_inicio"])
                if doc["fecha_inicio"] < fecha_base:
                    raise ValueError(
                        f"Los Playoffs no pueden iniciar antes que '{torneo_base['nombre']}' ({fecha_base.date()})."
                    )

                doc["torneo_base_id"] = torneo_base["_id"]
            else:
                doc.pop("torneo_base_id", None)

            doc["nombre"] = nombre_personalizado if nombre_personalizado else nombre_auto
        else:
            doc["nombre"] = doc["nombre"].strip()
            doc.pop("liga", None)
            doc.pop("region_id", None)
            doc.pop("detalles_locales", None)
            doc.pop("torneo_base_id", None)

        res = db.torneos.insert_one(doc, session=session)
        return res.inserted_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def listar_torneos(
    db,
    alcance: str = "Todos",
    busqueda: str = "",
    region_id: ObjectId | None = None,
    parche: str = "Todos",
) -> list[dict]:
    """Consulta torneos aplicando filtros dinámicos de forma segura."""
    filtro = {}
    if alcance != "Todos":
        filtro["alcance"] = alcance
    if region_id is not None:
        filtro["region_id"] = region_id
    if parche and parche != "Todos":
        filtro["parche"] = parche.strip()
    if busqueda.strip():
        patron = re.escape(busqueda.strip())
        filtro["$or"] = [
            {"nombre": {"$regex": patron, "$options": "i"}},
            {"liga": {"$regex": patron, "$options": "i"}},
            {"parche": {"$regex": patron, "$options": "i"}},
        ]

    return list(db.torneos.find(filtro).sort("fecha_inicio", -1))


def actualizar_torneo(client, db, torneo_id: ObjectId, campos: dict) -> int:
    """Actualiza campos editables del torneo (parche, prize_pool_usd, fecha_fin)."""

    def _op(session):
        actualizacion = campos.copy()
        actualizacion.pop("fearless_draft", None)
        if "parche" in actualizacion:
            p = str(actualizacion["parche"] or "").strip()
            if len(p) < 2:
                raise ValueError("El parche del torneo debe tener al menos 2 caracteres.")
            actualizacion["parche"] = p
        if "fecha_fin" in actualizacion:
            actualizacion["fecha_fin"] = asegurar_utc(actualizacion["fecha_fin"])
        if not actualizacion:
            return 0
        res = db.torneos.update_one(
            {"_id": torneo_id},
            {"$set": actualizacion},
            session=session,
        )
        return res.modified_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def registrar_participante(
    client,
    db,
    torneo_id: ObjectId,
    equipo_id: ObjectId,
    posicion_final: int,
    premio_usd: float,
):
    """
    Inscribe o registra el resultado de un equipo en un torneo dentro de una transacción ACID.
    Valida existencia, región en torneos locales, unicidad de campeón (1° lugar) y límite de prize pool.
    """
    if posicion_final < 1:
        raise ValueError("La posición final debe ser al menos 1.")
    if premio_usd < 0:
        raise ValueError("El premio no puede ser negativo.")

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        equipo = db.equipos.find_one({"_id": equipo_id}, session=session)
        if not equipo:
            raise RecursoNoEncontradoError("El equipo seleccionado no existe.")

        if torneo["alcance"] == "local" and torneo.get("region_id"):
            if equipo["region_id"] != torneo["region_id"]:
                raise IntegridadReferencialError(
                    "En un torneo local solo pueden participar equipos pertenecientes a la misma región."
                )

        participantes = list(torneo.get("participantes") or [])
        otros = [p for p in participantes if p["equipo_id"] != equipo_id]

        if posicion_final == 1 and any(p["posicion_final"] == 1 for p in otros):
            raise ValueError(
                "Este torneo ya tiene otro campeón (1° lugar) registrado. "
                "Retíralo o cámbiale la posición primero."
            )

        premios_otros = sum(float(p.get("premio_usd", 0)) for p in otros)
        if premios_otros + float(premio_usd) > float(torneo["prize_pool_usd"]) + 1e-6:
            disponible = float(torneo["prize_pool_usd"]) - premios_otros
            raise ValueError(
                f"El premio excede el Prize Pool del torneo (disponible: ${disponible:,.2f} USD)."
            )

        entrada = {
            "equipo_id": equipo["_id"],
            "equipo_nombre": equipo["nombre"],
            "equipo_acronimo": equipo["acronimo"],
            "posicion_final": int(posicion_final),
            "premio_usd": float(premio_usd),
        }
        otros.append(entrada)
        db.torneos.update_one(
            {"_id": torneo_id},
            {
                "$set": {"participantes": otros},
                "$addToSet": {"equipos_ids": equipo["_id"]},
            },
            session=session,
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def eliminar_participante(client, db, torneo_id: ObjectId, equipo_id: ObjectId):
    """Retira un resultado de `participantes`; solo lo quita de `equipos_ids` si no figura en fases/series."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            return
        en_fases = False
        for f in torneo.get("fases") or []:
            if equipo_id in (f.get("equipos_ids") or []):
                en_fases = True
                break
            for s in f.get("series") or []:
                if equipo_id in (s.get("equipo_a_id"), s.get("equipo_b_id")):
                    en_fases = True
                    break
            if en_fases:
                break

        pull_spec: dict = {"participantes": {"equipo_id": equipo_id}}
        if not en_fases:
            pull_spec["equipos_ids"] = equipo_id

        db.torneos.update_one(
            {"_id": torneo_id},
            {"$pull": pull_spec},
            session=session,
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


# =============================================================================
# GESTIÓN DE FASES Y SERIES (PLAY-IN, GRUPOS, SWISS STAGE, PLAYOFFS)
# =============================================================================
def _validar_tipo_fase_para_torneo(torneo: dict, tipo_fase: str):
    """Valida que el tipo de fase sea compatible con el alcance del torneo (Play-In solo internacional)."""
    if torneo["alcance"] == "local":
        if tipo_fase == "Play-In":
            raise ValueError("La fase 'Play-In' no existe en torneos locales (solo internacionales).")
        if tipo_fase not in TIPOS_FASE_LOCAL:
            raise ValueError(f"Tipo de fase inválido para torneo local: {tipo_fase}.")
    else:
        if tipo_fase not in TIPOS_FASE_INTERNACIONAL:
            raise ValueError(f"Tipo de fase inválido: {tipo_fase}.")


def _validar_marcador_serie(formato: str, score_a: int, score_b: int, estado: str):
    """Valida marcador y estado de una serie Bo1/Bo3/Bo5 y retorna ``(score_a, score_b, ganador)``."""
    if formato not in FORMATOS_SERIE:
        raise ValueError(f"Formato de serie inválido. Usa: {', '.join(FORMATOS_SERIE)}.")
    if estado not in ("pendiente", "finalizada"):
        raise ValueError("Estado de serie inválido.")

    meta = VICTORIAS_POR_FORMATO[formato]
    if estado == "pendiente":
        return 0, 0, None

    if score_a < 0 or score_b < 0 or score_a > meta or score_b > meta:
        raise ValueError(f"Para {formato}, cada marcador debe estar entre 0 y {meta}.")
    if score_a == score_b:
        raise ValueError("Una serie finalizada no puede terminar en empate.")
    if max(score_a, score_b) != meta:
        raise ValueError(f"Para finalizar un {formato}, el ganador debe llegar exactamente a {meta}.")
    return int(score_a), int(score_b), ("a" if score_a > score_b else "b")


def aplicar_plantilla_fases(
    client,
    db,
    torneo_id: ObjectId,
    nombre_plantilla: str,
    cupos_playoffs: int | None = None,
    modalidad_liga: str | None = None,
):
    """Carga una estructura oficial de fases (Worlds, MSI, First Stand o Local) en el torneo."""
    if nombre_plantilla not in PLANTILLAS_TORNEO:
        raise ValueError("Plantilla de torneo desconocida.")
    plantilla = PLANTILLAS_TORNEO[nombre_plantilla]

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        if plantilla["alcance"] != torneo["alcance"]:
            raise ValueError(
                f"La plantilla '{nombre_plantilla}' corresponde a torneos de alcance '{plantilla['alcance']}'."
            )

        fases_nuevas = []
        for idx, (nom, tipo) in enumerate(plantilla["fases"], start=1):
            fase_doc = {
                "nombre": nom,
                "tipo": tipo,
                "orden": idx,
                "equipos_ids": [],
                "series": [],
            }
            if tipo in ("Liga (Round Robin)", "Fase de Grupos"):
                if cupos_playoffs is not None:
                    fase_doc["cupos_playoffs"] = int(cupos_playoffs)
                if modalidad_liga:
                    fase_doc["modalidad_liga"] = modalidad_liga.strip()
            fases_nuevas.append(fase_doc)

        db.torneos.update_one(
            {"_id": torneo_id},
            {"$set": {"formato_torneo": nombre_plantilla, "fases": fases_nuevas}},
            session=session,
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def agregar_fase(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    tipo_fase: str,
    cupos_playoffs: int | None = None,
    modalidad_liga: str | None = None,
):
    """Agrega una nueva fase al torneo respetando la prohibición de Play-In en locales."""
    nombre_limpio = nombre_fase.strip()
    if len(nombre_limpio) < 2:
        raise ValueError("El nombre de la fase debe tener al menos 2 caracteres.")

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        _validar_tipo_fase_para_torneo(torneo, tipo_fase)

        fases = list(torneo.get("fases") or [])
        if any(f["nombre"].lower() == nombre_limpio.lower() for f in fases):
            raise ValueError(f"Ya existe una fase llamada '{nombre_limpio}' en este torneo.")

        nueva = {
            "nombre": nombre_limpio,
            "tipo": tipo_fase,
            "orden": len(fases) + 1,
            "equipos_ids": [],
            "series": [],
        }
        if cupos_playoffs is not None:
            nueva["cupos_playoffs"] = int(cupos_playoffs)
        if modalidad_liga:
            nueva["modalidad_liga"] = modalidad_liga.strip()

        db.torneos.update_one(
            {"_id": torneo_id}, {"$push": {"fases": nueva}}, session=session
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def configurar_fase_liga(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    cupos_playoffs: int | None = None,
    modalidad_liga: str | None = None,
):
    """Actualiza el número de cupos a Playoffs y modalidad (Single/Double Round Robin) de una fase."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        fases = list(torneo.get("fases") or [])
        encontrada = False
        for f in fases:
            if f["nombre"] == nombre_fase:
                if cupos_playoffs is not None:
                    f["cupos_playoffs"] = int(cupos_playoffs)
                if modalidad_liga is not None:
                    f["modalidad_liga"] = modalidad_liga.strip() or None
                encontrada = True
                break
        if not encontrada:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe en el torneo.")
        db.torneos.update_one({"_id": torneo_id}, {"$set": {"fases": fases}}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def eliminar_fase(client, db, torneo_id: ObjectId, nombre_fase: str):
    """Elimina una fase del torneo y reordena las restantes."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        restantes = [f for f in (torneo.get("fases") or []) if f["nombre"] != nombre_fase]
        for idx, f in enumerate(restantes, start=1):
            f["orden"] = idx
        db.torneos.update_one(
            {"_id": torneo_id}, {"$set": {"fases": restantes}}, session=session
        )

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def asignar_equipos_a_fase(
    client, db, torneo_id: ObjectId, nombre_fase: str, equipos_ids: list[ObjectId]
):
    """Asigna los equipos participantes a una fase específica validando región si el torneo es local."""
    unicos = list(dict.fromkeys(equipos_ids))

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        if unicos:
            encontrados = list(db.equipos.find({"_id": {"$in": unicos}}, session=session))
            if len(encontrados) != len(unicos):
                raise RecursoNoEncontradoError("Uno o más equipos seleccionados no existen.")
            if torneo["alcance"] == "local" and torneo.get("region_id"):
                for eq in encontrados:
                    if eq["region_id"] != torneo["region_id"]:
                        raise IntegridadReferencialError(
                            f"El equipo '{eq['nombre']}' no pertenece a la región del torneo local."
                        )

        fases = list(torneo.get("fases") or [])
        actualizada = False
        for f in fases:
            if f["nombre"] == nombre_fase:
                f["equipos_ids"] = unicos
                actualizada = True
                break
        if not actualizada:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe en el torneo.")

        update_ops = {"$set": {"fases": fases}}
        if unicos:
            update_ops["$addToSet"] = {"equipos_ids": {"$each": unicos}}
        db.torneos.update_one({"_id": torneo_id}, update_ops, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def _sincronizar_campeon_desde_gran_final(torneo: dict, ganador: dict, perdedor: dict) -> list[dict]:
    """Actualiza automáticamente 1° y 2° lugar en participantes al finalizar una Gran Final."""
    participantes = list(torneo.get("participantes") or [])
    por_id = {p["equipo_id"]: p for p in participantes}

    # Si había otro 1° lugar previo distinto, bajarlo temporalmente o reemplazar
    for p in participantes:
        if p["posicion_final"] == 1 and p["equipo_id"] != ganador["_id"]:
            p["posicion_final"] = 3
        elif p["posicion_final"] == 2 and p["equipo_id"] != perdedor["_id"]:
            p["posicion_final"] = 3

    for pos, eq in ((1, ganador), (2, perdedor)):
        if eq["_id"] in por_id:
            por_id[eq["_id"]]["posicion_final"] = pos
            por_id[eq["_id"]]["equipo_nombre"] = eq["nombre"]
            por_id[eq["_id"]]["equipo_acronimo"] = eq["acronimo"]
        else:
            participantes.append(
                {
                    "equipo_id": eq["_id"],
                    "equipo_nombre": eq["nombre"],
                    "equipo_acronimo": eq["acronimo"],
                    "posicion_final": pos,
                    "premio_usd": 0.0,
                }
            )
    return participantes


def _validar_fearless_para_fecha(fecha_dt: datetime | None, fearless_draft: bool) -> bool:
    """
    Valida que Fearless Draft solo pueda activarse en enfrentamientos a partir del
    14 de julio de 2022 (LDL: Ultra Prime Academy vs. Young Miracles).
    """
    if not fearless_draft:
        return False
    if not permite_fearless_draft(fecha_dt):
        raise ValueError(
            "Fearless Draft solo está disponible para enfrentamientos del 14 de julio de 2022 "
            "en adelante (primer partido oficial: LDL — Ultra Prime Academy vs. Young Miracles)."
        )
    return True


def _validar_partidas_sin_repetidos_fearless(partidas: list[dict]):
    """Verifica que los mapas existentes de una serie no repitan campeones antes de activar Fearless Draft."""
    vistos: dict[ObjectId, tuple[int, str]] = {}
    conflictos = []
    for p in sorted(partidas, key=lambda x: x["numero_mapa"]):
        for pk in (p.get("draft_a") or []) + (p.get("draft_b") or []):
            cid = pk["campeon_id"]
            if cid in vistos:
                m_prev, c_nom = vistos[cid]
                conflictos.append(f"{c_nom} (Mapas {m_prev} y {p['numero_mapa']})")
            else:
                vistos[cid] = (p["numero_mapa"], pk["campeon_nombre"])
    if conflictos:
        raise ValueError(
            "No se puede activar Fearless Draft porque la serie ya tiene campeones repetidos entre mapas: "
            + ", ".join(dict.fromkeys(conflictos))
            + "."
        )


def registrar_serie(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    ronda: str,
    formato: str,
    equipo_a_id: ObjectId,
    equipo_b_id: ObjectId,
    score_a: int = 0,
    score_b: int = 0,
    estado: str = "finalizada",
    fecha: datetime | None = None,
    fearless_draft: bool = False,
) -> str:
    """Registra una serie/partido dentro de una fase y sincroniza campeón si es Gran Final."""
    if equipo_a_id == equipo_b_id:
        raise ValueError("Un equipo no puede enfrentarse contra sí mismo.")
    sa, sb, lado_ganador = _validar_marcador_serie(formato, score_a, score_b, estado)

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        eq_a = db.equipos.find_one({"_id": equipo_a_id}, session=session)
        eq_b = db.equipos.find_one({"_id": equipo_b_id}, session=session)
        if not eq_a or not eq_b:
            raise RecursoNoEncontradoError("Ambos equipos deben existir en la base de datos.")

        if torneo["alcance"] == "local" and torneo.get("region_id"):
            if eq_a["region_id"] != torneo["region_id"] or eq_b["region_id"] != torneo["region_id"]:
                raise IntegridadReferencialError(
                    "En un torneo local solo pueden enfrentarse equipos de la misma región."
                )

        fases = list(torneo.get("fases") or [])
        fase_obj = next((f for f in fases if f["nombre"] == nombre_fase), None)
        if not fase_obj:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe en el torneo.")

        fecha_dt = asegurar_utc(fecha) if fecha is not None else asegurar_utc(torneo.get("fecha_inicio"))
        fd_flag = _validar_fearless_para_fecha(fecha_dt, bool(fearless_draft))

        ganador_id = None
        if lado_ganador == "a":
            ganador_id = eq_a["_id"]
        elif lado_ganador == "b":
            ganador_id = eq_b["_id"]

        serie_id = f"S-{uuid4().hex[:6].upper()}"
        serie_doc = {
            "serie_id": serie_id,
            "ronda": ronda.strip(),
            "formato": formato,
            "fecha": fecha_dt,
            "fearless_draft": fd_flag,
            "equipo_a_id": eq_a["_id"],
            "equipo_a_acronimo": eq_a["acronimo"],
            "equipo_a_nombre": eq_a["nombre"],
            "equipo_b_id": eq_b["_id"],
            "equipo_b_acronimo": eq_b["acronimo"],
            "equipo_b_nombre": eq_b["nombre"],
            "score_a": sa,
            "score_b": sb,
            "ganador_id": ganador_id,
            "estado": estado,
            "partidas": [],
        }

        fase_obj["series"].append(serie_doc)
        for eid in (eq_a["_id"], eq_b["_id"]):
            if eid not in fase_obj["equipos_ids"]:
                fase_obj["equipos_ids"].append(eid)

        set_fields = {"fases": fases}
        if ronda.strip() == "Gran Final" and estado == "finalizada" and ganador_id:
            ganador = eq_a if ganador_id == eq_a["_id"] else eq_b
            perdedor = eq_b if ganador_id == eq_a["_id"] else eq_a
            set_fields["participantes"] = _sincronizar_campeon_desde_gran_final(
                torneo, ganador, perdedor
            )

        db.torneos.update_one(
            {"_id": torneo_id},
            {
                "$set": set_fields,
                "$addToSet": {"equipos_ids": {"$each": [eq_a["_id"], eq_b["_id"]]}},
            },
            session=session,
        )
        return serie_id

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def actualizar_resultado_serie(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    serie_id: str,
    score_a: int,
    score_b: int,
    estado: str = "finalizada",
    fecha: datetime | None = None,
    fearless_draft: bool | None = None,
):
    """Actualiza marcador, estado, fecha y/o interruptor Fearless Draft de una serie."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        fases = list(torneo.get("fases") or [])
        fase_obj = next((f for f in fases if f["nombre"] == nombre_fase), None)
        if not fase_obj:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe.")

        serie = next((s for s in fase_obj["series"] if s["serie_id"] == serie_id), None)
        if not serie:
            raise RecursoNoEncontradoError(f"La serie '{serie_id}' no existe.")

        sa, sb, lado_ganador = _validar_marcador_serie(
            serie["formato"], score_a, score_b, estado
        )
        serie["score_a"] = sa
        serie["score_b"] = sb
        serie["estado"] = estado
        if lado_ganador == "a":
            serie["ganador_id"] = serie["equipo_a_id"]
        elif lado_ganador == "b":
            serie["ganador_id"] = serie["equipo_b_id"]
        else:
            serie["ganador_id"] = None

        fecha_eff = (
            asegurar_utc(fecha)
            if fecha is not None
            else asegurar_utc(serie.get("fecha") or torneo.get("fecha_inicio"))
        )
        serie["fecha"] = fecha_eff

        if fearless_draft is not None:
            fd_val = _validar_fearless_para_fecha(fecha_eff, bool(fearless_draft))
            if fd_val:
                _validar_partidas_sin_repetidos_fearless(serie.get("partidas") or [])
            serie["fearless_draft"] = fd_val
        elif not permite_fearless_draft(fecha_eff):
            serie["fearless_draft"] = False
        else:
            serie["fearless_draft"] = bool(serie.get("fearless_draft", False))

        set_fields = {"fases": fases}
        if serie["ronda"] == "Gran Final" and estado == "finalizada" and serie["ganador_id"]:
            ganador = {
                "_id": serie["equipo_a_id"] if lado_ganador == "a" else serie["equipo_b_id"],
                "nombre": serie["equipo_a_nombre"] if lado_ganador == "a" else serie["equipo_b_nombre"],
                "acronimo": serie["equipo_a_acronimo"] if lado_ganador == "a" else serie["equipo_b_acronimo"],
            }
            perdedor = {
                "_id": serie["equipo_b_id"] if lado_ganador == "a" else serie["equipo_a_id"],
                "nombre": serie["equipo_b_nombre"] if lado_ganador == "a" else serie["equipo_a_nombre"],
                "acronimo": serie["equipo_b_acronimo"] if lado_ganador == "a" else serie["equipo_a_acronimo"],
            }
            set_fields["participantes"] = _sincronizar_campeon_desde_gran_final(
                torneo, ganador, perdedor
            )

        db.torneos.update_one({"_id": torneo_id}, {"$set": set_fields}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def actualizar_fearless_serie(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    serie_id: str,
    fearless_draft: bool,
):
    """Activa o desactiva el interruptor Fearless Draft de un enfrentamiento específico."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        fases = list(torneo.get("fases") or [])
        fase_obj = next((f for f in fases if f["nombre"] == nombre_fase), None)
        if not fase_obj:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe.")

        serie = next((s for s in fase_obj["series"] if s["serie_id"] == serie_id), None)
        if not serie:
            raise RecursoNoEncontradoError(f"La serie '{serie_id}' no existe.")

        fecha_eff = asegurar_utc(serie.get("fecha") or torneo.get("fecha_inicio"))
        fd_val = _validar_fearless_para_fecha(fecha_eff, bool(fearless_draft))
        if fd_val:
            _validar_partidas_sin_repetidos_fearless(serie.get("partidas") or [])
        serie["fearless_draft"] = fd_val

        db.torneos.update_one({"_id": torneo_id}, {"$set": {"fases": fases}}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def eliminar_serie(client, db, torneo_id: ObjectId, nombre_fase: str, serie_id: str):
    """Elimina una serie específica de una fase del torneo."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        fases = list(torneo.get("fases") or [])
        for f in fases:
            if f["nombre"] == nombre_fase:
                f["series"] = [s for s in f["series"] if s["serie_id"] != serie_id]
                break
        db.torneos.update_one({"_id": torneo_id}, {"$set": {"fases": fases}}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def _normalizar_draft_lado(db, session, picks: list[dict], etiqueta_equipo: str) -> list[dict]:
    """
    Valida y enriquece los 5 picks (uno por rol) de un equipo consultando las colecciones
    ``campeones`` y ``objetos`` (hasta 6 objetos regulares + 1 baratija por jugador).
    """
    if not isinstance(picks, list) or len(picks) != 5:
        raise ValueError(
            f"El draft de {etiqueta_equipo} debe contener exactamente 5 campeones (uno por posición)."
        )

    roles_vistos: set[str] = set()
    camp_ids: list[ObjectId] = []
    obj_ids_consulta: set[ObjectId] = set()
    builds_crudos: dict[str, tuple[list[ObjectId], ObjectId | None]] = {}

    for p in picks:
        pos = str(p.get("posicion") or "").strip()
        if pos not in ROLES_JUGADOR:
            raise ValueError(f"Posición inválida en draft de {etiqueta_equipo}: '{pos}'.")
        if pos in roles_vistos:
            raise ValueError(f"Posición duplicada '{pos}' en el draft de {etiqueta_equipo}.")
        roles_vistos.add(pos)

        alias = str(p.get("jugador_alias") or "").strip()
        if not alias:
            raise ValueError(
                f"Debes indicar el alias del jugador de {pos} para {etiqueta_equipo}."
            )

        cid = p.get("campeon_id")
        if not isinstance(cid, ObjectId):
            raise ValueError(
                f"Campeón inválido en {pos} de {etiqueta_equipo}: selecciona un campeón oficial."
            )
        camp_ids.append(cid)

        # Extraer hasta 6 objetos regulares (soporta 'objetos_ids' o 'objetos' ya embebidos)
        raw_objs = p.get("objetos_ids")
        if raw_objs is None and p.get("objetos") is not None:
            raw_objs = [
                o["objeto_id"] if isinstance(o, dict) else o for o in (p.get("objetos") or [])
            ]
        lista_obj_ids: list[ObjectId] = []
        if raw_objs is not None:
            if not isinstance(raw_objs, list):
                raise ValueError(f"Lista de objetos inválida en {pos} de {etiqueta_equipo}.")
            if len(raw_objs) > 6:
                raise ValueError(
                    f"Un jugador solo puede equipar hasta 6 objetos ({pos} de {etiqueta_equipo})."
                )
            for oid in raw_objs:
                if not isinstance(oid, ObjectId):
                    raise ValueError(
                        f"Objeto inválido en {pos} de {etiqueta_equipo}: selecciona objetos oficiales."
                    )
                lista_obj_ids.append(oid)
                obj_ids_consulta.add(oid)

        # Extraer 0 o 1 baratija (soporta 'baratija_id' o 'baratija' embebida)
        baratija_id = p.get("baratija_id")
        if baratija_id is None and isinstance(p.get("baratija"), dict):
            baratija_id = p["baratija"].get("objeto_id")
        if baratija_id is not None:
            if not isinstance(baratija_id, ObjectId):
                raise ValueError(
                    f"Baratija inválida en {pos} de {etiqueta_equipo}: selecciona una baratija oficial."
                )
            obj_ids_consulta.add(baratija_id)

        builds_crudos[pos] = (lista_obj_ids, baratija_id)

    if len(set(camp_ids)) != 5:
        raise ValueError(
            f"No se puede repetir campeón dentro del mismo equipo ({etiqueta_equipo})."
        )

    docs_camp = {
        c["_id"]: c
        for c in db.campeones.find({"_id": {"$in": camp_ids}}, session=session)
    }
    if len(docs_camp) != len(set(camp_ids)):
        raise IntegridadReferencialError(
            f"Uno o más campeones seleccionados para {etiqueta_equipo} no existen en la base de datos."
        )

    docs_obj: dict[ObjectId, dict] = {}
    if obj_ids_consulta:
        docs_obj = {
            o["_id"]: o
            for o in db.objetos.find({"_id": {"$in": list(obj_ids_consulta)}}, session=session)
        }
        if len(docs_obj) != len(obj_ids_consulta):
            raise IntegridadReferencialError(
                f"Uno o más objetos o baratijas seleccionados para {etiqueta_equipo} no existen en la base de datos."
            )

    orden_roles = {r: idx for idx, r in enumerate(ROLES_JUGADOR)}
    resultado = []
    for p in sorted(picks, key=lambda x: orden_roles[x["posicion"]]):
        pos = p["posicion"]
        c_doc = docs_camp[p["campeon_id"]]
        lista_obj_ids, baratija_id = builds_crudos[pos]

        objetos_embebidos = []
        for oid in lista_obj_ids:
            o_doc = docs_obj[oid]
            if o_doc.get("es_baratija"):
                raise ValueError(
                    f"'{o_doc['nombre']}' es una baratija y debe ir en el espacio exclusivo de baratija "
                    f"({pos} de {etiqueta_equipo})."
                )
            objetos_embebidos.append(
                {
                    "objeto_id": o_doc["_id"],
                    "nombre": o_doc["nombre"],
                    "miniatura_url": o_doc["miniatura_url"],
                }
            )

        baratija_embebida = None
        if baratija_id is not None:
            b_doc = docs_obj[baratija_id]
            if not b_doc.get("es_baratija"):
                raise ValueError(
                    f"'{b_doc['nombre']}' no es una baratija oficial y no puede colocarse en el espacio "
                    f"de baratija ({pos} de {etiqueta_equipo})."
                )
            baratija_embebida = {
                "objeto_id": b_doc["_id"],
                "nombre": b_doc["nombre"],
                "miniatura_url": b_doc["miniatura_url"],
            }

        resultado.append(
            {
                "posicion": pos,
                "jugador_alias": str(p["jugador_alias"]).strip(),
                "campeon_id": c_doc["_id"],
                "campeon_nombre": c_doc["nombre"],
                "miniatura_url": c_doc["miniatura_url"],
                "objetos": objetos_embebidos,
                "baratija": baratija_embebida,
            }
        )
    return resultado


def registrar_partida_en_serie(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    serie_id: str,
    numero_mapa: int,
    ganador_id: ObjectId,
    draft_a: list[dict],
    draft_b: list[dict],
):
    """
    Registra o actualiza el draft de campeones (5 vs 5 por posición) de un mapa específico
    dentro de una serie, validando unicidad de los 10 campeones y Fearless Draft si el
    enfrentamiento tiene activo dicho interruptor.
    """
    max_mapas_por_formato = {"Bo1": 1, "Bo3": 3, "Bo5": 5}

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")

        fases = list(torneo.get("fases") or [])
        fase_obj = next((f for f in fases if f["nombre"] == nombre_fase), None)
        if not fase_obj:
            raise RecursoNoEncontradoError(f"La fase '{nombre_fase}' no existe.")

        serie = next((s for s in fase_obj["series"] if s["serie_id"] == serie_id), None)
        if not serie:
            raise RecursoNoEncontradoError(f"La serie '{serie_id}' no existe.")

        max_m = max_mapas_por_formato.get(serie["formato"], 5)
        num_m = int(numero_mapa)
        if num_m < 1 or num_m > max_m:
            raise ValueError(
                f"El número de mapa debe estar entre 1 y {max_m} para una serie {serie['formato']}."
            )

        if ganador_id not in (serie["equipo_a_id"], serie["equipo_b_id"]):
            raise ValueError("El ganador del mapa debe ser uno de los dos equipos de la serie.")

        norm_a = _normalizar_draft_lado(db, session, draft_a, serie["equipo_a_acronimo"])
        norm_b = _normalizar_draft_lado(db, session, draft_b, serie["equipo_b_acronimo"])

        ids_a = {p["campeon_id"] for p in norm_a}
        ids_b = {p["campeon_id"] for p in norm_b}
        repetidos_mapa = ids_a.intersection(ids_b)
        if repetidos_mapa:
            nombres_rep = [p["campeon_nombre"] for p in norm_a if p["campeon_id"] in repetidos_mapa]
            raise ValueError(
                f"No pueden repetirse campeones entre ambos equipos en el mismo mapa: {', '.join(nombres_rep)}."
            )

        partidas = list(serie.get("partidas") or [])
        if serie.get("fearless_draft"):
            usados_previos: dict[ObjectId, tuple[int, str]] = {}
            for p_prev in partidas:
                if p_prev["numero_mapa"] == num_m:
                    continue
                for pick in (p_prev.get("draft_a") or []) + (p_prev.get("draft_b") or []):
                    usados_previos[pick["campeon_id"]] = (
                        p_prev["numero_mapa"],
                        pick["campeon_nombre"],
                    )
            conflictos = []
            for pick in norm_a + norm_b:
                if pick["campeon_id"] in usados_previos:
                    m_prev, c_nom = usados_previos[pick["campeon_id"]]
                    conflictos.append(f"{c_nom} (ya jugado en Mapa {m_prev})")
            if conflictos:
                raise ValueError(
                    "Regla Fearless Draft violada: en este enfrentamiento ya se utilizaron: "
                    + ", ".join(conflictos)
                    + "."
                )

        nueva_partida = {
            "numero_mapa": num_m,
            "ganador_id": ganador_id,
            "draft_a": norm_a,
            "draft_b": norm_b,
        }
        partidas = [p for p in partidas if p["numero_mapa"] != num_m]
        partidas.append(nueva_partida)
        partidas.sort(key=lambda x: x["numero_mapa"])
        serie["partidas"] = partidas

        db.torneos.update_one({"_id": torneo_id}, {"$set": {"fases": fases}}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def eliminar_partida_de_serie(
    client,
    db,
    torneo_id: ObjectId,
    nombre_fase: str,
    serie_id: str,
    numero_mapa: int,
):
    """Elimina el registro de draft de un mapa específico dentro de una serie."""

    def _op(session):
        torneo = db.torneos.find_one({"_id": torneo_id}, session=session)
        if not torneo:
            raise RecursoNoEncontradoError("El torneo seleccionado no existe.")
        fases = list(torneo.get("fases") or [])
        for f in fases:
            if f["nombre"] == nombre_fase:
                for s in f["series"]:
                    if s["serie_id"] == serie_id:
                        s["partidas"] = [
                            p for p in (s.get("partidas") or []) if p["numero_mapa"] != int(numero_mapa)
                        ]
                        break
                break
        db.torneos.update_one({"_id": torneo_id}, {"$set": {"fases": fases}}, session=session)

    try:
        ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")


def calcular_estado_fase(fase: dict, equipos_mapa: dict | None = None) -> dict:
    """
    Calcula automáticamente el estado de avance y eliminación de los equipos en una fase
    (Liga Round Robin, Swiss Stage, Fase de Grupos, Play-In, Playoffs Eliminación Directa o Doble Eliminación).
    """
    equipos_mapa = equipos_mapa or {}
    tipo = fase["tipo"]
    series = fase.get("series") or []

    # Construir directorio de equipos presentes en la fase
    stats: dict[ObjectId, dict] = {}

    def _asegurar_eq(eid: ObjectId, acr: str | None = None, nom: str | None = None):
        if eid not in stats:
            info = equipos_mapa.get(eid) or {}
            stats[eid] = {
                "equipo_id": eid,
                "acronimo": acr or info.get("acronimo", "TBD"),
                "nombre": nom or info.get("nombre", "Por definir"),
                "region": info.get("region_acronimo", ""),
                "wins": 0,
                "losses": 0,
                "mapas_f": 0,
                "mapas_c": 0,
            }

    for eid in fase.get("equipos_ids") or []:
        _asegurar_eq(eid)

    for s in series:
        _asegurar_eq(s["equipo_a_id"], s["equipo_a_acronimo"], s["equipo_a_nombre"])
        _asegurar_eq(s["equipo_b_id"], s["equipo_b_acronimo"], s["equipo_b_nombre"])
        if s.get("estado") != "finalizada" or not s.get("ganador_id"):
            continue

        ea = stats[s["equipo_a_id"]]
        eb = stats[s["equipo_b_id"]]
        ea["mapas_f"] += s["score_a"]
        ea["mapas_c"] += s["score_b"]
        eb["mapas_f"] += s["score_b"]
        eb["mapas_c"] += s["score_a"]
        if s["ganador_id"] == s["equipo_a_id"]:
            ea["wins"] += 1
            eb["losses"] += 1
        else:
            eb["wins"] += 1
            ea["losses"] += 1

    avanzan: list[dict] = []
    eliminados: list[dict] = []
    campeon: dict | None = None
    bloques_swiss = {
        "avanzan_3_0": [],
        "avanzan_3_1": [],
        "avanzan_3_2": [],
        "eliminados_0_3": [],
        "eliminados_1_3": [],
        "eliminados_2_3": [],
    }
    standings_grupos: dict[str, list[dict]] = {}
    standings_liga: list[dict] = []
    cupos_playoffs = fase.get("cupos_playoffs")

    if tipo == "Liga (Round Robin)":
        tabla = sorted(
            stats.values(),
            key=lambda x: (-x["wins"], x["losses"], -(x["mapas_f"] - x["mapas_c"]), x["acronimo"]),
        )
        corte_raw = cupos_playoffs if isinstance(cupos_playoffs, int) and cupos_playoffs >= 1 else min(6, max(1, len(tabla) // 2))
        corte = min(corte_raw, len(tabla)) if tabla else 0
        cupos_playoffs = corte if corte else cupos_playoffs
        tiene_jugadas = any(s.get("estado") == "finalizada" for s in series)
        for idx, fila in enumerate(tabla):
            fila["dif"] = fila["mapas_f"] - fila["mapas_c"]
            if tiene_jugadas:
                fila["estado_liga"] = "CLASIFICA" if idx < corte else "ELIMINADO"
                if idx < corte:
                    avanzan.append(fila)
                else:
                    eliminados.append(fila)
            else:
                fila["estado_liga"] = "EN JUEGO"
        standings_liga = tabla

    elif tipo == "Swiss Stage":
        for st_eq in sorted(stats.values(), key=lambda x: (-x["wins"], x["losses"], x["acronimo"])):
            w, l = st_eq["wins"], st_eq["losses"]
            if w >= 3:
                avanzan.append(st_eq)
                if l == 0:
                    bloques_swiss["avanzan_3_0"].append(st_eq)
                elif l == 1:
                    bloques_swiss["avanzan_3_1"].append(st_eq)
                else:
                    bloques_swiss["avanzan_3_2"].append(st_eq)
            elif l >= 3:
                eliminados.append(st_eq)
                if w == 0:
                    bloques_swiss["eliminados_0_3"].append(st_eq)
                elif w == 1:
                    bloques_swiss["eliminados_1_3"].append(st_eq)
                else:
                    bloques_swiss["eliminados_2_3"].append(st_eq)

    elif tipo == "Fase de Grupos":
        grupos_series: dict[str, list[dict]] = {}
        for s in series:
            grupos_series.setdefault(s["ronda"], []).append(s)
        if not grupos_series and stats:
            grupos_series["Grupo Único"] = []

        for g_nombre, g_series in grupos_series.items():
            g_stats: dict[ObjectId, dict] = {}
            if not g_series:
                for eid, st_eq in stats.items():
                    g_stats[eid] = {**st_eq, "wins": 0, "losses": 0, "mapas_f": 0, "mapas_c": 0}
            else:
                for s in g_series:
                    for side in ("a", "b"):
                        eid = s[f"equipo_{side}_id"]
                        if eid not in g_stats:
                            base = stats[eid]
                            g_stats[eid] = {
                                **base,
                                "wins": 0,
                                "losses": 0,
                                "mapas_f": 0,
                                "mapas_c": 0,
                            }
                    if s.get("estado") == "finalizada" and s.get("ganador_id"):
                        ga = g_stats[s["equipo_a_id"]]
                        gb = g_stats[s["equipo_b_id"]]
                        ga["mapas_f"] += s["score_a"]
                        ga["mapas_c"] += s["score_b"]
                        gb["mapas_f"] += s["score_b"]
                        gb["mapas_c"] += s["score_a"]
                        if s["ganador_id"] == s["equipo_a_id"]:
                            ga["wins"] += 1
                            gb["losses"] += 1
                        else:
                            gb["wins"] += 1
                            ga["losses"] += 1

            tabla = sorted(
                g_stats.values(),
                key=lambda x: (-x["wins"], x["losses"], -(x["mapas_f"] - x["mapas_c"]), x["acronimo"]),
            )
            cupos_cfg = fase.get("cupos_playoffs")
            if isinstance(cupos_cfg, int) and cupos_cfg > 0:
                corte = min(cupos_cfg, len(tabla))
            else:
                corte = min(2, max(1, len(tabla) // 2)) if len(tabla) >= 2 else len(tabla)
            tiene_jugadas = any(s.get("estado") == "finalizada" for s in g_series)
            for idx, fila in enumerate(tabla):
                fila["dif"] = fila["mapas_f"] - fila["mapas_c"]
                if tiene_jugadas:
                    fila["estado_grupo"] = "AVANZA" if idx < corte else "ELIMINADO"
                    if idx < corte:
                        avanzan.append(fila)
                    else:
                        eliminados.append(fila)
                else:
                    fila["estado_grupo"] = "EN JUEGO"
            standings_grupos[g_nombre] = tabla

    elif tipo == "Play-In":
        tiene_playin_final = any(
            s["ronda"] == "Play-In Final" and s.get("estado") == "finalizada" and s.get("ganador_id")
            for s in series
        )
        for s in series:
            if s.get("estado") != "finalizada" or not s.get("ganador_id"):
                continue
            perdedor_id = s["equipo_b_id"] if s["ganador_id"] == s["equipo_a_id"] else s["equipo_a_id"]
            if tiene_playin_final:
                if s["ronda"] == "Play-In Final":
                    gan = stats[s["ganador_id"]]
                    if gan not in avanzan:
                        avanzan.append(gan)
                    perd = stats[perdedor_id]
                    if perd not in eliminados:
                        eliminados.append(perd)
                elif s["ronda"] in ("Lower R1", "Lower Final"):
                    perd = stats[perdedor_id]
                    if perd not in eliminados:
                        eliminados.append(perd)
            else:
                if s["ronda"] in ("Upper Final", "Lower Final"):
                    gan = stats[s["ganador_id"]]
                    if gan not in avanzan:
                        avanzan.append(gan)
                if s["ronda"] in ("Lower R1", "Lower Final"):
                    perd = stats[perdedor_id]
                    if perd not in eliminados:
                        eliminados.append(perd)

    elif tipo == "Playoffs (Eliminación Directa)":
        for s in series:
            if s.get("estado") != "finalizada" or not s.get("ganador_id"):
                continue
            perdedor_id = s["equipo_b_id"] if s["ganador_id"] == s["equipo_a_id"] else s["equipo_a_id"]
            perd = stats[perdedor_id]
            if perd not in eliminados:
                eliminados.append(perd)
            if s["ronda"] == "Gran Final":
                campeon = stats[s["ganador_id"]]
                avanzan = [campeon]

    elif tipo == "Playoffs (Doble Eliminación)":
        for s in series:
            if s.get("estado") != "finalizada" or not s.get("ganador_id"):
                continue
            perdedor_id = s["equipo_b_id"] if s["ganador_id"] == s["equipo_a_id"] else s["equipo_a_id"]
            if s["ronda"].startswith("Lower") or s["ronda"] == "Gran Final":
                perd = stats[perdedor_id]
                if perd not in eliminados:
                    eliminados.append(perd)
            if s["ronda"] == "Gran Final":
                campeon = stats[s["ganador_id"]]
                avanzan = [campeon]

    return {
        "stats": stats,
        "avanzan": avanzan,
        "eliminados": eliminados,
        "campeon": campeon,
        "bloques_swiss": bloques_swiss,
        "standings_grupos": standings_grupos,
        "standings_liga": standings_liga,
        "cupos_playoffs": cupos_playoffs,
    }


def eliminar_torneo(client, db, torneo_id: ObjectId) -> int:
    """Elimina un torneo verificando que no deje Playoffs huérfanos."""

    def _op(session):
        dependientes = db.torneos.count_documents(
            {"torneo_base_id": torneo_id}, session=session
        )
        if dependientes > 0:
            raise ValueError(
                "No se puede eliminar esta Fase regular porque tiene Playoffs asociados. "
                "Elimina primero los Playoffs."
            )
        res = db.torneos.delete_one({"_id": torneo_id}, session=session)
        return res.deleted_count

    try:
        return ejecutar_en_transaccion(client, _op)
    except Exception as e:
        traducir_error_mongo(e, entidad="torneo")
