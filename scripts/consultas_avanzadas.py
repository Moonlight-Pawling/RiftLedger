"""
Script de demostración y evaluación de consultas complejas (Aggregation Framework)
para el proyecto RiftLedger — Gestor de Torneos y Analítica de LoL Esports.

Ejecuta los 10 pipelines analíticos de src/analitica_service.py cubriendo las 6 colecciones
contra MongoDB, muestra resultados tabulados y reporta métricas reales del planificador
mediante explain(verbosity='executionStats').

Uso:
    make analitica
    # o manualmente:
    MONGO_URI="..." DB_NAME="rift_ledger_db" .venv/bin/python scripts/consultas_avanzadas.py
"""

import argparse
import json
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
import pandas as pd
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from analitica_service import (
    analisis_formatos_y_series,
    dominancia_regional,
    estadisticas_jugadores_y_nacionalidades,
    explicar_pipeline,
    impacto_fearless_draft,
    meta_campeones_y_drafts,
    meta_objetos_y_builds,
    perfil_y_palmares_jugadores,
    ranking_equipos_premios_y_titulos,
    rendimiento_equipos_en_series,
    vista_integrada_temporada_local,
)

load_dotenv(ROOT_DIR / ".env")


def _imprimir_seccion(titulo: str, meta: dict, db):
    stats = explicar_pipeline(db, meta["coleccion"], meta["pipeline"])
    print("\n" + "=" * 78)
    print(f"  {titulo}")
    print(
        f"  [explain] coleccion={stats['coleccion']} | etapas={stats['etapas']} | "
        f"acceso={stats['estrategia_acceso']} | docs={stats['docs_examinados']} | "
        f"claves={stats['claves_examinadas']} | tiempo={stats['tiempo_ms']} ms"
    )
    print("=" * 78)
    return stats


def _imprimir_tabla(filas: list[dict]):
    if not filas:
        print("  (Sin registros)")
        return
    df = pd.DataFrame(filas)
    print(df.to_string(index=False))


