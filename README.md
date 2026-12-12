# RiftLedger

**Sistema de Gestión de Torneos, Rosters y Analítica Competitiva de *League of Legends* Esports sobre MongoDB 8**

> **Proyecto Final — Bases de Datos Avanzadas (2026–2)**  
> Universidad Veracruzana · Facultad de Ingeniería Eléctrica y Electrónica (FIEE) · Ingeniería Informática (IINF)  
> Autor: Angelo Vera Pawling

---

## Descripción general

**RiftLedger** es una aplicación web full-stack desarrollada en **Python (Streamlit)** sobre **MongoDB 8 en modo Replica Set (`rs0`)**, diseñada para modelar, administrar y analizar el ecosistema competitivo profesional de *League of Legends*.

El sistema aplica principios formales de bases de datos documentales y buenas prácticas de ingeniería de software:

- **Modelado documental híbrido** (documentos embebidos + referenciados + polimorfismo controlado) en **6 colecciones** con reglas estrictas en el motor (`$jsonSchema`, `$expr`, `oneOf`).
- **Indexación especializada**: **26 índices personalizados**, incluyendo índices compuestos, parciales y únicos insensibles a mayúsculas (*collation* `locale: "es", strength: 2`).
- **Integridad referencial transaccional (ACID)**: operaciones multi-documento con sesiones MongoDB (`with_transaction`) para sincronización de rosters 5v5, propagación de renombramientos y validación previa a eliminaciones.
- **Seguridad nativa basada en roles (RBAC)**: autenticación delegada directamente a MongoDB (`authSource=rift_ledger_db`) con perfiles `Administrador`, `Organizador` y `Analista`, más adaptación de la interfaz según privilegios.
- **Consumo de fuentes reales**: sincronización en vivo con la API oficial **Riot Data Dragon** (`parche_actual = 16.24.1`) para campeones, objetos y baratijas, combinada con un dataset estructurado de la temporada oficial 2026 (`data/seed_2026.json`) reconstruido a partir de la **Leaguepedia Cargo API**.
- **Analítica avanzada**: suite de **10 pipelines del MongoDB Aggregation Framework** con visualización interactiva en Altair e inspección de planes de ejecución mediante `explain("executionStats")`.

---

## Stack tecnológico

| Capa | Tecnología |
| --- | --- |
| Base de datos | MongoDB 8 (Docker, Replica Set `rs0` con `keyFile` y autenticación habilitada) |
| Backend / Driver | Python 3.10+, PyMongo 4, Requests |
| Interfaz web y visualización | Streamlit, Altair, HTML/CSS personalizado para brackets competitivos |
| Fuentes externas | Riot Data Dragon API (en vivo) y Leaguepedia Cargo API (temporada 2026) |
| Automatización y documentación | Docker Compose, GNU Make, LaTeX (`latexmk` / Overleaf) |

---

## Arquitectura y modelo de datos (6 colecciones)

| Colección | Patrón de modelado | Reglas de validación e integridad destacadas |
| --- | --- | --- |
| **`regiones`** | Catálogo referenciado por `equipos`, `jugadores` y `torneos` | Clasificación cerrada `Tier 1` / `Tier 2` / `Tier 3`; nombre y acrónimo únicos *case-insensitive*. |
| **`equipos`** | Referencia `region_id` + subdocumento embebido `roster` (5 roles) | Estados `Activo`, `Disuelto`, `Cambio de nombre` (`nuevo_nombre` obligatorio mediante `oneOf`); bloqueo de borrado si tiene series registradas y propagación en cascada al renombrar. |
| **`jugadores`** | Referencias `equipo_actual_id`, `region_id` + campo `estado` | Sincronización atómica ACID con `equipos.roster` (`Free Agent` o nombre de equipo) y detección automática de jugadores *imports*. |
| **`campeones`** | Catálogo oficial sincronizado en vivo desde Riot Data Dragon | Detecta `parche_actual`, descarga metadatos en `es_MX`, clase/subclase oficial y miniatura; sin duplicados por clave ni nombre. |
| **`objetos`** | Catálogo oficial de objetos y baratijas de Grieta del Invocador | Filtrado por mapa `11`, clasificación en 7 categorías cerradas, bandera booleana `es_baratija` (`3340`, `3363`, `3364`), costo en oro y bloqueo de borrado si figura en builds registradas. |
| **`torneos`** | Esquema polimórfico (`local` Fase regular / Playoffs / Qualifier vs. `internacional`) | `parche` oficial, `torneo_base_id` para vincular Playoffs a Fase regular, `participantes[]`, y jerarquía embebida `fases[] -> series[] -> partidas[]` con `fearless_draft` por serie, drafts 5v5 y builds de hasta 6 objetos + 1 baratija por jugador. |

