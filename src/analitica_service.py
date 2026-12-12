"""
Servicio de analítica y consultas complejas en MongoDB (Aggregation Framework).

Incluye pipelines avanzados con $lookup, $unwind, $group, $facet, $setWindowFields,
$dateDiff y métricas de ejecución (explain) para demostrar consultas complejas
y optimización NoSQL en el proyecto de Bases de Datos Avanzadas.
"""

from datetime import datetime, timezone


def _envolver_resultado(coleccion: str, pipeline: list[dict], datos):
    """Devuelve los datos junto con la colección y el pipeline ejecutado para inspección/auditoría."""
    return {
        "coleccion": coleccion,
        "pipeline": pipeline,
        "datos": datos,
    }


def ranking_equipos_premios_y_titulos(
    db, alcance: str = "Todos", limite: int = 15, incluir_meta: bool = False
):
    """
    Ranking de equipos por premios acumulados (USD), títulos (1° lugar) y podios (Top 3),
    utilizando $unwind, $group, $lookup y funciones de ventana ($setWindowFields) para
    calcular tanto el ranking global como el ranking dentro de su propia región.
    """
    pipeline = []
    if alcance in ("local", "internacional"):
        pipeline.append({"$match": {"alcance": alcance}})

    pipeline.extend(
        [
            {"$unwind": "$participantes"},
            {
                "$group": {
                    "_id": "$participantes.equipo_id",
                    "equipo_nombre": {"$last": "$participantes.equipo_nombre"},
                    "equipo_acronimo": {"$last": "$participantes.equipo_acronimo"},
                    "torneos_jugados": {"$sum": 1},
                    "titulos": {
                        "$sum": {
                            "$cond": [{"$eq": ["$participantes.posicion_final", 1]}, 1, 0]
                        }
                    },
                    "titulos_internacionales": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$and": [
                                        {"$eq": ["$alcance", "internacional"]},
                                        {"$eq": ["$participantes.posicion_final", 1]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                    "podios_top3": {
                        "$sum": {
                            "$cond": [{"$lte": ["$participantes.posicion_final", 3]}, 1, 0]
                        }
                    },
                    "mejor_posicion": {"$min": "$participantes.posicion_final"},
                    "premios_totales_usd": {"$sum": "$participantes.premio_usd"},
                }
            },
            {
                "$lookup": {
                    "from": "equipos",
                    "localField": "_id",
                    "foreignField": "_id",
                    "as": "_eq",
                }
            },
            {"$unwind": {"path": "$_eq", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "regiones",
                    "localField": "_eq.region_id",
                    "foreignField": "_id",
                    "as": "_reg",
                }
            },
            {"$unwind": {"path": "$_reg", "preserveNullAndEmptyArrays": True}},
            {
                "$addFields": {
                    "region": {"$ifNull": ["$_reg.acronimo", "N/A"]},
                    "premios_totales_usd": {"$round": ["$premios_totales_usd", 2]},
                }
            },
            {
                "$setWindowFields": {
                    "sortBy": {"premios_totales_usd": -1},
                    "output": {"ranking_global": {"$rank": {}}},
                }
            },
            {
                "$setWindowFields": {
                    "partitionBy": "$region",
                    "sortBy": {"premios_totales_usd": -1},
                    "output": {"ranking_regional": {"$rank": {}}},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "ranking_global": 1,
                    "ranking_regional": 1,
                    "equipo_acronimo": 1,
                    "equipo_nombre": 1,
                    "region": 1,
                    "titulos": 1,
                    "titulos_internacionales": 1,
                    "podios_top3": 1,
                    "torneos_jugados": 1,
                    "mejor_posicion": 1,
                    "premios_totales_usd": 1,
                }
            },
            {"$sort": {"premios_totales_usd": -1, "titulos": -1, "equipo_acronimo": 1}},
            {"$limit": int(limite)},
        ]
    )

    datos = list(db.torneos.aggregate(pipeline))
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def rendimiento_equipos_en_series(
    db,
    alcance: str = "Todos",
    formato: str = "Todos",
    min_series: int = 1,
    limite: int = 15,
    incluir_meta: bool = False,
):
    """
    Calcula el winrate real de series y mapas por equipo desempacando la jerarquía
    embebida torneos -> fases -> series mediante doble $unwind, proyección simétrica
    de ambos lados (A y B) y ventana de ranking ($setWindowFields).
    """
    pipeline = []
    if alcance in ("local", "internacional"):
        pipeline.append({"$match": {"alcance": alcance}})

    match_serie = {"fases.series.estado": "finalizada"}
    if formato in ("Bo1", "Bo3", "Bo5"):
        match_serie["fases.series.formato"] = formato

    pipeline.extend(
        [
            {"$unwind": "$fases"},
            {"$unwind": "$fases.series"},
            {"$match": match_serie},
            {
                "$project": {
                    "lados": [
                        {
                            "equipo_id": "$fases.series.equipo_a_id",
                            "acronimo": "$fases.series.equipo_a_acronimo",
                            "nombre": "$fases.series.equipo_a_nombre",
                            "gano": {
                                "$cond": [
                                    {
                                        "$eq": [
                                            "$fases.series.ganador_id",
                                            "$fases.series.equipo_a_id",
                                        ]
                                    },
                                    1,
                                    0,
                                ]
                            },
                            "mapas_favor": "$fases.series.score_a",
                            "mapas_contra": "$fases.series.score_b",
                        },
                        {
                            "equipo_id": "$fases.series.equipo_b_id",
                            "acronimo": "$fases.series.equipo_b_acronimo",
                            "nombre": "$fases.series.equipo_b_nombre",
                            "gano": {
                                "$cond": [
                                    {
                                        "$eq": [
                                            "$fases.series.ganador_id",
                                            "$fases.series.equipo_b_id",
                                        ]
                                    },
                                    1,
                                    0,
                                ]
                            },
                            "mapas_favor": "$fases.series.score_b",
                            "mapas_contra": "$fases.series.score_a",
                        },
                    ]
                }
            },
            {"$unwind": "$lados"},
            {
                "$group": {
                    "_id": "$lados.equipo_id",
                    "acronimo": {"$last": "$lados.acronimo"},
                    "nombre": {"$last": "$lados.nombre"},
                    "series_jugadas": {"$sum": 1},
                    "series_ganadas": {"$sum": "$lados.gano"},
                    "mapas_favor": {"$sum": "$lados.mapas_favor"},
                    "mapas_contra": {"$sum": "$lados.mapas_contra"},
                }
            },
            {"$match": {"series_jugadas": {"$gte": int(min_series)}}},
            {
                "$addFields": {
                    "series_perdidas": {"$subtract": ["$series_jugadas", "$series_ganadas"]},
                    "dif_mapas": {"$subtract": ["$mapas_favor", "$mapas_contra"]},
                    "winrate_series_pct": {
                        "$round": [
                            {
                                "$multiply": [
                                    {"$divide": ["$series_ganadas", "$series_jugadas"]},
                                    100,
                                ]
                            },
                            1,
                        ]
                    },
                    "winrate_mapas_pct": {
                        "$round": [
                            {
                                "$cond": [
                                    {"$gt": [{"$add": ["$mapas_favor", "$mapas_contra"]}, 0]},
                                    {
                                        "$multiply": [
                                            {
                                                "$divide": [
                                                    "$mapas_favor",
                                                    {"$add": ["$mapas_favor", "$mapas_contra"]},
                                                ]
                                            },
                                            100,
                                        ]
                                    },
                                    0,
                                ]
                            },
                            1,
                        ]
                    },
                }
            },
            {
                "$lookup": {
                    "from": "equipos",
                    "localField": "_id",
                    "foreignField": "_id",
                    "as": "_eq",
                }
            },
            {"$unwind": {"path": "$_eq", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "regiones",
                    "localField": "_eq.region_id",
                    "foreignField": "_id",
                    "as": "_reg",
                }
            },
            {"$unwind": {"path": "$_reg", "preserveNullAndEmptyArrays": True}},
            {
                "$setWindowFields": {
                    "sortBy": {"winrate_series_pct": -1},
                    "output": {"ranking_wr": {"$denseRank": {}}},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "ranking_wr": 1,
                    "acronimo": 1,
                    "nombre": 1,
                    "region": {"$ifNull": ["$_reg.acronimo", "N/A"]},
                    "series_jugadas": 1,
                    "series_ganadas": 1,
                    "series_perdidas": 1,
                    "winrate_series_pct": 1,
                    "mapas_favor": 1,
                    "mapas_contra": 1,
                    "dif_mapas": 1,
                    "winrate_mapas_pct": 1,
                }
            },
            {
                "$sort": {
                    "winrate_series_pct": -1,
                    "series_ganadas": -1,
                    "dif_mapas": -1,
                }
            },
            {"$limit": int(limite)},
        ]
    )

    datos = list(db.torneos.aggregate(pipeline))
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def dominancia_regional(db, incluir_meta: bool = False):
    """
    Mide la fuerza competitiva de cada región combinando sus resultados en torneos
    internacionales (títulos, finales, premios ganados por sus equipos) y su ecosistema
    local (torneos, equipos y jugadores).
    """
    pipeline = [
        {
            "$lookup": {
                "from": "equipos",
                "localField": "_id",
                "foreignField": "region_id",
                "as": "equipos_reg",
            }
        },
        {
            "$lookup": {
                "from": "jugadores",
                "localField": "_id",
                "foreignField": "region_id",
                "as": "jugadores_reg",
            }
        },
        {
            "$lookup": {
                "from": "torneos",
                "let": {"eq_ids": "$equipos_reg._id", "rid": "$_id"},
                "pipeline": [
                    {
                        "$facet": {
                            "internacionales": [
                                {"$match": {"alcance": "internacional"}},
                                {"$unwind": "$participantes"},
                                {
                                    "$match": {
                                        "$expr": {
                                            "$in": ["$participantes.equipo_id", "$$eq_ids"]
                                        }
                                    }
                                },
                                {
                                    "$group": {
                                        "_id": None,
                                        "participaciones_intl": {"$sum": 1},
                                        "titulos_intl": {
                                            "$sum": {
                                                "$cond": [
                                                    {"$eq": ["$participantes.posicion_final", 1]},
                                                    1,
                                                    0,
                                                ]
                                            }
                                        },
                                        "finales_intl": {
                                            "$sum": {
                                                "$cond": [
                                                    {"$lte": ["$participantes.posicion_final", 2]},
                                                    1,
                                                    0,
                                                ]
                                            }
                                        },
                                        "premios_intl_usd": {"$sum": "$participantes.premio_usd"},
                                    }
                                },
                            ],
                            "locales": [
                                {
                                    "$match": {
                                        "alcance": "local",
                                        "$expr": {"$eq": ["$region_id", "$$rid"]},
                                    }
                                },
                                {
                                    "$group": {
                                        "_id": None,
                                        "torneos_locales": {"$sum": 1},
                                        "prize_pool_local_usd": {"$sum": "$prize_pool_usd"},
                                    }
                                },
                            ],
                        }
                    }
                ],
                "as": "_resumen",
            }
        },
        {
            "$addFields": {
                "_intl": {
                    "$arrayElemAt": [
                        {"$arrayElemAt": ["$_resumen.internacionales", 0]},
                        0,
                    ]
                },
                "_loc": {
                    "$arrayElemAt": [
                        {"$arrayElemAt": ["$_resumen.locales", 0]},
                        0,
                    ]
                },
            }
        },
        {
            "$project": {
                "_id": 0,
                "region": "$acronimo",
                "nombre": 1,
                "categoria": 1,
                "equipos": {"$size": "$equipos_reg"},
                "jugadores": {"$size": "$jugadores_reg"},
                "torneos_locales": {"$ifNull": ["$_loc.torneos_locales", 0]},
                "prize_pool_local_usd": {"$ifNull": ["$_loc.prize_pool_local_usd", 0.0]},
                "participaciones_intl": {"$ifNull": ["$_intl.participaciones_intl", 0]},
                "titulos_intl": {"$ifNull": ["$_intl.titulos_intl", 0]},
                "finales_intl": {"$ifNull": ["$_intl.finales_intl", 0]},
                "premios_intl_usd": {
                    "$round": [{"$ifNull": ["$_intl.premios_intl_usd", 0.0]}, 2]
                },
            }
        },
        {
            "$sort": {
                "titulos_intl": -1,
                "premios_intl_usd": -1,
                "finales_intl": -1,
                "region": 1,
            }
        },
    ]

    datos = list(db.regiones.aggregate(pipeline))
    return _envolver_resultado("regiones", pipeline, datos) if incluir_meta else datos


def estadisticas_jugadores_y_nacionalidades(db, incluir_meta: bool = False):
    """
    Pipeline multi-faceta ($facet) en una sola consulta sobre 'jugadores':
    - Distribución por país de nacimiento
    - Distribución por rol (activos en equipo vs. Free Agent)
    - Análisis de imports (país de nacimiento distinto al de residencia)
    - Métricas de edad utilizando $dateDiff de MongoDB
    """
    ahora = datetime.now(timezone.utc)
    pipeline = [
        {
            "$addFields": {
                "edad_anios": {
                    "$dateDiff": {
                        "startDate": "$fecha_nacimiento",
                        "endDate": ahora,
                        "unit": "year",
                    }
                },
                "es_import": {"$ne": ["$pais_nacimiento", "$pais_residencia"]},
                "es_free_agent": {"$eq": ["$estado", "Free Agent"]},
            }
        },
        {
            "$facet": {
                "por_pais_nacimiento": [
                    {
                        "$group": {
                            "_id": "$pais_nacimiento",
                            "jugadores": {"$sum": 1},
                            "en_equipo": {
                                "$sum": {"$cond": ["$es_free_agent", 0, 1]}
                            },
                            "imports": {"$sum": {"$cond": ["$es_import", 1, 0]}},
                        }
                    },
                    {
                        "$project": {
                            "_id": 0,
                            "pais": "$_id",
                            "jugadores": 1,
                            "en_equipo": 1,
                            "imports": 1,
                        }
                    },
                    {"$sort": {"jugadores": -1, "pais": 1}},
                ],
                "por_rol": [
                    {
                        "$group": {
                            "_id": "$rol",
                            "total": {"$sum": 1},
                            "en_equipo": {
                                "$sum": {"$cond": ["$es_free_agent", 0, 1]}
                            },
                            "free_agents": {
                                "$sum": {"$cond": ["$es_free_agent", 1, 0]}
                            },
                            "edad_promedio": {"$avg": "$edad_anios"},
                        }
                    },
                    {
                        "$project": {
                            "_id": 0,
                            "rol": "$_id",
                            "total": 1,
                            "en_equipo": 1,
                            "free_agents": 1,
                            "edad_promedio": {"$round": ["$edad_promedio", 1]},
                        }
                    },
                    {"$sort": {"rol": 1}},
                ],
                "resumen_general": [
                    {
                        "$group": {
                            "_id": None,
                            "total_jugadores": {"$sum": 1},
                            "total_free_agents": {
                                "$sum": {"$cond": ["$es_free_agent", 1, 0]}
                            },
                            "total_imports": {
                                "$sum": {"$cond": ["$es_import", 1, 0]}
                            },
                            "edad_promedio": {"$avg": "$edad_anios"},
                            "edad_minima": {"$min": "$edad_anios"},
                            "edad_maxima": {"$max": "$edad_anios"},
                        }
                    },
                    {
                        "$project": {
                            "_id": 0,
                            "total_jugadores": 1,
                            "total_free_agents": 1,
                            "total_imports": 1,
                            "edad_promedio": {"$round": ["$edad_promedio", 1]},
                            "edad_minima": 1,
                            "edad_maxima": 1,
                        }
                    },
                ],
            }
        },
    ]

    res = list(db.jugadores.aggregate(pipeline))
    datos = res[0] if res else {
        "por_pais_nacimiento": [],
        "por_rol": [],
        "resumen_general": [],
    }
    return _envolver_resultado("jugadores", pipeline, datos) if incluir_meta else datos


def perfil_y_palmares_jugadores(
    db,
    region_acronimo: str = "Todas",
    rol: str = "Todos",
    limite: int = 20,
    incluir_meta: bool = False,
):
    """
    Cruza las 4 colecciones (jugadores -> equipos -> regiones -> torneos) para construir
    el palmarés y premios ganados por el equipo actual de cada jugador activo.
    """
    match_inicial = {"equipo_actual_id": {"$ne": None}}
    if rol != "Todos":
        match_inicial["rol"] = rol

    pipeline = [
        {"$match": match_inicial},
        {
            "$lookup": {
                "from": "regiones",
                "localField": "region_id",
                "foreignField": "_id",
                "as": "_reg",
            }
        },
        {"$unwind": {"path": "$_reg", "preserveNullAndEmptyArrays": True}},
    ]

    if region_acronimo != "Todas":
        pipeline.append({"$match": {"_reg.acronimo": region_acronimo}})

    pipeline.extend(
        [
            {
                "$lookup": {
                    "from": "equipos",
                    "localField": "equipo_actual_id",
                    "foreignField": "_id",
                    "as": "_eq",
                }
            },
            {"$unwind": {"path": "$_eq", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "torneos",
                    "let": {"eid": "$equipo_actual_id"},
                    "pipeline": [
                        {"$unwind": "$participantes"},
                        {"$match": {"$expr": {"$eq": ["$participantes.equipo_id", "$$eid"]}}},
                        {
                            "$group": {
                                "_id": None,
                                "titulos": {
                                    "$sum": {
                                        "$cond": [
                                            {"$eq": ["$participantes.posicion_final", 1]},
                                            1,
                                            0,
                                        ]
                                    }
                                },
                                "titulos_intl": {
                                    "$sum": {
                                        "$cond": [
                                            {
                                                "$and": [
                                                    {"$eq": ["$alcance", "internacional"]},
                                                    {"$eq": ["$participantes.posicion_final", 1]},
                                                ]
                                            },
                                            1,
                                            0,
                                        ]
                                    }
                                },
                                "premios_equipo_usd": {"$sum": "$participantes.premio_usd"},
                                "torneos": {"$sum": 1},
                            }
                        },
                    ],
                    "as": "_palmares",
                }
            },
            {"$unwind": {"path": "$_palmares", "preserveNullAndEmptyArrays": True}},
            {
                "$project": {
                    "_id": 0,
                    "alias": 1,
                    "nombre": 1,
                    "rol": 1,
                    "pais_nacimiento": 1,
                    "equipo": {"$ifNull": ["$_eq.acronimo", "$estado"]},
                    "region": {"$ifNull": ["$_reg.acronimo", "N/A"]},
                    "titulos_2026": {"$ifNull": ["$_palmares.titulos", 0]},
                    "titulos_intl": {"$ifNull": ["$_palmares.titulos_intl", 0]},
                    "torneos_jugados": {"$ifNull": ["$_palmares.torneos", 0]},
                    "premios_equipo_usd": {
                        "$round": [{"$ifNull": ["$_palmares.premios_equipo_usd", 0.0]}, 2]
                    },
                }
            },
            {
                "$sort": {
                    "titulos_intl": -1,
                    "titulos_2026": -1,
                    "premios_equipo_usd": -1,
                    "alias": 1,
                }
            },
            {"$limit": int(limite)},
        ]
    )

    datos = list(db.jugadores.aggregate(pipeline))
    return _envolver_resultado("jugadores", pipeline, datos) if incluir_meta else datos


def analisis_formatos_y_series(db, incluir_meta: bool = False):
    """
    Analiza todas las series finalizadas en la base de datos mediante $unwind + $facet:
    - Métricas por formato (Bo1, Bo3, Bo5): total de series, mapas jugados, barridas (2-0 / 3-0)
      y series al límite / Silver Scrapes (2-1 / 3-2).
    - Listado detallado de todas las series Bo5 que llegaron a 5° mapa (3-2).
    """
    pipeline = [
        {"$unwind": "$fases"},
        {"$unwind": "$fases.series"},
        {"$match": {"fases.series.estado": "finalizada"}},
        {
            "$addFields": {
                "_sa": "$fases.series.score_a",
                "_sb": "$fases.series.score_b",
                "_fmt": "$fases.series.formato",
                "_mapas": {"$add": ["$fases.series.score_a", "$fases.series.score_b"]},
                "_min_score": {"$min": ["$fases.series.score_a", "$fases.series.score_b"]},
            }
        },
        {
            "$facet": {
                "por_formato": [
                    {
                        "$group": {
                            "_id": "$_fmt",
                            "total_series": {"$sum": 1},
                            "total_mapas": {"$sum": "$_mapas"},
                            "barridas": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                {"$ne": ["$_fmt", "Bo1"]},
                                                {"$eq": ["$_min_score", 0]},
                                            ]
                                        },
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "series_al_limite": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$or": [
                                                {
                                                    "$and": [
                                                        {"$eq": ["$_fmt", "Bo3"]},
                                                        {"$eq": ["$_mapas", 3]},
                                                    ]
                                                },
                                                {
                                                    "$and": [
                                                        {"$eq": ["$_fmt", "Bo5"]},
                                                        {"$eq": ["$_mapas", 5]},
                                                    ]
                                                },
                                            ]
                                        },
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "con_fearless": {
                                "$sum": {
                                    "$cond": [
                                        {"$ifNull": ["$fases.series.fearless_draft", False]},
                                        1,
                                        0,
                                    ]
                                }
                            },
                        }
                    },
                    {
                        "$project": {
                            "_id": 0,
                            "formato": "$_id",
                            "total_series": 1,
                            "total_mapas": 1,
                            "promedio_mapas": {
                                "$round": [
                                    {"$divide": ["$total_mapas", "$total_series"]},
                                    2,
                                ]
                            },
                            "barridas": 1,
                            "series_al_limite": 1,
                            "pct_al_limite": {
                                "$round": [
                                    {
                                        "$multiply": [
                                            {"$divide": ["$series_al_limite", "$total_series"]},
                                            100,
                                        ]
                                    },
                                    1,
                                ]
                            },
                            "con_fearless": 1,
                        }
                    },
                    {"$sort": {"formato": 1}},
                ],
                "silver_scrapes": [
                    {"$match": {"_fmt": "Bo5", "_mapas": 5}},
                    {
                        "$project": {
                            "_id": 0,
                            "torneo": "$nombre",
                            "alcance": "$alcance",
                            "fase": "$fases.nombre",
                            "ronda": "$fases.series.ronda",
                            "equipo_a": "$fases.series.equipo_a_acronimo",
                            "marcador": {
                                "$concat": [
                                    {"$toString": "$_sa"},
                                    "-",
                                    {"$toString": "$_sb"},
                                ]
                            },
                            "equipo_b": "$fases.series.equipo_b_acronimo",
                            "ganador": {
                                "$cond": [
                                    {
                                        "$eq": [
                                            "$fases.series.ganador_id",
                                            "$fases.series.equipo_a_id",
                                        ]
                                    },
                                    "$fases.series.equipo_a_acronimo",
                                    "$fases.series.equipo_b_acronimo",
                                ]
                            },
                        }
                    },
                    {"$sort": {"alcance": 1, "torneo": 1, "ronda": 1}},
                ],
            }
        },
    ]

    res = list(db.torneos.aggregate(pipeline))
    datos = res[0] if res else {"por_formato": [], "silver_scrapes": []}
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def vista_integrada_temporada_local(
    db, region_acronimo: str = "Todas", incluir_meta: bool = False
):
    """
    Auto-join ($lookup sobre la misma colección 'torneos') que vincula cada Fase regular
    local con sus Playoffs mediante 'torneo_base_id', mostrando campeón, subcampeón,
    series jugadas y prize pool total del split.
    """
    match_reg = {
        "alcance": "local",
        "detalles_locales.fase": "Fase regular",
    }
    if region_acronimo != "Todas":
        match_reg["liga"] = region_acronimo

    pipeline = [
        {"$match": match_reg},
        {
            "$lookup": {
                "from": "torneos",
                "localField": "_id",
                "foreignField": "torneo_base_id",
                "as": "playoffs_docs",
            }
        },
        {"$unwind": {"path": "$playoffs_docs", "preserveNullAndEmptyArrays": True}},
        {
            "$addFields": {
                "_campeon_doc": {
                    "$first": {
                        "$filter": {
                            "input": {"$ifNull": ["$playoffs_docs.participantes", []]},
                            "as": "p",
                            "cond": {"$eq": ["$$p.posicion_final", 1]},
                        }
                    }
                },
                "_subcampeon_doc": {
                    "$first": {
                        "$filter": {
                            "input": {"$ifNull": ["$playoffs_docs.participantes", []]},
                            "as": "p",
                            "cond": {"$eq": ["$$p.posicion_final", 2]},
                        }
                    }
                },
                "periodo": {
                    "$ifNull": [
                        "$detalles_locales.estacion",
                        "$detalles_locales.split",
                    ]
                },
            }
        },
        {
            "$project": {
                "_id": 0,
                "region": "$liga",
                "periodo": 1,
                "fase_regular": "$nombre",
                "playoffs": {"$ifNull": ["$playoffs_docs.nombre", "Pendiente"]},
                "campeon": {"$ifNull": ["$_campeon_doc.equipo_nombre", "Por definir"]},
                "subcampeon": {"$ifNull": ["$_subcampeon_doc.equipo_nombre", "Por definir"]},
                "prize_pool_total_usd": {
                    "$add": [
                        "$prize_pool_usd",
                        {"$ifNull": ["$playoffs_docs.prize_pool_usd", 0.0]},
                    ]
                },
                "inicio_regular": "$fecha_inicio",
                "fin_playoffs": "$playoffs_docs.fecha_fin",
            }
        },
        {"$sort": {"region": 1, "inicio_regular": 1}},
    ]

    datos = list(db.torneos.aggregate(pipeline))
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def meta_campeones_y_drafts(
    db,
    alcance: str = "Todos",
    posicion: str = "Todas",
    parche: str = "Todos",
    solo_fearless: bool = False,
    limite: int = 20,
    incluir_meta: bool = False,
):
    """
    Analiza el meta competitivo sobre `torneos.fases.series.partidas[]` cruzando con la
    colección `campeones` ($lookup) y usando $facet + $setWindowFields para obtener:
      - `top_campeones`: picks, victorias, winrate %, jugadores únicos, torneos y rango.
      - `por_clase`: distribución y winrate por clase de campeón.
      - `por_posicion`: campeones distintos y volumen de picks por posición.
    """
    match_torneo: dict = {"fases.series.partidas.0": {"$exists": True}}
    if alcance != "Todos":
        match_torneo["alcance"] = alcance
    if parche != "Todos":
        match_torneo["parche"] = parche

    match_serie: dict = {"fases.series.partidas.0": {"$exists": True}}
    if solo_fearless:
        match_serie["fases.series.fearless_draft"] = True

    pipeline = [
        {"$match": match_torneo},
        {"$unwind": "$fases"},
        {"$unwind": "$fases.series"},
        {"$match": match_serie},
        {"$unwind": "$fases.series.partidas"},
        {
            "$project": {
                "_id": 0,
                "torneo_id": "$_id",
                "picks_mapa": {
                    "$concatArrays": [
                        {
                            "$map": {
                                "input": {"$ifNull": ["$fases.series.partidas.draft_a", []]},
                                "as": "pk",
                                "in": {
                                    "torneo_id": "$_id",
                                    "posicion": "$$pk.posicion",
                                    "jugador_alias": "$$pk.jugador_alias",
                                    "campeon_id": "$$pk.campeon_id",
                                    "campeon_nombre": "$$pk.campeon_nombre",
                                    "miniatura_url": "$$pk.miniatura_url",
                                    "gano": {
                                        "$eq": [
                                            "$fases.series.partidas.ganador_id",
                                            "$fases.series.equipo_a_id",
                                        ]
                                    },
                                },
                            }
                        },
                        {
                            "$map": {
                                "input": {"$ifNull": ["$fases.series.partidas.draft_b", []]},
                                "as": "pk",
                                "in": {
                                    "torneo_id": "$_id",
                                    "posicion": "$$pk.posicion",
                                    "jugador_alias": "$$pk.jugador_alias",
                                    "campeon_id": "$$pk.campeon_id",
                                    "campeon_nombre": "$$pk.campeon_nombre",
                                    "miniatura_url": "$$pk.miniatura_url",
                                    "gano": {
                                        "$eq": [
                                            "$fases.series.partidas.ganador_id",
                                            "$fases.series.equipo_b_id",
                                        ]
                                    },
                                },
                            }
                        },
                    ]
                },
            }
        },
        {"$unwind": "$picks_mapa"},
        {"$replaceRoot": {"newRoot": "$picks_mapa"}},
    ]

    if posicion != "Todas":
        pipeline.append({"$match": {"posicion": posicion}})

    pipeline.extend(
        [
            {
                "$lookup": {
                    "from": "campeones",
                    "localField": "campeon_id",
                    "foreignField": "_id",
                    "as": "champ",
                }
            },
            {"$unwind": {"path": "$champ", "preserveNullAndEmptyArrays": True}},
            {
                "$addFields": {
                    "clase": {"$ifNull": ["$champ.clase", "Sin clasificar"]},
                    "subclase": {"$ifNull": ["$champ.subclase", "—"]},
                    "miniatura": {
                        "$ifNull": ["$champ.miniatura_url", "$miniatura_url"]
                    },
                }
            },
            {
                "$facet": {
                    "top_campeones": [
                        {
                            "$group": {
                                "_id": "$campeon_id",
                                "campeon": {"$first": "$campeon_nombre"},
                                "clase": {"$first": "$clase"},
                                "subclase": {"$first": "$subclase"},
                                "miniatura_url": {"$first": "$miniatura"},
                                "picks": {"$sum": 1},
                                "victorias": {
                                    "$sum": {"$cond": ["$gano", 1, 0]}
                                },
                                "jugadores_set": {"$addToSet": "$jugador_alias"},
                                "posiciones_set": {"$addToSet": "$posicion"},
                                "torneos_set": {"$addToSet": "$torneo_id"},
                            }
                        },
                        {
                            "$project": {
                                "_id": 0,
                                "campeon": 1,
                                "clase": 1,
                                "subclase": 1,
                                "miniatura_url": 1,
                                "picks": 1,
                                "victorias": 1,
                                "derrotas": {"$subtract": ["$picks", "$victorias"]},
                                "winrate_pct": {
                                    "$round": [
                                        {
                                            "$multiply": [
                                                {"$divide": ["$victorias", "$picks"]},
                                                100,
                                            ]
                                        },
                                        1,
                                    ]
                                },
                                "jugadores_unicos": {"$size": "$jugadores_set"},
                                "torneos_presente": {"$size": "$torneos_set"},
                                "posiciones": "$posiciones_set",
                            }
                        },
                        {
                            "$setWindowFields": {
                                "sortBy": {"picks": -1},
                                "output": {"ranking": {"$denseRank": {}}},
                            }
                        },
                        {"$sort": {"picks": -1, "winrate_pct": -1, "campeon": 1}},
                        {"$limit": int(limite)},
                    ],
                    "por_clase": [
                        {
                            "$group": {
                                "_id": "$clase",
                                "picks": {"$sum": 1},
                                "victorias": {
                                    "$sum": {"$cond": ["$gano", 1, 0]}
                                },
                                "campeones_set": {"$addToSet": "$campeon_id"},
                            }
                        },
                        {
                            "$project": {
                                "_id": 0,
                                "clase": "$_id",
                                "picks": 1,
                                "victorias": 1,
                                "campeones_distintos": {"$size": "$campeones_set"},
                                "winrate_pct": {
                                    "$round": [
                                        {
                                            "$multiply": [
                                                {"$divide": ["$victorias", "$picks"]},
                                                100,
                                            ]
                                        },
                                        1,
                                    ]
                                },
                            }
                        },
                        {"$sort": {"picks": -1}},
                    ],
                    "por_posicion": [
                        {
                            "$group": {
                                "_id": "$posicion",
                                "picks": {"$sum": 1},
                                "campeones_set": {"$addToSet": "$campeon_id"},
                                "jugadores_set": {"$addToSet": "$jugador_alias"},
                            }
                        },
                        {
                            "$project": {
                                "_id": 0,
                                "posicion": "$_id",
                                "picks": 1,
                                "campeones_distintos": {"$size": "$campeones_set"},
                                "jugadores_unicos": {"$size": "$jugadores_set"},
                            }
                        },
                        {"$sort": {"campeones_distintos": -1, "posicion": 1}},
                    ],
                }
            },
        ]
    )

    res = list(db.torneos.aggregate(pipeline))
    datos = (
        res[0]
        if res
        else {"top_campeones": [], "por_clase": [], "por_posicion": []}
    )
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def impacto_fearless_draft(db, incluir_meta: bool = False):
    """
    Evalúa el impacto del Fearless Draft por formato (Bo1 / Bo3 / Bo5) calculando
    la diversidad real de campeones por serie ($unwind + $reduce + $setUnion + $group):
      - Series con drafts registrados, mapas totales y picks totales.
      - Promedio de campeones únicos por serie y total global de campeones distintos.
      - Índice de diversidad (% de picks únicos respecto al total de picks por serie).
    """
    pipeline = [
        {"$match": {"fases.series.partidas.0": {"$exists": True}}},
        {"$unwind": "$fases"},
        {"$unwind": "$fases.series"},
        {"$match": {"fases.series.partidas.0": {"$exists": True}}},
        {"$unwind": "$fases.series.partidas"},
        {
            "$project": {
                "_id": 0,
                "serie_clave": {
                    "$concat": [
                        {"$toString": "$_id"},
                        "::",
                        {"$ifNull": ["$fases.series.serie_id", "s"]},
                    ]
                },
                "formato": "$fases.series.formato",
                "fearless_draft": {
                    "$ifNull": ["$fases.series.fearless_draft", False]
                },
                "champs_mapa": {
                    "$concatArrays": [
                        {
                            "$map": {
                                "input": {"$ifNull": ["$fases.series.partidas.draft_a", []]},
                                "as": "p",
                                "in": "$$p.campeon_id",
                            }
                        },
                        {
                            "$map": {
                                "input": {"$ifNull": ["$fases.series.partidas.draft_b", []]},
                                "as": "p",
                                "in": "$$p.campeon_id",
                            }
                        },
                    ]
                },
            }
        },
        {
            "$group": {
                "_id": "$serie_clave",
                "formato": {"$first": "$formato"},
                "fearless_draft": {"$first": "$fearless_draft"},
                "mapas": {"$sum": 1},
                "picks_serie": {"$sum": {"$size": "$champs_mapa"}},
                "listas_champs": {"$push": "$champs_mapa"},
            }
        },
        {
            "$addFields": {
                "champs_unicos_serie": {
                    "$reduce": {
                        "input": "$listas_champs",
                        "initialValue": [],
                        "in": {"$setUnion": ["$$value", "$$this"]},
                    }
                }
            }
        },
        {
            "$addFields": {
                "num_unicos_serie": {"$size": "$champs_unicos_serie"},
                "diversidad_serie_pct": {
                    "$cond": [
                        {"$gt": ["$picks_serie", 0]},
                        {
                            "$multiply": [
                                {
                                    "$divide": [
                                        {"$size": "$champs_unicos_serie"},
                                        "$picks_serie",
                                    ]
                                },
                                100,
                            ]
                        },
                        0,
                    ]
                },
            }
        },
        {
            "$group": {
                "_id": {
                    "formato": "$formato",
                    "fearless_draft": "$fearless_draft",
                },
                "series_analizadas": {"$sum": 1},
                "mapas_totales": {"$sum": "$mapas"},
                "picks_totales": {"$sum": "$picks_serie"},
                "prom_campeones_unicos_serie": {"$avg": "$num_unicos_serie"},
                "indice_diversidad_pct": {"$avg": "$diversidad_serie_pct"},
                "conjuntos_globales": {"$push": "$champs_unicos_serie"},
            }
        },
        {
            "$project": {
                "_id": 0,
                "formato": "$_id.formato",
                "fearless_draft": "$_id.fearless_draft",
                "modo": {
                    "$cond": [
                        "$_id.fearless_draft",
                        "Con Fearless Draft",
                        "Sin Fearless Draft",
                    ]
                },
                "series_analizadas": 1,
                "mapas_totales": 1,
                "picks_totales": 1,
                "campeones_unicos_globales": {
                    "$size": {
                        "$reduce": {
                            "input": "$conjuntos_globales",
                            "initialValue": [],
                            "in": {"$setUnion": ["$$value", "$$this"]},
                        }
                    }
                },
                "prom_campeones_unicos_serie": {
                    "$round": ["$prom_campeones_unicos_serie", 1]
                },
                "indice_diversidad_pct": {"$round": ["$indice_diversidad_pct", 1]},
            }
        },
        {"$sort": {"formato": 1, "fearless_draft": -1}},
    ]

    datos = list(db.torneos.aggregate(pipeline))
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def meta_objetos_y_builds(
    db,
    alcance: str = "Todos",
    limite: int = 15,
    incluir_meta: bool = False,
):
    """
    Analiza el meta de objetos y baratijas equipados en partidas 5v5
    ($unwind de fases/series/partidas/picks/equipamiento + $lookup a objetos + $facet):
      - top_objetos: objetos regulares más equipados, winrate, costo y ranking ($denseRank).
      - baratijas: distribución y winrate de las baratijas oficiales.
      - por_categoria: agregación por categoría táctica de objeto.
    """
    pipeline: list[dict] = []
    match_inicial: dict = {"fases.series.partidas.0": {"$exists": True}}
    if alcance in ("local", "internacional"):
        match_inicial["alcance"] = alcance
    pipeline.append({"$match": match_inicial})

    pipeline.extend(
        [
            {"$unwind": "$fases"},
            {"$unwind": "$fases.series"},
            {"$match": {"fases.series.partidas.0": {"$exists": True}}},
            {"$unwind": "$fases.series.partidas"},
            {
                "$project": {
                    "_id": 0,
                    "picks": {
                        "$concatArrays": [
                            {
                                "$map": {
                                    "input": {"$ifNull": ["$fases.series.partidas.draft_a", []]},
                                    "as": "p",
                                    "in": {
                                        "campeon_id": "$$p.campeon_id",
                                        "posicion": "$$p.posicion",
                                        "gano": {
                                            "$eq": [
                                                "$fases.series.partidas.ganador_id",
                                                "$fases.series.equipo_a_id",
                                            ]
                                        },
                                        "equipamiento": {
                                            "$concatArrays": [
                                                {"$ifNull": ["$$p.objetos", []]},
                                                {
                                                    "$cond": [
                                                        {"$ne": [{"$ifNull": ["$$p.baratija", None]}, None]},
                                                        ["$$p.baratija"],
                                                        [],
                                                    ]
                                                },
                                            ]
                                        },
                                    },
                                }
                            },
                            {
                                "$map": {
                                    "input": {"$ifNull": ["$fases.series.partidas.draft_b", []]},
                                    "as": "p",
                                    "in": {
                                        "campeon_id": "$$p.campeon_id",
                                        "posicion": "$$p.posicion",
                                        "gano": {
                                            "$eq": [
                                                "$fases.series.partidas.ganador_id",
                                                "$fases.series.equipo_b_id",
                                            ]
                                        },
                                        "equipamiento": {
                                            "$concatArrays": [
                                                {"$ifNull": ["$$p.objetos", []]},
                                                {
                                                    "$cond": [
                                                        {"$ne": [{"$ifNull": ["$$p.baratija", None]}, None]},
                                                        ["$$p.baratija"],
                                                        [],
                                                    ]
                                                },
                                            ]
                                        },
                                    },
                                }
                            },
                        ]
                    },
                }
            },
            {"$unwind": "$picks"},
            {"$unwind": "$picks.equipamiento"},
            {
                "$group": {
                    "_id": "$picks.equipamiento.objeto_id",
                    "nombre_snap": {"$first": "$picks.equipamiento.nombre"},
                    "miniatura_snap": {"$first": "$picks.equipamiento.miniatura_url"},
                    "equipado": {"$sum": 1},
                    "victorias": {"$sum": {"$cond": ["$picks.gano", 1, 0]}},
                    "campeones_set": {"$addToSet": "$picks.campeon_id"},
                    "posiciones_set": {"$addToSet": "$picks.posicion"},
                }
            },
            {
                "$lookup": {
                    "from": "objetos",
                    "localField": "_id",
                    "foreignField": "_id",
                    "as": "obj_doc",
                }
            },
            {"$unwind": {"path": "$obj_doc", "preserveNullAndEmptyArrays": True}},
            {
                "$project": {
                    "_id": 0,
                    "objeto_id": "$_id",
                    "nombre": {"$ifNull": ["$obj_doc.nombre", "$nombre_snap"]},
                    "categoria": {"$ifNull": ["$obj_doc.categoria", "Sin clasificar"]},
                    "es_baratija": {"$ifNull": ["$obj_doc.es_baratija", False]},
                    "costo_oro": {"$ifNull": ["$obj_doc.costo_oro", 0]},
                    "miniatura_url": {"$ifNull": ["$obj_doc.miniatura_url", "$miniatura_snap"]},
                    "equipado": 1,
                    "victorias": 1,
                    "winrate_pct": {
                        "$round": [
                            {"$multiply": [{"$divide": ["$victorias", "$equipado"]}, 100]},
                            1,
                        ]
                    },
                    "campeones_unicos": {"$size": "$campeones_set"},
                    "posiciones": "$posiciones_set",
                }
            },
            {
                "$facet": {
                    "top_objetos": [
                        {"$match": {"es_baratija": False}},
                        {
                            "$project": {
                                "objeto": "$nombre",
                                "categoria": 1,
                                "costo_oro": 1,
                                "miniatura_url": 1,
                                "equipado": 1,
                                "victorias": 1,
                                "winrate_pct": 1,
                                "campeones_unicos": 1,
                            }
                        },
                        {
                            "$setWindowFields": {
                                "sortBy": {"equipado": -1},
                                "output": {"ranking": {"$denseRank": {}}},
                            }
                        },
                        {"$sort": {"equipado": -1, "winrate_pct": -1, "objeto": 1}},
                        {"$limit": int(limite)},
                    ],
                    "baratijas": [
                        {"$match": {"es_baratija": True}},
                        {
                            "$project": {
                                "baratija": "$nombre",
                                "miniatura_url": 1,
                                "equipado": 1,
                                "victorias": 1,
                                "winrate_pct": 1,
                                "posiciones": 1,
                            }
                        },
                        {"$sort": {"equipado": -1, "baratija": 1}},
                    ],
                    "por_categoria": [
                        {
                            "$group": {
                                "_id": "$categoria",
                                "equipado": {"$sum": "$equipado"},
                                "victorias": {"$sum": "$victorias"},
                                "objetos_distintos": {"$sum": 1},
                                "oro_ponderado": {
                                    "$sum": {"$multiply": ["$costo_oro", "$equipado"]}
                                },
                            }
                        },
                        {
                            "$project": {
                                "_id": 0,
                                "categoria": "$_id",
                                "equipado": 1,
                                "objetos_distintos": 1,
                                "oro_promedio": {
                                    "$round": [
                                        {"$divide": ["$oro_ponderado", "$equipado"]},
                                        0,
                                    ]
                                },
                                "winrate_pct": {
                                    "$round": [
                                        {
                                            "$multiply": [
                                                {"$divide": ["$victorias", "$equipado"]},
                                                100,
                                            ]
                                        },
                                        1,
                                    ]
                                },
                            }
                        },
                        {"$sort": {"equipado": -1}},
                    ],
                }
            },
        ]
    )

    res = list(db.torneos.aggregate(pipeline))
    datos = (
        res[0]
        if res
        else {"top_objetos": [], "baratijas": [], "por_categoria": []}
    )
    return _envolver_resultado("torneos", pipeline, datos) if incluir_meta else datos


