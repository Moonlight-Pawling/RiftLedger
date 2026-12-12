"""Panel lateral izquierdo: autenticación RBAC y Centro de Control en vivo de RiftLedger.

Contiene los 6 bloques del panel lateral:
1. Cabecera de marca ``RiftLedger``.
2. Formulario de login RBAC (sin sesión) o tarjeta de sesión activa + roles efectivos.
3. Monitor en vivo de MongoDB 8 (ACID ``rs0``) y Riot Data Dragon (``parche_actual``).
4. Pulso de la base de datos (mini-KPIs 2×3 y detección de Modo Pelado).
5. Buscador global instantáneo sobre equipos, jugadores, campeones y torneos.
6. Cuadro de honor internacional con los campeones vigentes (First Stand, MSI, Worlds).
"""

import html as html_lib
import re
import streamlit as st

try:
    from src.db import verificar_credenciales
    from src.ui.helpers import obtener_info_parches_riot
    from src.ui.theme import HEXTECH_EMBLEM_SVG
    from src.users_service import ROLES_ESCRITURA, obtener_roles_actuales
except ImportError:
    from db import verificar_credenciales
    from ui.helpers import obtener_info_parches_riot
    from ui.theme import HEXTECH_EMBLEM_SVG
    from users_service import ROLES_ESCRITURA, obtener_roles_actuales


