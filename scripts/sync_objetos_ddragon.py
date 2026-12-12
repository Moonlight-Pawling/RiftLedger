"""
Script CLI para sincronizar dinámicamente los objetos y baratijas oficiales de
League of Legends desde la API pública de Riot Data Dragon (usando `parche_actual`).

Uso:
    python scripts/sync_objetos_ddragon.py
    python scripts/sync_objetos_ddragon.py --parche 16.24.1
"""

import argparse
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from ddragon_sync import obtener_parche_actual
from objetos_service import sincronizar_objetos_desde_api

load_dotenv(ROOT_DIR / ".env")


def main():
    parser = argparse.ArgumentParser(
        description="Sincroniza objetos y baratijas oficiales desde Riot Data Dragon usando parche_actual."
    )
    parser.add_argument(
        "--parche",
        default=None,
        help="Parche específico de Data Dragon (si se omite, usa parche_actual de la API).",
    )
    parser.add_argument(
        "--idioma",
        default="es_MX",
        help="Código de idioma de Data Dragon (por defecto: es_MX).",
    )
    args = parser.parse_args()

    parche_actual = args.parche or obtener_parche_actual(fallback=None)
    print(f"[INFO] Parche oficial detectado (parche_actual): {parche_actual}")

    uri = os.getenv("MONGO_URI", "mongodb://root:RootRiftLedger2026@localhost:27017/?authSource=admin")
    db_name = os.getenv("DB_NAME", "rift_ledger_db")
    with MongoClient(uri, serverSelectionTimeoutMS=8000, directConnection=True) as client:
        db = client[db_name]
        resumen = sincronizar_objetos_desde_api(
            client,
            db,
            parche=parche_actual,
            idioma=args.idioma,
        )

    print(
        f"[OK] Sincronización completada (parche_actual={resumen['parche_actual']}): "
        f"{resumen['total_api']} en API ({resumen['total_objetos']} objetos + "
        f"{resumen['total_baratijas']} baratijas) | {resumen['insertados']} nuevos | "
        f"{resumen['actualizados']} actualizados."
    )
    if resumen["nuevos"]:
        muestra = ", ".join(resumen["nuevos"][:12])
        sufijo = f" (+{len(resumen['nuevos']) - 12} más)" if len(resumen["nuevos"]) > 12 else ""
        print(f"     Nuevos objetos agregados: {muestra}{sufijo}")


if __name__ == "__main__":
    main()
