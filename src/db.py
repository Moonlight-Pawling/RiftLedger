"""Capa de conexión autenticada a MongoDB mediante context manager.

Construye la URI de conexión con ``authSource`` apuntando a la base del proyecto
(y soporte opcional para ``replicaSet``) y fuerza un comando ``ping`` inmediato
para validar red y credenciales SCRAM antes de entregar ``(client, db)``.
"""

import os
from urllib.parse import quote_plus
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

load_dotenv()

MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_PORT = int(os.getenv("MONGO_PORT") or "27017")
DB_NAME = os.getenv("DB_NAME", "rift_ledger_db")
MONGO_REPLICA_SET = os.getenv("MONGO_REPLICA_SET", "").strip()


class MongoConnection:
    """Context manager para conectar y cerrar recursos de MongoDB de forma segura."""

    def __init__(self, username: str, password: str, db_name: str = DB_NAME):
        self.username = username
        self.password = password
        self.db_name = db_name
        self.client = None

    def __enter__(self):
        user_esc = quote_plus(self.username)
        pwd_esc = quote_plus(self.password)
        params = [f"authSource={self.db_name}"]
        if MONGO_REPLICA_SET:
            params.append(f"replicaSet={quote_plus(MONGO_REPLICA_SET)}")
        query = "&".join(params)
        uri = f"mongodb://{user_esc}:{pwd_esc}@{MONGO_HOST}:{MONGO_PORT}/{self.db_name}?{query}"

        self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        try:
            # Fuerza verificación inmediata de red y credenciales
            self.client[self.db_name].command("ping")
        except Exception:
            self.client.close()
            self.client = None
            raise
        return self.client, self.client[self.db_name]

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.client is not None:
            self.client.close()
            self.client = None


def verificar_credenciales(username: str, password: str) -> tuple[bool, str]:
    """Valida el login real contra el motor de MongoDB."""
    try:
        with MongoConnection(username, password):
            return True, "Conexión autenticada correctamente."
    except OperationFailure:
        return False, "Usuario o contraseña incorrectos en MongoDB."
    except ServerSelectionTimeoutError:
        return False, "No se pudo conectar al servidor MongoDB. Verifica que esté activo."
    except Exception as e:
        return False, f"Error inesperado de conexión: {e}"