def panel_autenticacion() -> bool:
    """Renderiza la cabecera de marca y, si no hay sesión, el formulario de login RBAC.

    Returns:
        ``True`` si ya existe una sesión autenticada en ``st.session_state.auth``;
        ``False`` cuando el usuario aún debe iniciar sesión.
    """
    st.sidebar.markdown(
        f"""
        <div class="hx-side-brand">
            {HEXTECH_EMBLEM_SVG}
            <div>
                <div class="hx-side-brand-title">RiftLedger</div>
                <div class="hx-side-brand-sub">LoL Esports · Control Center</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "auth" not in st.session_state:
        st.session_state.auth = None

    if st.session_state.auth is None:
        st.sidebar.markdown(
            '<div class="hx-side-label" style="margin-top:0.35rem;">Autenticación MongoDB (RBAC)</div>',
            unsafe_allow_html=True,
        )
        with st.sidebar.form("form_login_rbac", border=True):
            user = st.text_input("Usuario", placeholder="Ej. admin_rift")
            pwd = st.text_input("Contraseña", type="password", placeholder="••••••••")
            submitted = st.form_submit_button(
                "Iniciar sesión", type="primary", width="stretch"
            )
            if submitted:
                if not user.strip() or not pwd:
                    st.error("Ingresa usuario y contraseña.")
                else:
                    ok, msg = verificar_credenciales(user.strip(), pwd)
                    if ok:
                        st.session_state.auth = {"user": user.strip(), "pwd": pwd}
                        st.rerun()
                    else:
                        st.error(msg)

        st.sidebar.markdown(
            """
            <div class="hx-side-card" style="margin-top:0.45rem;">
                <div class="hx-side-label">Perfiles RBAC soportados</div>
                <div class="hx-side-row"><span>Administrador</span><span class="hx-badge hx-badge-admin">CRUD + RBAC</span></div>
                <div class="hx-side-row"><span>Organizador</span><span class="hx-badge hx-badge-org">CRUD Datos</span></div>
                <div class="hx-side-row"><span>Analista</span><span class="hx-badge hx-badge-read">Solo Lectura</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return False

    return True


def obtener_resumen_sidebar(db) -> dict:
    """Recopila conteos en vivo de las 6 colecciones, total de series y campeones internacionales."""
    conteos = {
        "regiones": db.regiones.count_documents({}),
        "equipos": db.equipos.count_documents({}),
        "jugadores": db.jugadores.count_documents({}),
        "campeones": db.campeones.count_documents({}),
        "objetos": db.objetos.count_documents({}),
        "torneos": db.torneos.count_documents({}),
    }
    res_series = list(
        db.torneos.aggregate(
            [
                {"$unwind": "$fases"},
                {"$project": {"n": {"$size": {"$ifNull": ["$fases.series", []]}}}},
                {"$group": {"_id": None, "total": {"$sum": "$n"}}},
            ]
        )
    )
    conteos["series"] = int(res_series[0]["total"]) if res_series else 0

    campeones_intl = list(
        db.torneos.aggregate(
            [
                {"$match": {"alcance": "internacional", "participantes.posicion_final": 1}},
                {"$unwind": "$participantes"},
                {"$match": {"participantes.posicion_final": 1}},
                {
                    "$project": {
                        "_id": 0,
                        "torneo": "$nombre",
                        "campeon": "$participantes.equipo_acronimo",
                        "campeon_nombre": "$participantes.equipo_nombre",
                        "fecha_inicio": "$fecha_inicio",
                    }
                },
                {"$sort": {"fecha_inicio": 1}},
                {"$limit": 5},
            ]
        )
    )
    return {"conteos": conteos, "campeones_intl": campeones_intl}


def buscar_global_sidebar(db, termino: str) -> list[tuple[str, str]]:
    """Ejecuta una búsqueda rápida insensible a mayúsculas en equipos, jugadores, campeones, objetos y torneos.

    Escapa caracteres especiales de expresiones regulares mediante ``re.escape``
    para evitar errores de sintaxis en MongoDB ``$regex``.
    """
    patron = re.escape(termino.strip())
    rx = {"$regex": patron, "$options": "i"}
    hits: list[tuple[str, str]] = []

    for e in db.equipos.find(
        {"$or": [{"nombre": rx}, {"acronimo": rx}]}, {"acronimo": 1, "nombre": 1, "estado": 1}
    ).limit(3):
        hits.append(("Equipo", f"[{e['acronimo']}] {e['nombre']}"))
    for j in db.jugadores.find(
        {"$or": [{"alias": rx}, {"nombre": rx}]}, {"alias": 1, "rol": 1, "estado": 1}
    ).limit(3):
        hits.append(("Jugador", f"{j['alias']} · {j['rol']} ({j.get('estado', 'Free Agent')})"))
    for c in db.campeones.find(
        {"$or": [{"nombre": rx}, {"titulo": rx}]}, {"nombre": 1, "clase": 1}
    ).limit(3):
        hits.append(("Campeón", f"{c['nombre']} ({c['clase']})"))
    for o in db.objetos.find(
        {"$or": [{"nombre": rx}, {"categoria": rx}]},
        {"nombre": 1, "categoria": 1, "es_baratija": 1},
    ).limit(3):
        etq = "Baratija" if o.get("es_baratija") else "Objeto"
        hits.append((etq, f"{o['nombre']} ({o['categoria']})"))
    for t in db.torneos.find(
        {"$or": [{"nombre": rx}, {"parche": rx}]}, {"nombre": 1, "parche": 1}
    ).limit(3):
        hits.append(("Torneo", f"{t['nombre']} · Parche {t.get('parche', '—')}"))

    return hits


def renderizar_sidebar_sesion(
    client,
    db,
    user: str,
    es_admin: bool,
    parche_actual: str,
    api_online: bool,
    acid_activo: bool,
) -> None:
    """Renderiza el Centro de Control completo en el panel lateral tras iniciar sesión."""
    roles_efectivos = obtener_roles_actuales(db)
    if es_admin:
        etiqueta_perfil, clase_badge = "Administrador", "hx-badge-admin"
    elif roles_efectivos & ROLES_ESCRITURA:
        etiqueta_perfil, clase_badge = "Organizador", "hx-badge-org"
    else:
        etiqueta_perfil, clase_badge = "Analista", "hx-badge-read"

    roles_txt = ", ".join(sorted(roles_efectivos)) if roles_efectivos else "read"
    user_esc = html_lib.escape(user)
    roles_esc = html_lib.escape(roles_txt)

    # 1. Tarjeta de sesión y RBAC
    st.sidebar.markdown(
        f"""
        <div class="hx-side-card">
            <div class="hx-side-label">Sesión activa (RBAC)</div>
            <div class="hx-side-row">
                <strong>{user_esc}</strong>
                <span class="hx-badge {clase_badge}">{etiqueta_perfil}</span>
            </div>
            <div class="hx-side-row" style="font-size:0.72rem; color:#94A3B8;">
                <span>Roles MongoDB</span>
                <span><code>{roles_esc}</code></span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.sidebar.button("Cerrar sesión", width="stretch", key="sb_logout"):
        st.session_state.auth = None
        st.rerun()

    # 2. Monitor en vivo de MongoDB 8 & Riot API
    dot_acid = (
        '<span class="hx-dot-ok"></span>Activas (rs0)'
        if acid_activo
        else '<span class="hx-dot-warn"></span>Standalone'
    )
    dot_api = (
        f'<span class="hx-dot-ok"></span>{html_lib.escape(parche_actual)}'
        if api_online
        else f'<span class="hx-dot-warn"></span>Offline ({html_lib.escape(parche_actual)})'
    )
    st.sidebar.markdown(
        f"""
        <div class="hx-side-card">
            <div class="hx-side-label">Monitor del sistema</div>
            <div class="hx-side-row"><span>Base de datos</span><strong>{html_lib.escape(db.name)}</strong></div>
            <div class="hx-side-row"><span>Transacciones ACID</span><strong>{dot_acid}</strong></div>
            <div class="hx-side-row"><span>Riot Data Dragon</span><strong>{dot_api}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.sidebar.button("Refrescar parche Riot", width="stretch", key="sb_refresh_riot"):
        obtener_info_parches_riot.clear()
        st.rerun()

    # 3. Pulso de la BD (Mini-KPIs)
    resumen = obtener_resumen_sidebar(db)
    c = resumen["conteos"]
    total_global = sum(c.values())
    badge_pelado = (
        '<div style="margin-top:0.42rem; text-align:center;"><span class="hx-badge hx-badge-read">Modo Pelado (0 registros)</span></div>'
        if total_global == 0
        else ""
    )
    st.sidebar.markdown(
        f"""
        <div class="hx-side-card">
            <div class="hx-side-label">Pulso de la base de datos</div>
            <div class="hx-kpi-grid">
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['regiones']}</div><div class="hx-kpi-lbl">Regiones</div></div>
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['equipos']}</div><div class="hx-kpi-lbl">Equipos</div></div>
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['jugadores']}</div><div class="hx-kpi-lbl">Jugadores</div></div>
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['campeones']}</div><div class="hx-kpi-lbl">Campeones</div></div>
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['objetos']}</div><div class="hx-kpi-lbl">Objetos</div></div>
                <div class="hx-kpi-item"><div class="hx-kpi-val">{c['torneos']}</div><div class="hx-kpi-lbl">Torneos</div></div>
            </div>
            <div class="hx-side-row" style="margin-top:0.35rem; font-size:0.74rem; color:#94A3B8;">
                <span>Series registradas</span><strong>{c['series']}</strong>
            </div>
            {badge_pelado}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 4. Buscador Global rápido
    st.sidebar.markdown(
        '<div class="hx-side-label" style="margin-top:0.2rem;">Buscador global</div>',
        unsafe_allow_html=True,
    )
    q_global = st.sidebar.text_input(
        "Buscar en toda la BD",
        placeholder="Faker, BLG, Filo Infinito, Taliyah...",
        label_visibility="collapsed",
        key="sb_global_search",
    )
    if q_global.strip() and len(q_global.strip()) >= 2:
        hits = buscar_global_sidebar(db, q_global)
        if not hits:
            st.sidebar.caption("Sin coincidencias en las colecciones.")
        else:
            bloques = [
                f'<div class="hx-search-hit"><span class="hx-search-cat">{html_lib.escape(cat)}</span>{html_lib.escape(txt)}</div>'
                for cat, txt in hits
            ]
            st.sidebar.markdown("".join(bloques), unsafe_allow_html=True)

    # 5. Cuadro de Honor Internacional
    hof = resumen["campeones_intl"]
    if hof:
        filas_hof = "".join(
            f'<div class="hx-hof-item"><span class="hx-hof-event">{html_lib.escape(item["torneo"])}</span>'
            f'<span class="hx-hof-champ">🏆 {html_lib.escape(item["campeon"])}</span></div>'
            for item in hof
        )
        st.sidebar.markdown(
            f"""
            <div class="hx-side-card" style="margin-top:0.35rem;">
                <div class="hx-side-label">Cuadro de honor internacional</div>
                {filas_hof}
            </div>
            """,
            unsafe_allow_html=True,
        )
