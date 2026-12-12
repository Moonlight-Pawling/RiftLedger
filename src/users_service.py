"""Servicio de administración nativa de usuarios y roles RBAC en MongoDB.

Encapsula los comandos administrativos ``connectionStatus``, ``usersInfo``,
``createUser`` y ``dropUser`` sobre la base de datos activa, traduciendo los
códigos de error de MongoDB (``13`` permiso denegado, ``51003`` duplicado) a
excepciones de dominio claras.
"""

from pymongo.errors import OperationFailure

try:
    from src.common import PermisoDenegadoError
except ImportError:
    from common import PermisoDenegadoError

ROLES_DISPONIBLES = {
    "Administrador (CRUD + Usuarios)": ["readWrite", "userAdmin"],
    "Organizador (Solo CRUD de datos)": ["readWrite"],
    "Analista (Solo lectura)": ["read"],
}

ROLES_ADMIN = {"userAdmin", "dbOwner", "root", "userAdminAnyDatabase"}
ROLES_ESCRITURA = {"readWrite", "dbOwner", "root", "readWriteAnyDatabase"}


def obtener_roles_actuales(db) -> set[str]:
    """Consulta en MongoDB los roles efectivos del usuario autenticado en la sesión."""
    try:
        status = db.command("connectionStatus")
        roles = status.get("authInfo", {}).get("authenticatedUserRoles", [])
        return {r["role"] for r in roles}
    except OperationFailure:
        return set()


def es_administrador(db) -> bool:
    """Devuelve True si el usuario conectado tiene privilegios administrativos."""
    return bool(obtener_roles_actuales(db) & ROLES_ADMIN)


def puede_escribir_datos(db) -> bool:
    """Devuelve True si el usuario conectado tiene permisos de escritura sobre los datos."""
    return bool(obtener_roles_actuales(db) & ROLES_ESCRITURA)


def listar_usuarios(db) -> list[dict]:
    """Lista los usuarios registrados en la base actual (requiere rol userAdmin)."""
    try:
        info = db.command("usersInfo")
        return info.get("users", [])
    except OperationFailure as e:
        if e.code == 13:
            raise PermisoDenegadoError(
                "Solo un usuario con rol 'userAdmin' puede ver o gestionar usuarios."
            )
        raise


def crear_usuario_db(db, username: str, password: str, perfil: str):
    """Crea un usuario real en MongoDB con los roles correspondientes al perfil."""
    username = username.strip()
    if len(username) < 3:
        raise ValueError("El nombre de usuario debe tener al menos 3 caracteres.")
    if len(password) < 6:
        raise ValueError("La contraseña debe tener al menos 6 caracteres.")

    roles = [{"role": r, "db": db.name} for r in ROLES_DISPONIBLES[perfil]]
    try:
        db.command("createUser", username, pwd=password, roles=roles)
    except OperationFailure as e:
        if e.code == 13:
            raise PermisoDenegadoError("No tienes permisos para crear usuarios.")
        if e.code == 51003:
            raise ValueError(f"El usuario '{username}' ya existe.")
        raise


def eliminar_usuario_db(db, username: str, usuario_actual: str):
    """Elimina un usuario de la base evitando que el admin se borre a sí mismo."""
    if username == usuario_actual:
        raise ValueError("No puedes eliminar tu propio usuario mientras estás conectado.")
    try:
        db.command("dropUser", username)
    except OperationFailure as e:
        if e.code == 13:
            raise PermisoDenegadoError("No tienes permisos para eliminar usuarios.")
        raise