---

## Conjunto de datos incluido (Temporada 2026)

El dataset declarativo [`data/seed_2026.json`](data/seed_2026.json), cargado mediante [`scripts/cargar_seed_2026.py`](scripts/cargar_seed_2026.py), combina el catálogo en vivo de Riot Data Dragon con los registros oficiales de la temporada competitiva 2026 obtenidos de Leaguepedia:

- **16 regiones:** 6 ligas Tier 1 (LCK, LPL, LEC, LCS, CBLOL, LCP) y 10 ligas Tier 2.
- **73 equipos:** 60 organizaciones activas Tier 1, 6 equipos históricos (`Disuelto` / `Cambio de nombre`) y 7 equipos Tier 2.
- **306 jugadores reales:** rosters titulares 5/5 para los 60 equipos Tier 1 y 6 agentes libres.
- **173 campeones** y **218 objetos/baratijas** (215 objetos regulares, incluidos ítems evolucionados de Grieta del Invocador, + 3 baratijas oficiales) sincronizados en vivo desde Riot Data Dragon (`16.24.1`).
- **40 torneos oficiales (parches `26.01`–`26.20`):** 37 torneos locales de ligas Tier 1 más **First Stand 2026**, **MSI 2026** y **Worlds 2026**, con **983 series reales**, **2,505 mapas oficiales**, **25,050 picks reales 5v5**, **136,815 objetos equipados** y **25,050 baratijas** (builds 100% reales de `ScoreboardPlayers` en los 214 mapas internacionales).

---

## Estructura del repositorio

```text
RiftLedger/
├── .streamlit/
│   └── config.toml                          # Configuración visual base de Streamlit
├── data/
│   └── seed_2026.json                       # Dataset declarativo oficial de la temporada 2026
├── doc/
│   ├── latex/
│   │   ├── .latexmkrc                       # Configuración de compilación limpia hacia doc/pdf/
│   │   ├── figuras/                         # 11 capturas de evidencia y operación del sistema
│   │   ├── RiftLedger_Documentacion_Tecnica.tex
│   │   └── RiftLedger_Manual_de_Usuario.tex
│   └── pdf/
│       ├── RiftLedger_Documentacion_Tecnica.pdf
│       └── RiftLedger_Manual_de_Usuario.pdf
├── scripts/
│   ├── init_db.py                           # Bootstrap de Replica Set rs0, 6 validadores, 26 índices y admin RBAC
│   ├── cargar_seed_2026.py                  # Carga transaccional de data/seed_2026.json + sync Riot Data Dragon
│   ├── sync_campeones_ddragon.py            # CLI de sincronización de campeones desde Riot API
│   ├── sync_objetos_ddragon.py              # CLI de sincronización de objetos y baratijas desde Riot API
│   └── consultas_avanzadas.py               # Ejecución en terminal de los 10 pipelines con explain() y exportación JSON
├── src/
│   ├── app.py                               # Punto de entrada, autenticación RBAC y router de 8 vistas
│   ├── db.py                                # Gestión de conexiones MongoDB autenticadas por usuario
│   ├── common.py                            # Constantes de dominio, excepciones y utilidades transaccionales ACID
│   ├── ddragon_sync.py                      # Cliente HTTP para Riot Data Dragon (campeones, objetos y baratijas)
│   ├── bracket_renderer.py                  # Renderizador HTML/CSS de brackets, drafts 5v5 y franjas de builds
│   ├── analitica_service.py                 # Suite de 10 pipelines del Aggregation Framework + explain()
│   ├── users_service.py                     # Gestión nativa de usuarios y roles RBAC en MongoDB
│   ├── regiones_service.py                  # Servicios CRUD y estadísticas de regiones
│   ├── equipos_service.py                   # Servicios CRUD de equipos y asignación atómica de rosters 5v5
│   ├── jugadores_service.py                 # Servicios CRUD de jugadores y control de estado/contratos
│   ├── campeones_service.py                 # Consulta y sincronización de campeones
│   ├── objetos_service.py                   # Consulta, CRUD y sincronización de objetos y baratijas
│   ├── torneos_service.py                   # CRUD polimórfico de torneos, fases, series, partidas y builds
│   └── ui/
│       ├── helpers.py                       # Estado de sesión, notificaciones y caché de recursos
│       ├── theme.py                         # Tema visual, estilos Altair, encabezado y pantalla de bienvenida
│       ├── sidebar.py                       # Login RBAC y panel lateral de control y métricas en vivo
│       ├── dialogs.py                       # Diálogos modales de alta de entidades
│       ├── vista_regiones.py                # Vista 1: Regiones y Ligas
│       ├── vista_equipos.py                 # Vista 2: Equipos y Rosters 5v5
│       ├── vista_jugadores.py               # Vista 3: Jugadores y Free Agents
│       ├── vista_campeones.py               # Vista 4: Catálogo de Campeones
│       ├── vista_objetos.py                 # Vista 5: Catálogo de Objetos y Baratijas
│       ├── vista_torneos.py                 # Vista 6: Torneos, Brackets, Fearless Draft y Builds
│       ├── vista_analitica.py               # Vista 7: Dashboard Analítico (10 pipelines) e Inspector explain()
│       └── vista_usuarios.py                # Vista 8: Administración de Usuarios y Roles RBAC
├── docker-compose.yaml                      # Servicio MongoDB 8 (Replica Set rs0 con volumen persistente)
├── Makefile                                 # Automatización de despliegue, carga de datos, pruebas y PDFs
├── requirements.txt                         # Dependencias Python
└── README.md
```

