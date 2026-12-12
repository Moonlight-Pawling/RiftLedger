"""
Sincronización dinámica de campeones, objetos, baratijas y parches oficiales desde
la API pública de Riot Games (Data Dragon).

Mantiene actualizada la variable `parche_actual` consultando el parche más reciente
en `versions.json`, descarga los campeones y objetos oficiales en español (`es_MX`)
con su descripción y miniatura CDN, y clasifica automáticamente los registros nuevos
que Riot agregue en parches futuros.
"""

import html
import json
import re
import urllib.error
import urllib.request

DDRAGON_VERSIONS_URL = "https://ddragon.leagueoflegends.com/api/versions.json"
DDRAGON_CHAMPION_URL_TMPL = (
    "https://ddragon.leagueoflegends.com/cdn/{parche}/data/{idioma}/champion.json"
)
DDRAGON_IMG_URL_TMPL = (
    "https://ddragon.leagueoflegends.com/cdn/{parche}/img/champion/{id_riot}.png"
)
DDRAGON_ITEM_URL_TMPL = (
    "https://ddragon.leagueoflegends.com/cdn/{parche}/data/{idioma}/item.json"
)
DDRAGON_ITEM_IMG_URL_TMPL = (
    "https://ddragon.leagueoflegends.com/cdn/{parche}/img/item/{id_riot}.png"
)

PARCHE_FALLBACK = "16.24.1"
parche_actual: str = PARCHE_FALLBACK