def explicar_pipeline(db, coleccion: str, pipeline: list[dict]) -> dict:
    """
    Ejecuta explain(verbosity='executionStats') sobre un pipeline de agregación para
    extraer métricas reales de rendimiento del motor MongoDB.
    """
    plan = db.command(
        "explain",
        {"aggregate": coleccion, "pipeline": pipeline, "cursor": {}},
        verbosity="executionStats",
    )

    # Extraer métricas tanto en pipelines con stages modernos como con queryPlanner clásico
    tiempo_ms = 0
    docs_examinados = 0
    claves_examinadas = 0
    prioridad_scan = {"COLLSCAN": 0, "FETCH": 1, "IXSCAN": 2, "IDHACK": 3}
    tipo_scan = "COLLSCAN"

    def _recorrer(nodo):
        nonlocal tiempo_ms, docs_examinados, claves_examinadas, tipo_scan
        if isinstance(nodo, dict):
            if "executionTimeMillis" in nodo:
                tiempo_ms = max(tiempo_ms, int(nodo.get("executionTimeMillis") or 0))
            if "executionTimeMillisEstimate" in nodo and tiempo_ms == 0:
                tiempo_ms = max(tiempo_ms, int(nodo.get("executionTimeMillisEstimate") or 0))
            if "totalDocsExamined" in nodo:
                docs_examinados += int(nodo.get("totalDocsExamined") or 0)
            if "totalKeysExamined" in nodo:
                claves_examinadas += int(nodo.get("totalKeysExamined") or 0)
            stage = nodo.get("stage")
            if stage in prioridad_scan and prioridad_scan[stage] > prioridad_scan[tipo_scan]:
                tipo_scan = stage
            for v in nodo.values():
                _recorrer(v)
        elif isinstance(nodo, list):
            for item in nodo:
                _recorrer(item)

    _recorrer(plan)
    return {
        "coleccion": coleccion,
        "etapas": len(pipeline),
        "tiempo_ms": tiempo_ms,
        "docs_examinados": docs_examinados,
        "claves_examinadas": claves_examinadas,
        "estrategia_acceso": tipo_scan,
    }
