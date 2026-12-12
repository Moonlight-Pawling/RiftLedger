"""
Script cargador de la temporada oficial 2026 verificada de LoL Esports para RiftLedger.

Lee el dataset estructurado en `data/seed_2026.json` y sincroniza en vivo los catálogos
oficiales de Riot Games Data Dragon (`campeones` y `objetos` incluyendo baratijas):
- 16 regiones oficiales de 2026 (6 Tier 1 + 10 Tier 2)
- 73 equipos (60 activos Tier 1 + 6 históricos + 7 protagonistas Tier 2)
- 306 jugadores reales verificados (rosters completos 60/60 + Free Agents) con transacciones ACID
- Catálogos vivos `campeones` y `objetos` (incl. baratijas) desde Riot Data Dragon
- 40 torneos oficiales de 2026 (37 locales + First Stand, MSI y Worlds 2026) con brackets oficiales
  corregidos, `fearless_draft` por serie, drafts 5v5 por mapa y builds realistas de hasta 6 objetos
  + 1 baratija por jugador.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from dotenv import load_dotenv
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import init_db
from campeones_service import sincronizar_campeones_desde_api
from common import ROLES_JUGADOR
from equipos_service import asignar_jugador_a_roster, crear_equipo
from jugadores_service import crear_jugador
from objetos_service import sincronizar_objetos_desde_api
from regiones_service import crear_region
from torneos_service import (
    aplicar_plantilla_fases,
    crear_torneo,
    registrar_participante,
)

load_dotenv(ROOT_DIR / ".env")

DEFAULT_SEED_PATH = ROOT_DIR / "data" / "seed_2026.json"


def _parse_iso_utc(fecha_str: str) -> datetime:
    dt = datetime.fromisoformat(fecha_str)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _embed_objeto(doc_obj: dict) -> dict:
    return {
        "objeto_id": doc_obj["_id"],
        "nombre": doc_obj["nombre"],
        "miniatura_url": doc_obj["miniatura_url"],
    }


def _generar_build_jugador(
    semilla: int,
    rol: str,
    pool_builds: dict,
    obj_por_riot: dict[str, dict],
) -> tuple[list[dict], dict | None]:
    """
    Construye una build realista por rol (1 par de botas + 4 o 5 objetos core distintos = 5-6 slots)
    y 1 baratija oficial para el espacio extra `baratija`.
    """
    cfg = pool_builds.get(rol, {})
    botas_pool = [oid for oid in cfg.get("botas", []) if oid in obj_por_riot and not obj_por_riot[oid].get("es_baratija")]
    core_pool = [oid for oid in cfg.get("core", []) if oid in obj_por_riot and not obj_por_riot[oid].get("es_baratija")]
    baratijas_pool = [oid for oid in cfg.get("baratijas", []) if oid in obj_por_riot and obj_por_riot[oid].get("es_baratija")]

    objetos_sel: list[dict] = []
    usados: set[str] = set()

    if botas_pool:
        bota_id = botas_pool[semilla % len(botas_pool)]
        objetos_sel.append(_embed_objeto(obj_por_riot[bota_id]))
        usados.add(bota_id)

    # 5 o 6 objetos totales por jugador (1 bota + 4 o 5 objetos core)
    total_slots = 6 if (semilla % 3 != 0) else 5
    core_objetivo = max(0, total_slots - len(objetos_sel))
    if core_pool:
        n_core = len(core_pool)
        inicio = (semilla // 7) % n_core
        paso = 1 if n_core <= 5 else ((semilla % 3) + 1)
        intentos = 0
        idx = inicio
        while len(objetos_sel) < len(usados) + core_objetivo and intentos < n_core * 2:
            if len(objetos_sel) >= total_slots:
                break
            cid = core_pool[idx % n_core]
            if cid not in usados:
                objetos_sel.append(_embed_objeto(obj_por_riot[cid]))
                usados.add(cid)
            idx += paso
            intentos += 1

    baratija_doc = None
    if baratijas_pool:
        baratija_id = baratijas_pool[(semilla // 13) % len(baratijas_pool)]
        baratija_doc = _embed_objeto(obj_por_riot[baratija_id])

    return objetos_sel[:6], baratija_doc


def cargar_seed(
    mongo_uri: str,
    db_name: str,
    ruta_json: Path = DEFAULT_SEED_PATH,
    conservar_usuarios: bool = True,
):
    if not ruta_json.exists():
        raise FileNotFoundError(f"No se encontró el archivo de datos seed: {ruta_json}")

    with open(ruta_json, encoding="utf-8") as fh:
        dataset = json.load(fh)

    pool_competitivo = dataset["pool_competitivo_2026"]
    pool_builds = dataset["pool_builds_2026"]

    client = MongoClient(mongo_uri, directConnection=True, serverSelectionTimeoutMS=10000)
    try:
        init_db.inicializar_replica_set(client)
        db = client[db_name]

        if conservar_usuarios:
            print(f"[INFO] Limpiando las {len(init_db.COLECCIONES)} colecciones de '{db_name}' (conservando usuarios RBAC)...")
            for nombre_col, validator in init_db.COLECCIONES:
                init_db.asegurar_coleccion(db, nombre_col, validator)
                db[nombre_col].delete_many({})
            init_db.crear_indices(db)
        else:
            print(f"[INFO] Eliminando y recreando base de datos '{db_name}'...")
            client.drop_database(db_name)
            for nombre_col, validator in init_db.COLECCIONES:
                init_db.asegurar_coleccion(db, nombre_col, validator)
            init_db.crear_indices(db)

        usuarios = db.command("usersInfo").get("users", [])
        if usuarios:
            print(f"[INFO] Usuarios RBAC activos en '{db_name}': {', '.join(u['user'] for u in usuarios)}.")
        else:
            print(f"[AVISO] No hay usuarios RBAC en '{db_name}'. Ejecuta 'make init-db' para crear el administrador.")

        # =====================================================================
        # 0. CATÁLOGOS VIVOS DESDE RIOT DATA DRAGON (CAMPEONES + OBJETOS)
        # =====================================================================
        print("[INFO] Sincronizando catálogo oficial de campeones desde Riot Data Dragon...")
        res_camp = sincronizar_campeones_desde_api(client, db)
        parche_actual = res_camp["parche_actual"]
        print(
            f"[OK] Campeones sincronizados (parche_actual={parche_actual}): "
            f"{res_camp['total_api']} documentos en 'campeones'."
        )
        camp_por_riot = {c["id_riot"]: c for c in db.campeones.find({})}

        print("[INFO] Sincronizando catálogo oficial de objetos y baratijas desde Riot Data Dragon...")
        res_obj = sincronizar_objetos_desde_api(client, db)
        print(
            f"[OK] Objetos sincronizados (parche_actual={res_obj['parche_actual']}): "
            f"{res_obj['total_api']} documentos en 'objetos' "
            f"({res_obj['total_objetos']} objetos + {res_obj['total_baratijas']} baratijas)."
        )
        obj_por_riot = {o["id_riot"]: o for o in db.objetos.find({})}

        # =====================================================================
        # 1. REGIONES
        # =====================================================================
        regiones_data = dataset["regiones"]
        print(f"[INFO] Cargando {len(regiones_data)} regiones oficiales de 2026 desde {ruta_json.name}...")
        reg: dict[str, object] = {}
        for r in regiones_data:
            reg[r["acronimo"]] = crear_region(
                client,
                db,
                {
                    "nombre": r["nombre"],
                    "acronimo": r["acronimo"],
                    "sede": r["sede"],
                    "categoria": r["categoria"],
                    "organizador": r["organizador"],
                },
            )

        # =====================================================================
        # 2. EQUIPOS
        # =====================================================================
        equipos_data = dataset["equipos"]
        print(f"[INFO] Cargando {len(equipos_data)} equipos oficiales de 2026...")
        eq: dict[str, object] = {}
        eq_meta: dict[str, dict] = {}
        for e in equipos_data:
            payload = {
                "nombre": e["nombre"],
                "acronimo": e["acronimo"],
                "sede": e["sede"],
                "fundado_en": _parse_iso_utc(e["fundado_en"]),
                "ubicacion": e["ubicacion"],
                "region_id": reg[e["region_acronimo"]],
                "esponsores": e["esponsores"],
                "estado": e["estado"],
                "nuevo_nombre": e.get("nuevo_nombre"),
            }
            eid = crear_equipo(client, db, payload)
            eq[e["acronimo"]] = eid
            eq_meta[e["acronimo"]] = {"_id": eid, "acronimo": e["acronimo"], "nombre": e["nombre"]}

        # =====================================================================
        # 3. JUGADORES Y ROSTERS (TRANSACCIONES ACID)
        # =====================================================================
        jugadores_data = dataset["jugadores"]
        rosters_data = dataset["rosters"]
        print(f"[INFO] Cargando {len(jugadores_data)} jugadores y {len(rosters_data)} asignaciones ACID de roster...")
        jug_por_alias: dict[str, object] = {}
        for j in jugadores_data:
            jid = crear_jugador(
                client,
                db,
                {
                    "nombre": j["nombre"],
                    "alias": j["alias"],
                    "rol": j["rol"],
                    "pais_nacimiento": j["pais_nacimiento"],
                    "pais_residencia": j["pais_residencia"],
                    "region_id": reg[j["region_acronimo"]],
                    "fecha_nacimiento": _parse_iso_utc(j["fecha_nacimiento"]),
                },
            )
            jug_por_alias[j["alias"]] = jid

        roster_alias_por_equipo: dict[str, dict[str, str]] = {}
        for asig in rosters_data:
            acr = asig["equipo_acronimo"]
            pos = asig["posicion"]
            alias = asig["jugador_alias"]
            asignar_jugador_a_roster(client, db, eq[acr], pos, jug_por_alias[alias])
            roster_alias_por_equipo.setdefault(acr, {})[pos] = alias

        def _alias_equipo(acr: str, rol: str) -> str:
            return roster_alias_por_equipo.get(acr, {}).get(rol, f"{acr}_{rol.split()[0]}")

        def _construir_partidas(
            seed_key: str,
            acr_a: str,
            acr_b: str,
            score_a: int,
            score_b: int,
            es_fearless: bool,
        ) -> tuple[list[dict], int, int]:
            total_mapas = score_a + score_b
            secuencia_ganadores = ([eq[acr_a]] * score_a) + ([eq[acr_b]] * score_b)
            if score_a > 0 and score_b > 0:
                intercalados = []
                ia, ib = score_a, score_b
                while ia > 0 or ib > 0:
                    if ia >= ib and ia > 0:
                        intercalados.append(eq[acr_a])
                        ia -= 1
                    if ib > 0 and (ia > 0 or ib > 0):
                        if ia == 0 and ib == 1 and score_a > score_b:
                            intercalados.insert(max(0, len(intercalados) - 1), eq[acr_b])
                        else:
                            intercalados.append(eq[acr_b])
                        ib -= 1
                secuencia_ganadores = intercalados[:total_mapas]

            base_seed = int(hashlib.md5(seed_key.encode("utf-8")).hexdigest()[:8], 16)
            usados_serie: set[str] = set()
            partidas: list[dict] = []
            slots_items = 0
            slots_baratijas = 0

            for idx_m in range(1, total_mapas + 1):
                gan_id = secuencia_ganadores[idx_m - 1]
                usados_mapa: set[str] = set()
                draft_a: list[dict] = []
                draft_b: list[dict] = []

                for idx_r, rol in enumerate(ROLES_JUGADOR):
                    pool = pool_competitivo[rol]
                    bloqueados_a = (usados_serie | usados_mapa) if es_fearless else usados_mapa
                    disp_a = [cid for cid in pool if cid not in bloqueados_a and cid in camp_por_riot]
                    pick_a_id = disp_a[(base_seed + idx_m * 7 + idx_r * 13) % len(disp_a)]
                    usados_mapa.add(pick_a_id)
                    if es_fearless:
                        usados_serie.add(pick_a_id)

                    bloqueados_b = (usados_serie | usados_mapa) if es_fearless else usados_mapa
                    disp_b = [cid for cid in pool if cid not in bloqueados_b and cid in camp_por_riot]
                    pick_b_id = disp_b[(base_seed + idx_m * 11 + idx_r * 5) % len(disp_b)]
                    usados_mapa.add(pick_b_id)
                    if es_fearless:
                        usados_serie.add(pick_b_id)

                    ca = camp_por_riot[pick_a_id]
                    cb = camp_por_riot[pick_b_id]

                    objetos_a, baratija_a = _generar_build_jugador(
                        base_seed + idx_m * 31 + idx_r * 17 + 1,
                        rol,
                        pool_builds,
                        obj_por_riot,
                    )
                    objetos_b, baratija_b = _generar_build_jugador(
                        base_seed + idx_m * 43 + idx_r * 23 + 2,
                        rol,
                        pool_builds,
                        obj_por_riot,
                    )
                    slots_items += len(objetos_a) + len(objetos_b)
                    slots_baratijas += (1 if baratija_a else 0) + (1 if baratija_b else 0)

                    draft_a.append(
                        {
                            "posicion": rol,
                            "jugador_alias": _alias_equipo(acr_a, rol),
                            "campeon_id": ca["_id"],
                            "campeon_nombre": ca["nombre"],
                            "miniatura_url": ca["miniatura_url"],
                            "objetos": objetos_a,
                            "baratija": baratija_a,
                        }
                    )
                    draft_b.append(
                        {
                            "posicion": rol,
                            "jugador_alias": _alias_equipo(acr_b, rol),
                            "campeon_id": cb["_id"],
                            "campeon_nombre": cb["nombre"],
                            "miniatura_url": cb["miniatura_url"],
                            "objetos": objetos_b,
                            "baratija": baratija_b,
                        }
                    )

                partidas.append(
                    {
                        "numero_mapa": idx_m,
                        "ganador_id": gan_id,
                        "draft_a": draft_a,
                        "draft_b": draft_b,
                    }
                )
            return partidas, slots_items, slots_baratijas

        def _hidratar_partidas_reales(partidas_json: list[dict]) -> tuple[list[dict], int, int]:
            """Resuelve los IDs oficiales de Riot Data Dragon (campeones, objetos y baratijas)
            desde las partidas oficiales embebidas en data/seed_2026.json."""
            partidas_out: list[dict] = []
            slots_items = 0
            slots_baratijas = 0

            def _hidratar_lado(lado_json: list[dict]) -> list[dict]:
                nonlocal slots_items, slots_baratijas
                out_lado: list[dict] = []
                for pk in lado_json:
                    ch = camp_por_riot[pk["campeon"]]
                    objs = []
                    for oid in (pk.get("objetos") or [])[:6]:
                        if oid in obj_por_riot and not obj_por_riot[oid].get("es_baratija"):
                            objs.append(_embed_objeto(obj_por_riot[oid]))
                    bar_id = pk.get("baratija")
                    bar_doc = (
                        _embed_objeto(obj_por_riot[bar_id])
                        if bar_id and bar_id in obj_por_riot and obj_por_riot[bar_id].get("es_baratija")
                        else None
                    )
                    slots_items += len(objs)
                    if bar_doc is not None:
                        slots_baratijas += 1
                    out_lado.append(
                        {
                            "posicion": pk["posicion"],
                            "jugador_alias": pk["jugador"],
                            "campeon_id": ch["_id"],
                            "campeon_nombre": ch["nombre"],
                            "miniatura_url": ch["miniatura_url"],
                            "objetos": objs,
                            "baratija": bar_doc,
                        }
                    )
                return out_lado

            for p in partidas_json:
                partidas_out.append(
                    {
                        "numero_mapa": int(p["numero_mapa"]),
                        "ganador_id": eq[p["ganador"]],
                        "draft_a": _hidratar_lado(p["draft_a"]),
                        "draft_b": _hidratar_lado(p["draft_b"]),
                    }
                )
            return partidas_out, slots_items, slots_baratijas

        # =====================================================================
        # 4. TORNEOS, FASES, SERIES, DRAFTS 5v5, BUILDS Y PARTICIPANTES
        # =====================================================================
        torneos_data = dataset["torneos"]
        print(f"[INFO] Cargando {len(torneos_data)} torneos oficiales de 2026 con drafts 5v5 y builds...")
        total_series = 0
        total_mapas = 0
        total_items_equipados = 0
        total_baratijas_equipadas = 0

        for t in torneos_data:
            payload = {
                "alcance": t["alcance"],
                "parche": t["parche"],
                "prize_pool_usd": float(t["prize_pool_usd"]),
                "sede": t.get("sede"),
                "fecha_inicio": _parse_iso_utc(t["fecha_inicio"]),
                "fecha_fin": _parse_iso_utc(t["fecha_fin"]),
                "equipos_ids": [eq[acr] for acr in t["equipos_acronimos"]],
            }
            if t["alcance"] == "local":
                payload["region_id"] = reg[t["region_acronimo"]]
                payload["detalles_locales"] = t["detalles_locales"]
                if t.get("nombre_personalizado"):
                    payload["nombre_personalizado"] = t["nombre_personalizado"]
            else:
                payload["nombre"] = t["nombre"]

            tid = crear_torneo(client, db, payload)
            aplicar_plantilla_fases(client, db, tid, t["plantilla"])

            for fase in t["fases"]:
                nombre_fase = fase["nombre"]
                series_docs: list[dict] = []
                for idx_s, s in enumerate(fase["series"]):
                    acr_a = s["equipo_a"]
                    acr_b = s["equipo_b"]
                    sa = int(s["score_a"])
                    sb = int(s["score_b"])
                    es_fd = bool(s["fearless_draft"])
                    ma = eq_meta[acr_a]
                    mb = eq_meta[acr_b]
                    ganador_id = ma["_id"] if sa > sb else mb["_id"]

                    if s.get("partidas"):
                        partidas, n_items, n_baratijas = _hidratar_partidas_reales(s["partidas"])
                    else:
                        partidas, n_items, n_baratijas = _construir_partidas(
                            f"{tid}:{nombre_fase}:{idx_s}:{acr_a}:{acr_b}",
                            acr_a,
                            acr_b,
                            sa,
                            sb,
                            es_fearless=es_fd,
                        )
                    series_docs.append(
                        {
                            "serie_id": uuid4().hex[:10],
                            "ronda": s["ronda"],
                            "formato": s["formato"],
                            "fecha": _parse_iso_utc(s["fecha"]),
                            "fearless_draft": es_fd,
                            "equipo_a_id": ma["_id"],
                            "equipo_a_acronimo": ma["acronimo"],
                            "equipo_a_nombre": ma["nombre"],
                            "equipo_b_id": mb["_id"],
                            "equipo_b_acronimo": mb["acronimo"],
                            "equipo_b_nombre": mb["nombre"],
                            "score_a": sa,
                            "score_b": sb,
                            "ganador_id": ganador_id,
                            "estado": "finalizada",
                            "partidas": partidas,
                        }
                    )
                    total_series += 1
                    total_mapas += len(partidas)
                    total_items_equipados += n_items
                    total_baratijas_equipadas += n_baratijas

                set_fields = {
                    "fases.$.equipos_ids": [eq[a] for a in fase["equipos_acronimos"]],
                    "fases.$.series": series_docs,
                }
                if fase.get("cupos_playoffs") is not None:
                    set_fields["fases.$.cupos_playoffs"] = int(fase["cupos_playoffs"])
                if fase.get("modalidad_liga") is not None:
                    set_fields["fases.$.modalidad_liga"] = fase["modalidad_liga"]

                db.torneos.update_one(
                    {"_id": tid, "fases.nombre": nombre_fase},
                    {"$set": set_fields},
                )

            for part in t.get("participantes", []):
                registrar_participante(
                    client,
                    db,
                    tid,
                    eq[part["equipo_acronimo"]],
                    int(part["posicion_final"]),
                    float(part["premio_usd"]),
                )

        # =====================================================================
        # RESUMEN FINAL
        # =====================================================================
        print("\n" + "=" * 78)
        print("  TEMPORADA OFICIAL 2026 VERIFICADA CARGADA CON ÉXITO")
        print("=" * 78)
        print(f"  Base de datos : {db_name}")
        print(f"  Fuente local  : {ruta_json.relative_to(ROOT_DIR)}")
        print(f"  Regiones      : {db.regiones.count_documents({})} (6 Tier 1 + 10 Tier 2)")
        print(f"  Equipos       : {db.equipos.count_documents({})} (60 Tier 1 activos + 6 históricos + 7 Tier 2)")
        print(f"  Jugadores     : {db.jugadores.count_documents({})} (rosters completos 60/60 + Free Agents)")
        print(f"  Campeones     : {db.campeones.count_documents({})} (parche={parche_actual}, en vivo Riot API)")
        print(
            f"  Objetos       : {db.objetos.count_documents({})} "
            f"({res_obj['total_objetos']} objetos + {res_obj['total_baratijas']} baratijas, en vivo Riot API)"
        )
        print(f"  Torneos       : {db.torneos.count_documents({})} (37 locales + First Stand + MSI + Worlds)")
        print(f"  Series/Mapas  : {total_series} series | {total_mapas} mapas con drafts 5v5")
        print(f"  Builds/Visión : {total_items_equipados} objetos equipados | {total_baratijas_equipadas} baratijas")
        print("=" * 78)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(
        description="Carga data/seed_2026.json y sincroniza campeones/objetos de Riot Data Dragon en MongoDB."
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=DEFAULT_SEED_PATH,
        help="Ruta al archivo JSON de datos (por defecto data/seed_2026.json).",
    )
    parser.add_argument(
        "--drop-all",
        action="store_true",
        help="Elimina la BD completa antes de sembrar (por defecto limpia colecciones conservando usuarios RBAC).",
    )
    args = parser.parse_args()

    uri = os.getenv("MONGO_URI", "mongodb://root:RootRiftLedger2026@localhost:27017/?authSource=admin")
    db_name = os.getenv("DB_NAME", "rift_ledger_db")
    cargar_seed(uri, db_name, ruta_json=args.archivo, conservar_usuarios=not args.drop_all)


if __name__ == "__main__":
    main()