def ejecutar_suite(mongo_uri: str, db_name: str, exportar_json: str | None = None):
    with MongoClient(mongo_uri, directConnection=True, serverSelectionTimeoutMS=8000) as client:
        db = client[db_name]
        reporte = {"base_de_datos": db_name, "consultas": []}

        # 1. Ranking global + regional con $setWindowFields
        q1 = ranking_equipos_premios_y_titulos(db, alcance="Todos", limite=10, incluir_meta=True)
        s1 = _imprimir_seccion(
            "1. TOP 10 EQUIPOS POR PREMIOS Y TÍTULOS ($unwind + $group + $lookup + $setWindowFields)",
            q1,
            db,
        )
        _imprimir_tabla(q1["datos"])
        reporte["consultas"].append({"nombre": "ranking_equipos_premios_y_titulos", "explain": s1, "resultados": q1["datos"]})

        # 2. Rendimiento en series y mapas (doble $unwind + $setWindowFields)
        q2 = rendimiento_equipos_en_series(db, alcance="Todos", formato="Todos", min_series=3, limite=10, incluir_meta=True)
        s2 = _imprimir_seccion(
            "2. RENDIMIENTO REAL EN SERIES Y MAPAS (doble $unwind + proyección simétrica + $denseRank)",
            q2,
            db,
        )
        _imprimir_tabla(q2["datos"])
        reporte["consultas"].append({"nombre": "rendimiento_equipos_en_series", "explain": s2, "resultados": q2["datos"]})

        # 3. Dominancia regional ($lookup correlacionado + $facet)
        q3 = dominancia_regional(db, incluir_meta=True)
        s3 = _imprimir_seccion(
            "3. DOMINANCIA REGIONAL: INTERNACIONAL VS. LOCAL ($lookup correlacionado + $facet)",
            q3,
            db,
        )
        _imprimir_tabla(q3["datos"])
        reporte["consultas"].append({"nombre": "dominancia_regional", "explain": s3, "resultados": q3["datos"]})

        # 4. Demografía de jugadores ($facet + $dateDiff + imports)
        q4 = estadisticas_jugadores_y_nacionalidades(db, incluir_meta=True)
        s4 = _imprimir_seccion(
            "4. ESTADÍSTICAS DE JUGADORES, NACIONALIDADES E IMPORTS ($facet + $dateDiff)",
            q4,
            db,
        )
        print("-- Resumen general:")
        _imprimir_tabla(q4["datos"]["resumen_general"])
        print("\n-- Por rol:")
        _imprimir_tabla(q4["datos"]["por_rol"])
        print("\n-- Top países de nacimiento:")
        _imprimir_tabla(q4["datos"]["por_pais_nacimiento"][:8])
        reporte["consultas"].append({"nombre": "estadisticas_jugadores_y_nacionalidades", "explain": s4, "resultados": q4["datos"]})

        # 5. Perfil y palmarés de jugadores cruzando las 4 colecciones
        q5 = perfil_y_palmares_jugadores(db, limite=12, incluir_meta=True)
        s5 = _imprimir_seccion(
            "5. PALMARÉS DE JUGADORES ACTIVOS (cruce de 4 colecciones: jugadores→equipos→regiones→torneos)",
            q5,
            db,
        )
        _imprimir_tabla(q5["datos"])
        reporte["consultas"].append({"nombre": "perfil_y_palmares_jugadores", "explain": s5, "resultados": q5["datos"]})

        # 6. Formatos Bo1/Bo3/Bo5, Fearless Draft y Silver Scrapes (3-2)
        q6 = analisis_formatos_y_series(db, incluir_meta=True)
        s6 = _imprimir_seccion(
            "6. ANÁLISIS DE FORMATOS (Bo1/Bo3/Bo5), BARRIDAS Y SILVER SCRAPES (3-2)",
            q6,
            db,
        )
        print("-- Resumen por formato:")
        _imprimir_tabla(q6["datos"]["por_formato"])
        print("\n-- Series Silver Scrapes (Bo5 que llegaron al 5° mapa):")
        _imprimir_tabla(q6["datos"]["silver_scrapes"])
        reporte["consultas"].append({"nombre": "analisis_formatos_y_series", "explain": s6, "resultados": q6["datos"]})

        # 7. Auto-join Fase regular + Playoffs por torneo_base_id
        q7 = vista_integrada_temporada_local(db, region_acronimo="Todas", incluir_meta=True)
        s7 = _imprimir_seccion(
            "7. VISTA INTEGRADA DE SPLITS LOCALES: FASE REGULAR + PLAYOFFS (auto-$lookup)",
            q7,
            db,
        )
        _imprimir_tabla(
            [
                {k: v for k, v in fila.items() if k not in ("inicio_regular", "fin_playoffs")}
                for fila in q7["datos"]
            ]
        )
        reporte["consultas"].append({"nombre": "vista_integrada_temporada_local", "explain": s7, "resultados": q7["datos"]})

        # 8. Meta de campeones y drafts 5v5 (triple $unwind + $lookup campeones + $facet)
        q8 = meta_campeones_y_drafts(db, limite=15, incluir_meta=True)
        s8 = _imprimir_seccion(
            "8. META DE CAMPEONES Y DRAFTS 5v5 ($unwind partidas + $lookup campeones + $facet)",
            q8,
            db,
        )
        print("-- Top 15 campeones más pickeados:")
        _imprimir_tabla(
            [
                {k: v for k, v in fila.items() if k not in ("miniatura_url", "posiciones")}
                for fila in q8["datos"]["top_campeones"]
            ]
        )
        print("\n-- Distribución y winrate por clase:")
        _imprimir_tabla(q8["datos"]["por_clase"])
        print("\n-- Diversidad de campeones por posición:")
        _imprimir_tabla(q8["datos"]["por_posicion"])
        reporte["consultas"].append({"nombre": "meta_campeones_y_drafts", "explain": s8, "resultados": q8["datos"]})

        # 9. Impacto real de Fearless Draft ($reduce + $setUnion por serie)
        q9 = impacto_fearless_draft(db, incluir_meta=True)
        s9 = _imprimir_seccion(
            "9. IMPACTO DE FEARLESS DRAFT EN DIVERSIDAD DE CAMPEONES ($reduce + $setUnion)",
            q9,
            db,
        )
        _imprimir_tabla(q9["datos"])
        reporte["consultas"].append({"nombre": "impacto_fearless_draft", "explain": s9, "resultados": q9["datos"]})

        # 10. Meta de objetos y baratijas en builds 5v5 ($unwind + $lookup objetos + $facet)
        q10 = meta_objetos_y_builds(db, limite=15, incluir_meta=True)
        s10 = _imprimir_seccion(
            "10. META DE OBJETOS Y BARATIJAS EN BUILDS 5v5 ($unwind + $lookup objetos + $facet)",
            q10,
            db,
        )
        print("-- Top 15 objetos más equipados:")
        _imprimir_tabla(
            [
                {k: v for k, v in fila.items() if k != "miniatura_url"}
                for fila in q10["datos"]["top_objetos"]
            ]
        )
        print("\n-- Distribución y winrate de baratijas:")
        _imprimir_tabla(
            [
                {k: v for k, v in fila.items() if k not in ("miniatura_url", "posiciones")}
                for fila in q10["datos"]["baratijas"]
            ]
        )
        print("\n-- Equipamiento por categoría:")
        _imprimir_tabla(q10["datos"]["por_categoria"])
        reporte["consultas"].append({"nombre": "meta_objetos_y_builds", "explain": s10, "resultados": q10["datos"]})

        if exportar_json:
            ruta = Path(exportar_json)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(
                json.dumps(reporte, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
            print(f"\n[OK] Reporte de consultas y métricas exportado a: {ruta}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Suite de consultas complejas en MongoDB")
    parser.add_argument(
        "--export",
        default=None,
        help="Ruta opcional para exportar resultados y métricas explain en JSON",
    )
    args = parser.parse_args()

    uri = os.getenv("MONGO_URI", "mongodb://root:RootRiftLedger2026@localhost:27017/?authSource=admin")
    db_name = os.getenv("DB_NAME", "rift_ledger_db")
    ejecutar_suite(uri, db_name, exportar_json=args.export)