# Clasificación oficial moderna de Riot Games (7 clases y 13 subclases en español)
CLASIFICACION_OFICIAL: dict[str, tuple[str, str]] = {
    'Aatrox': ('Luchador', 'Coloso'),
    'Ahri': ('Mago', 'Mago de Ráfaga'),
    'Akali': ('Asesino', 'Asesino'),
    'Akshan': ('Tirador', 'Tirador'),
    'Alistar': ('Tanque', 'Vanguardia'),
    'Ambessa': ('Luchador', 'Embestidor'),
    'Amumu': ('Tanque', 'Vanguardia'),
    'Anivia': ('Mago', 'Mago de Batalla'),
    'Annie': ('Mago', 'Mago de Ráfaga'),
    'Aphelios': ('Tirador', 'Tirador'),
    'Ashe': ('Tirador', 'Tirador'),
    'AurelionSol': ('Mago', 'Mago de Batalla'),
    'Aurora': ('Mago', 'Mago de Ráfaga'),
    'Azir': ('Especialista', 'Especialista'),
    'Bard': ('Controlador', 'Atrapador'),
    'Belveth': ('Asesino', 'Escaramuzador'),
    'Blitzcrank': ('Controlador', 'Atrapador'),
    'Brand': ('Mago', 'Mago de Ráfaga'),
    'Braum': ('Tanque', 'Guardián'),
    'Briar': ('Luchador', 'Embestidor'),
    'Caitlyn': ('Tirador', 'Tirador'),
    'Camille': ('Luchador', 'Embestidor'),
    'Cassiopeia': ('Mago', 'Mago de Batalla'),
    'Chogath': ('Especialista', 'Especialista'),
    'Corki': ('Tirador', 'Tirador'),
    'Darius': ('Luchador', 'Coloso'),
    'Diana': ('Asesino', 'Asesino'),
    'DrMundo': ('Luchador', 'Coloso'),
    'Draven': ('Tirador', 'Tirador'),
    'Ekko': ('Asesino', 'Asesino'),
    'Elise': ('Luchador', 'Embestidor'),
    'Evelynn': ('Asesino', 'Asesino'),
    'Ezreal': ('Tirador', 'Tirador'),
    'Fiddlesticks': ('Especialista', 'Especialista'),
    'Fiora': ('Asesino', 'Escaramuzador'),
    'Fizz': ('Asesino', 'Asesino'),
    'Galio': ('Tanque', 'Guardián'),
    'Gangplank': ('Especialista', 'Especialista'),
    'Garen': ('Luchador', 'Coloso'),
    'Gnar': ('Especialista', 'Especialista'),
    'Gragas': ('Tanque', 'Vanguardia'),
    'Graves': ('Especialista', 'Especialista'),
    'Gwen': ('Asesino', 'Escaramuzador'),
    'Hecarim': ('Luchador', 'Embestidor'),
    'Heimerdinger': ('Especialista', 'Especialista'),
    'Hwei': ('Mago', 'Mago de Artillería'),
    'Illaoi': ('Luchador', 'Coloso'),
    'Irelia': ('Luchador', 'Embestidor'),
    'Ivern': ('Controlador', 'Atrapador'),
    'Janna': ('Controlador', 'Encantador'),
    'JarvanIV': ('Luchador', 'Embestidor'),
    'Jax': ('Asesino', 'Escaramuzador'),
    'Jayce': ('Mago', 'Mago de Artillería'),
    'Jhin': ('Tirador', 'Tirador'),
    'Jinx': ('Tirador', 'Tirador'),
    'KSante': ('Tanque', 'Guardián'),
    'Kaisa': ('Tirador', 'Tirador'),
    'Kalista': ('Tirador', 'Tirador'),
    'Karma': ('Controlador', 'Encantador'),
    'Karthus': ('Mago', 'Mago de Batalla'),
    'Kassadin': ('Asesino', 'Asesino'),
    'Katarina': ('Asesino', 'Asesino'),
    'Kayle': ('Especialista', 'Especialista'),
    'Kayn': ('Asesino', 'Escaramuzador'),
    'Kennen': ('Especialista', 'Especialista'),
    'Khazix': ('Asesino', 'Asesino'),
    'Kindred': ('Tirador', 'Tirador'),
    'Kled': ('Asesino', 'Escaramuzador'),
    'KogMaw': ('Tirador', 'Tirador'),
    'Leblanc': ('Mago', 'Mago de Ráfaga'),
    'LeeSin': ('Luchador', 'Embestidor'),
    'Leona': ('Tanque', 'Vanguardia'),
    'Lillia': ('Asesino', 'Escaramuzador'),
    'Lissandra': ('Mago', 'Mago de Ráfaga'),
    'Locke': ('Asesino', 'Asesino'),
    'Lucian': ('Tirador', 'Tirador'),
    'Lulu': ('Controlador', 'Encantador'),
    'Lux': ('Mago', 'Mago de Ráfaga'),
    'Malphite': ('Tanque', 'Vanguardia'),
    'Malzahar': ('Mago', 'Mago de Batalla'),
    'Maokai': ('Tanque', 'Vanguardia'),
    'MasterYi': ('Asesino', 'Escaramuzador'),
    'Mel': ('Mago', 'Mago de Artillería'),
    'Milio': ('Controlador', 'Encantador'),
    'MissFortune': ('Tirador', 'Tirador'),
    'MonkeyKing': ('Luchador', 'Embestidor'),
    'Mordekaiser': ('Luchador', 'Coloso'),
    'Morgana': ('Controlador', 'Atrapador'),
    'Naafiri': ('Asesino', 'Asesino'),
    'Nami': ('Controlador', 'Encantador'),
    'Nasus': ('Luchador', 'Coloso'),
    'Nautilus': ('Tanque', 'Vanguardia'),
    'Neeko': ('Mago', 'Mago de Ráfaga'),
    'Nidalee': ('Especialista', 'Especialista'),
    'Nilah': ('Asesino', 'Escaramuzador'),
    'Nocturne': ('Asesino', 'Asesino'),
    'Nunu': ('Tanque', 'Vanguardia'),
    'Olaf': ('Luchador', 'Embestidor'),
    'Orianna': ('Mago', 'Mago de Ráfaga'),
    'Ornn': ('Tanque', 'Vanguardia'),
    'Pantheon': ('Luchador', 'Embestidor'),
    'Poppy': ('Tanque', 'Guardián'),
    'Pyke': ('Asesino', 'Asesino'),
    'Qiyana': ('Asesino', 'Asesino'),
    'Quinn': ('Especialista', 'Especialista'),
    'Rakan': ('Controlador', 'Atrapador'),
    'Rammus': ('Tanque', 'Vanguardia'),
    'RekSai': ('Luchador', 'Embestidor'),
    'Rell': ('Tanque', 'Vanguardia'),
    'Renata': ('Controlador', 'Encantador'),
    'Renekton': ('Luchador', 'Embestidor'),
    'Rengar': ('Asesino', 'Asesino'),
    'Riven': ('Asesino', 'Escaramuzador'),
    'Rumble': ('Mago', 'Mago de Batalla'),
    'Ryze': ('Mago', 'Mago de Batalla'),
    'Samira': ('Tirador', 'Tirador'),
    'Sejuani': ('Tanque', 'Vanguardia'),
    'Senna': ('Tirador', 'Tirador'),
    'Seraphine': ('Controlador', 'Encantador'),
    'Sett': ('Luchador', 'Coloso'),
    'Shaco': ('Asesino', 'Asesino'),
    'Shen': ('Tanque', 'Guardián'),
    'Shyvana': ('Luchador', 'Embestidor'),
    'Singed': ('Especialista', 'Especialista'),
    'Sion': ('Tanque', 'Vanguardia'),
    'Sivir': ('Tirador', 'Tirador'),
    'Skarner': ('Tanque', 'Vanguardia'),
    'Smolder': ('Tirador', 'Tirador'),
    'Sona': ('Controlador', 'Encantador'),
    'Soraka': ('Controlador', 'Encantador'),
    'Swain': ('Mago', 'Mago de Batalla'),
    'Sylas': ('Mago', 'Mago de Ráfaga'),
    'Syndra': ('Mago', 'Mago de Ráfaga'),
    'TahmKench': ('Tanque', 'Guardián'),
    'Taliyah': ('Mago', 'Mago de Batalla'),
    'Talon': ('Asesino', 'Asesino'),
    'Taric': ('Controlador', 'Encantador'),
    'Teemo': ('Especialista', 'Especialista'),
    'Thresh': ('Controlador', 'Atrapador'),
    'Tristana': ('Tirador', 'Tirador'),
    'Trundle': ('Luchador', 'Coloso'),
    'Tryndamere': ('Asesino', 'Escaramuzador'),
    'TwistedFate': ('Mago', 'Mago de Ráfaga'),
    'Twitch': ('Tirador', 'Tirador'),
    'Udyr': ('Luchador', 'Coloso'),
    'Urgot': ('Luchador', 'Coloso'),
    'Varus': ('Tirador', 'Tirador'),
    'Vayne': ('Tirador', 'Tirador'),
    'Veigar': ('Mago', 'Mago de Ráfaga'),
    'Velkoz': ('Mago', 'Mago de Artillería'),
    'Vex': ('Mago', 'Mago de Ráfaga'),
    'Vi': ('Luchador', 'Embestidor'),
    'Viego': ('Asesino', 'Escaramuzador'),
    'Viktor': ('Mago', 'Mago de Batalla'),
    'Vladimir': ('Mago', 'Mago de Batalla'),
    'Volibear': ('Luchador', 'Coloso'),
    'Warwick': ('Luchador', 'Embestidor'),
    'Xayah': ('Tirador', 'Tirador'),
    'Xerath': ('Mago', 'Mago de Artillería'),
    'XinZhao': ('Luchador', 'Embestidor'),
    'Yasuo': ('Asesino', 'Escaramuzador'),
    'Yone': ('Asesino', 'Asesino'),
    'Yorick': ('Luchador', 'Coloso'),
    'Yunara': ('Tirador', 'Tirador'),
    'Yuumi': ('Controlador', 'Encantador'),
    'Zaahen': ('Asesino', 'Escaramuzador'),
    'Zac': ('Tanque', 'Vanguardia'),
    'Zed': ('Asesino', 'Asesino'),
    'Zeri': ('Tirador', 'Tirador'),
    'Ziggs': ('Mago', 'Mago de Artillería'),
    'Zilean': ('Especialista', 'Especialista'),
    'Zoe': ('Mago', 'Mago de Ráfaga'),
    'Zyra': ('Controlador', 'Atrapador'),
}