---

## Requisitos previos

- **Python 3.10+** (con `python3-venv`).
- **Docker** (con plugin `docker compose` o cliente CLI de Docker).
- **GNU Make** (`make`).
- Acceso a internet para la sincronización en vivo con Riot Data Dragon.
- *(Opcional)* Distribución TeX con `latexmk` y `pdflatex` únicamente si se desea recompilar los PDFs localmente mediante `make docs`.

---

## Instalación y puesta en marcha

### 1. Clonar el repositorio

```bash
git clone https://github.com/Moonlight-Pawling/RiftLedger.git
cd RiftLedger
```

### 2. Instalación guiada en dos fases (recomendada)

Levanta MongoDB 8 (`rs0`), crea `.venv`, aplica los 6 validadores y 26 índices, solicita de forma interactiva la creación del usuario administrador RBAC y permite elegir entre iniciar con la base vacía (**Modo Pelado**) o cargar la **Temporada 2026**:

```bash
make instalar
```

### 3. Ejecutar la aplicación web

```bash
make run
```

La interfaz quedará disponible en `http://localhost:8501`.

### Referencia de comandos (`Makefile`)

| Comando | Descripción |
| --- | --- |
| `make help` | Muestra el resumen de objetivos disponibles. |
| `make instalar` | Flujo guiado completo: infraestructura (`bootstrap`) + selección de Modo Pelado o Temporada 2026. |
| `make bootstrap` | Ejecuta `db-up`, crea `.venv` (`setup`) e inicializa esquema, índices y admin RBAC (`init-db`). |
| `make pelado` | Reinicia las 6 colecciones con `0` documentos conservando la configuración y cuentas RBAC. |
| `make seed-2026` | Carga `data/seed_2026.json` y sincroniza en vivo campeones y objetos desde Riot Data Dragon. |
| `make sync-campeones` | Sincroniza únicamente la colección `campeones` desde Riot Data Dragon. |
| `make sync-objetos` | Sincroniza únicamente la colección `objetos` (objetos y baratijas) desde Riot Data Dragon. |
| `make run` | Inicia la aplicación web en Streamlit (`http://localhost:8501`). |
| `make analitica` | Ejecuta en consola los 10 pipelines del Aggregation Framework junto con métricas `explain()`. |
| `make docs` | Compila los documentos públicos de `doc/latex/` hacia `doc/pdf/`. |
| `make db-down` | Detiene el contenedor de MongoDB conservando el volumen de datos. |
| `make db-nuke` | Elimina el contenedor y el volumen persistente de MongoDB. |
| `make clean` | Elimina `.venv` y cachés de Python. |
| `make clean-all` | Ejecuta `db-nuke` y `clean` para restablecer el entorno desde cero. |

---

