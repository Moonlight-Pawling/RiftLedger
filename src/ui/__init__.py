"""Capa de presentación Streamlit modularizada por dominio y responsabilidad.

Estructura del paquete ``src/ui/``:
- ``helpers.py``: Constantes de UI, manejo de sesión, notificaciones flash y cache Riot API.
- ``theme.py``: Tema Altair Hextech, emblema SVG, hoja CSS Hextech Dark & Gold y encabezados.
- ``sidebar.py``: Formulario de autenticación RBAC y Centro de Control del panel lateral.
- ``dialogs.py``: Diálogos modales ``@st.dialog`` para creación de entidades principales.
- ``vista_regiones.py``: Gestión CRUD de regiones y ligas competitivas.
- ``vista_equipos.py``: Gestión de equipos y asignación atómica de rosters 5v5.
- ``vista_jugadores.py``: Gestión de jugadores profesionales y agentes libres.
- ``vista_campeones.py``: Catálogo de campeones sincronizado en vivo desde Riot Data Dragon.
- ``vista_torneos.py``: Torneos, fases, brackets visuales, series, Fearless Draft y drafts 5v5.
- ``vista_analitica.py``: Dashboard de 9 pipelines de agregación con inspector ``explain()``.
- ``vista_usuarios.py``: Administración de usuarios y roles nativos MongoDB (RBAC).
"""