def _http_get_json(url: str, timeout: int = 10):
    """Realiza una petición GET JSON a Data Dragon con User-Agent estándar."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RiftLedger/1.0 (+https://ddragon.leagueoflegends.com)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise ConnectionError(f"No se pudo consultar Riot Data Dragon ({url}): {e}") from e


def obtener_parches_disponibles(limite: int | None = 30, timeout: int = 8) -> list[str]:
    """Obtiene la lista oficial de parches desde Riot Data Dragon (más reciente primero)."""
    global parche_actual
    versiones = _http_get_json(DDRAGON_VERSIONS_URL, timeout=timeout)
    if not isinstance(versiones, list) or not versiones:
        raise ConnectionError("Respuesta inesperada al consultar versiones de Data Dragon.")
    parche_actual = str(versiones[0]).strip()
    return versiones[:limite] if limite else versiones


def obtener_parche_actual(timeout: int = 8, fallback: str | None = PARCHE_FALLBACK) -> str:
    """
    Consulta la API de Riot Data Dragon para obtener el parche más reciente y
    actualiza la variable global `parche_actual`.
    """
    global parche_actual
    try:
        versiones = obtener_parches_disponibles(limite=1, timeout=timeout)
        parche_actual = str(versiones[0]).strip()
        return parche_actual
    except ConnectionError:
        if fallback is not None:
            return parche_actual or fallback
        raise


def construir_url_miniatura(id_riot: str, parche: str | None = None) -> str:
    """Construye la URL oficial de la miniatura cuadrada del campeón para un parche dado."""
    ver = (parche or parche_actual or PARCHE_FALLBACK).strip()
    return DDRAGON_IMG_URL_TMPL.format(parche=ver, id_riot=id_riot.strip())


def inferir_clase_subclase(id_riot: str, tags: list[str] | None = None) -> tuple[str, str]:
    """
    Devuelve la clase y subclase oficial del campeón. Si Riot lanza un campeón nuevo
    que aún no figura en el mapa curado, infiere una clasificación válida desde sus `tags`.
    """
    if id_riot in CLASIFICACION_OFICIAL:
        return CLASIFICACION_OFICIAL[id_riot]

    tags_set = set(tags or [])
    primario = (tags or [""])[0]
    if primario == "Marksman" or "Marksman" in tags_set:
        return ("Tirador", "Tirador")
    if primario == "Assassin":
        return ("Asesino", "Asesino")
    if primario == "Support":
        if "Tank" in tags_set:
            return ("Tanque", "Guardián")
        if "Mage" in tags_set:
            return ("Controlador", "Encantador")
        return ("Controlador", "Atrapador")
    if primario == "Tank":
        return ("Tanque", "Vanguardia")
    if primario == "Mage":
        return ("Mago", "Mago de Ráfaga")
    if primario == "Fighter":
        if "Tank" in tags_set:
            return ("Luchador", "Coloso")
        return ("Luchador", "Embestidor")
    return ("Especialista", "Especialista")


def descargar_campeones_api(
    parche: str | None = None, idioma: str = "es_MX", timeout: int = 12
) -> tuple[str, list[dict]]:
    """
    Descarga todos los campeones oficiales desde Riot Data Dragon para `parche`
    (o automáticamente para `parche_actual` si se omite).

    Retorna `(parche_usado, lista_campeones_ordenada)`.
    """
    global parche_actual
    parche_objetivo = (parche or obtener_parche_actual(timeout=timeout, fallback=None)).strip()
    parche_actual = parche_objetivo

    url = DDRAGON_CHAMPION_URL_TMPL.format(parche=parche_objetivo, idioma=idioma)
    payload = _http_get_json(url, timeout=timeout)
    raw_data = payload.get("data") or {}
    if not raw_data:
        raise ConnectionError(f"Riot Data Dragon devolvió un catálogo vacío para el parche {parche_objetivo}.")

    campeones = []
    for id_riot, info in raw_data.items():
        clase, subclase = inferir_clase_subclase(id_riot, info.get("tags"))
        blurb = (info.get("blurb") or "").strip()
        if len(blurb) < 10:
            blurb = f"{info.get('name', id_riot)}, {info.get('title', 'campeón de League of Legends')}."
        campeones.append(
            {
                "id_riot": id_riot,
                "nombre": (info.get("name") or id_riot).strip(),
                "titulo": (info.get("title") or "").strip(),
                "clase": clase,
                "subclase": subclase,
                "descripcion": blurb,
                "miniatura_url": construir_url_miniatura(id_riot, parche_objetivo),
                "version_ddragon": parche_objetivo,
            }
        )

    campeones.sort(key=lambda c: c["nombre"].lower())
    return parche_objetivo, campeones


def construir_url_miniatura_objeto(id_riot: str, parche: str | None = None) -> str:
    """Construye la URL oficial del ícono cuadrado del objeto/baratija para un parche dado."""
    ver = (parche or parche_actual or PARCHE_FALLBACK).strip()
    return DDRAGON_ITEM_IMG_URL_TMPL.format(parche=ver, id_riot=str(id_riot).strip())


def _limpiar_html_descripcion(texto_html: str) -> str:
    """Convierte la descripción HTML de Data Dragon (`item.json`) en texto plano legible."""
    if not texto_html:
        return ""
    limpio = re.sub(r"<br\s*/?>", " · ", texto_html, flags=re.IGNORECASE)
    limpio = re.sub(r"</(stats|li|p)>", " · ", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"<[^>]+>", " ", limpio)
    limpio = html.unescape(limpio)
    limpio = re.sub(r"\s*·\s*(?:·\s*)+", " · ", limpio)
    limpio = re.sub(r"\s+", " ", limpio).strip(" ·\t\n\r")
    if len(limpio) > 360:
        limpio = limpio[:357].rstrip() + "..."
    return limpio


def inferir_categoria_objeto(
    tags: list[str] | None = None,
    es_baratija: bool = False,
    costo_oro: int = 0,
) -> str:
    """Clasifica un objeto de la Grieta del Invocador en una categoría cerrada del dominio."""
    tags_set = set(tags or [])
    if es_baratija or "Trinket" in tags_set:
        return "Baratija"
    if "Boots" in tags_set:
        return "Botas"
    if "Jungle" in tags_set or "Consumable" in tags_set or (
        "Vision" in tags_set and costo_oro <= 150
    ):
        return "Jungla y Consumibles"
    if "GoldPer" in tags_set or "Vision" in tags_set or "Aura" in tags_set:
        return "Soporte y Utilidad"
    if tags_set & {
        "Damage",
        "CriticalStrike",
        "AttackSpeed",
        "LifeSteal",
        "ArmorPenetration",
        "OnHit",
    }:
        return "Daño Físico"
    if tags_set & {"SpellDamage", "MagicPenetration"}:
        return "Poder de Habilidad"
    if tags_set & {"Armor", "SpellBlock", "Health", "HealthRegen", "Tenacity"}:
        return "Tanque y Defensa"
    return "Soporte y Utilidad"


def descargar_objetos_api(
    parche: str | None = None, idioma: str = "es_MX", timeout: int = 12
) -> tuple[str, list[dict]]:
    """
    Descarga los objetos y baratijas oficiales de la Grieta del Invocador (mapa 11)
    desde Riot Data Dragon para `parche` (o automáticamente para `parche_actual`).

    Filtra variantes de modos alternos (IDs de 6 dígitos de Arena/Ornn), objetos
    exclusivos de campeón y duplicados de nombre, conservando el ID oficial más bajo.
    Retorna `(parche_usado, lista_objetos_ordenada)`.
    """
    global parche_actual
    parche_objetivo = (parche or obtener_parche_actual(timeout=timeout, fallback=None)).strip()
    parche_actual = parche_objetivo

    url = DDRAGON_ITEM_URL_TMPL.format(parche=parche_objetivo, idioma=idioma)
    payload = _http_get_json(url, timeout=timeout)
    raw_data = payload.get("data") or {}
    if not raw_data:
        raise ConnectionError(
            f"Riot Data Dragon devolvió un catálogo de objetos vacío para el parche {parche_objetivo}."
        )

    # Objetos evolucionados/de misión reales de la Grieta del Invocador que Riot marca
    # con inStore=False/purchasable=False pero aparecen en builds competitivas oficiales:
    # Calzado Ligeramente Mágico (2422), Diadema de Canciones (2530), Abrazo del Serafín (3040),
    # Muramana (3042), Llegada del Invierno (3121), Avance Implacable (3176).
    ids_evolucionados_sr = {"2422", "2530", "3040", "3042", "3121", "3176"}

    por_nombre: dict[str, tuple[int, dict]] = {}
    for id_riot, info in raw_data.items():
        if not id_riot.isdigit():
            continue
        id_num = int(id_riot)
        if not (1000 <= id_num <= 9999):
            continue
        maps = info.get("maps") or {}
        if not maps.get("11"):
            continue
        es_evolucionado = id_riot in ids_evolucionados_sr
        if not es_evolucionado and info.get("inStore", True) is False:
            continue
        if info.get("requiredChampion") or info.get("requiredAlly"):
            continue

        tags = [str(t).strip() for t in (info.get("tags") or []) if str(t).strip()]
        es_baratija = "Trinket" in tags
        gold = info.get("gold") or {}
        if not es_baratija and not es_evolucionado and not gold.get("purchasable", False):
            continue

        nombre = _limpiar_html_descripcion(info.get("name") or "") or id_riot
        costo_oro = max(0, int(gold.get("total") or 0))
        categoria = inferir_categoria_objeto(tags, es_baratija=es_baratija, costo_oro=costo_oro)

        plaintext = (info.get("plaintext") or "").strip()
        desc_html = _limpiar_html_descripcion(info.get("description") or "")
        descripcion = desc_html or plaintext
        if len(descripcion) < 10:
            tipo_lbl = "baratija oficial" if es_baratija else "objeto oficial"
            descripcion = f"{nombre}, {tipo_lbl} de la Grieta del Invocador."

        doc = {
            "id_riot": id_riot,
            "nombre": nombre,
            "categoria": categoria,
            "es_baratija": es_baratija,
            "costo_oro": costo_oro,
            "descripcion": descripcion,
            "tags": tags,
            "miniatura_url": construir_url_miniatura_objeto(id_riot, parche_objetivo),
            "version_ddragon": parche_objetivo,
        }

        clave_nombre = nombre.lower()
        previo = por_nombre.get(clave_nombre)
        if previo is None or id_num < previo[0]:
            por_nombre[clave_nombre] = (id_num, doc)

    objetos = [par[1] for par in por_nombre.values()]
    objetos.sort(key=lambda o: (o["es_baratija"], o["nombre"].lower()))
    return parche_objetivo, objetos