## Seguridad y Control de Acceso (RBAC)

La autenticación y autorización se aplican directamente en MongoDB (`authSource=rift_ledger_db`). El primer administrador se configura de manera interactiva durante `make init-db` o `make instalar`, y las cuentas adicionales se gestionan desde la vista **Usuarios (RBAC)**:

| Perfil | Roles nativos en MongoDB | Alcance operativo |
| --- | --- | --- |
| **Administrador** | `readWrite` + `userAdmin` | CRUD completo sobre las 6 colecciones, sincronización con Riot API y administración de usuarios RBAC. |
| **Organizador** | `readWrite` | Gestión completa de regiones, equipos, jugadores, objetos, torneos, series, drafts y builds. |
| **Analista** | `read` | Acceso de solo lectura a todas las vistas, brackets interactivos y ejecución de los 10 pipelines analíticos; los controles de escritura permanecen ocultos en la UI y bloqueados a nivel de motor (código `13`). |

---

## Consultas Avanzadas (Aggregation Framework)

Implementadas en [`src/analitica_service.py`](src/analitica_service.py) y ejecutables tanto desde la vista **Analítica y Consultas** como mediante `make analitica` ([`scripts/consultas_avanzadas.py`](scripts/consultas_avanzadas.py)):

| # | Pipeline | Colección base | Operadores clave |
| :---: | --- | --- | --- |
| 1 | Ranking global y regional de equipos por premios y títulos | `torneos` | `$unwind`, `$group`, `$lookup`, `$setWindowFields` (`$denseRank`) |
| 2 | Rendimiento real de equipos en series y mapas | `torneos` | Doble `$unwind`, proyección simétrica Equipo A/B, winrate y diferencial |
| 3 | Dominancia regional: Internacional vs. Local | `regiones` | `$lookup` correlacionado, `$facet` |
| 4 | Demografía de jugadores, nacionalidades e *imports* | `jugadores` | `$facet`, `$dateDiff`, clasificación de *imports* |
| 5 | Palmarés de jugadores activos (cruce de 4 colecciones) | `jugadores` | `IXSCAN`, múltiples `$lookup` (`equipos`, `regiones`, `torneos`) |
| 6 | Distribución de formatos (`Bo1`/`Bo3`/`Bo5`), barridas y *Silver Scrapes* | `torneos` | `$unwind`, `$facet`, conteo de series 3–2 |
| 7 | Vista integrada de Splits locales (Fase regular + Playoffs) | `torneos` | Auto-`$lookup` sobre `torneo_base_id` con `IXSCAN` |
| 8 | Meta competitivo de campeones y drafts 5v5 | `torneos` | Triple `$unwind`, `$lookup` a `campeones`, `$facet`, `$denseRank` |
| 9 | Impacto de *Fearless Draft* en la diversidad de campeones | `torneos` | `$reduce`, `$setUnion` por serie (10.0 Bo1 -> 24.0 Bo3 -> 38.0 Bo5) |
| 10 | Meta de objetos y baratijas en builds 5v5 | `torneos` | `$group` previo a `$lookup` sobre `objetos` (optimización de escaneo), `$facet` |

---

## Documentación entregable

Los documentos formales están redactados en **LaTeX** (compatibles con Overleaf y compilables localmente con `make docs`) y se incluyen ya compilados en [`doc/pdf/`](doc/pdf/):

- **Documentación Técnica:** [`doc/pdf/RiftLedger_Documentacion_Tecnica.pdf`](doc/pdf/RiftLedger_Documentacion_Tecnica.pdf) ([fuente `.tex`](doc/latex/RiftLedger_Documentacion_Tecnica.tex)) — Alcance, requisitos funcionales y no funcionales, arquitectura y diagramas TikZ, diccionario de datos de las 6 colecciones, índices, implementación de transacciones y RBAC, métricas reales de `explain(executionStats)` y evidencias de ejecución.
- **Manual de Usuario:** [`doc/pdf/RiftLedger_Manual_de_Usuario.pdf`](doc/pdf/RiftLedger_Manual_de_Usuario.pdf) ([fuente `.tex`](doc/latex/RiftLedger_Manual_de_Usuario.tex)) — Guía paso a paso de instalación, configuración de Docker/MongoDB, alta de usuarios RBAC, explicación del dataset `data/seed_2026.json`, operación detallada de las 8 vistas con capturas reales y resolución de problemas.
