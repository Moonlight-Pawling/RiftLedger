# Configuración del entorno virtual aislado
VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
STREAMLIT := $(VENV)/bin/streamlit
DOCKER ?= docker

# Parámetros de conexión para inicialización (sobrescribibles: make init-db MONGO_URI=...)
MONGO_URI ?= mongodb://root:RootRiftLedger2026@localhost:27017/?authSource=admin
DB_NAME ?= rift_ledger_db

.PHONY: help setup db-up db-down db-nuke init-db bootstrap pelado seed-2026 instalar sync-campeones sync-objetos analitica run docs docs-guia clean clean-all

help:
	@echo "============================================================================"
	@echo "  RiftLedger — Gestor de Torneos y Analítica de LoL Esports"
	@echo "============================================================================"
	@echo "  Flujo guiado (recomendado desde cero):"
	@echo "    make instalar        - Levanta Docker + .venv + esquema/admin y pregunta:"
	@echo "                           [1] Programa pelado (vacío) o [2] Temporada 2026"
	@echo ""
	@echo "  Paso 1 — Infraestructura indispensable:"
	@echo "    make bootstrap       - Ejecuta db-up + setup (.venv) + init-db (esquema y admin)"
	@echo "    make db-up           - Levanta MongoDB 8 (Replica Set rs0) con Docker"
	@echo "    make setup           - Crea el entorno virtual (.venv) e instala dependencias"
	@echo "    make init-db         - Inicializa Replica Set, validadores, índices y admin RBAC"
	@echo ""
	@echo "  Paso 2 — Elección de datos:"
	@echo "    make pelado          - Deja la BD 100% vacía (0 registros en las colecciones)"
	@echo "    make seed-2026       - Carga data/seed_2026.json (+ Riot API campeones y objetos)"
	@echo "    make sync-campeones  - Sincroniza solo campeones en vivo desde Riot Data Dragon"
	@echo "    make sync-objetos    - Sincroniza solo objetos y baratijas desde Riot Data Dragon"
	@echo ""
	@echo "  Operación, pruebas y documentación:"
	@echo "    make run             - Inicia la aplicación Streamlit dentro de .venv"
	@echo "    make analitica       - Ejecuta la suite de 10 pipelines avanzados con explain()"
	@echo "    make docs            - Compila los .tex públicos de doc/latex/ a doc/pdf/"
	@echo "    make docs-guia       - Compila la Guía Técnica Completa (solo estudio local)"
	@echo ""
	@echo "  Limpieza / reinicio total:"
	@echo "    make db-down         - Detiene el contenedor de MongoDB (conserva datos)"
	@echo "    make db-nuke         - Elimina contenedor y volumen de MongoDB (borra todo)"
	@echo "    make clean           - Elimina .venv y cachés de Python"
	@echo "    make clean-all       - Ejecuta db-nuke + clean (reinicio 100% desde cero)"

$(VENV)/bin/activate: requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	touch $(VENV)/bin/activate

setup: $(VENV)/bin/activate
	@echo "[OK] Entorno virtual listo en $(VENV)"

db-up:
	@if $(DOCKER) compose version >/dev/null 2>&1; then \
		$(DOCKER) compose up -d; \
	else \
		$(DOCKER) start mongo-rift-ledger 2>/dev/null || \
		$(DOCKER) run -d --name mongo-rift-ledger \
			--restart unless-stopped \
			-p 27017:27017 \
			-e MONGO_INITDB_ROOT_USERNAME=root \
			-e MONGO_INITDB_ROOT_PASSWORD=RootRiftLedger2026 \
			-v mongo_rift_ledger_data:/data/db \
			--entrypoint /bin/bash \
			mongo:8 -c 'rm -f /etc/mongo-keyfile && echo "RiftLedgerReplicaSetKey2026SecureToken" > /etc/mongo-keyfile && chmod 400 /etc/mongo-keyfile && chown 999:999 /etc/mongo-keyfile && exec docker-entrypoint.sh mongod --replSet rs0 --keyFile /etc/mongo-keyfile --bind_ip_all'; \
	fi

db-down:
	@if $(DOCKER) compose version >/dev/null 2>&1; then \
		$(DOCKER) compose stop; \
	else \
		$(DOCKER) stop mongo-rift-ledger 2>/dev/null || true; \
	fi

db-nuke:
	@echo "[INFO] Eliminando contenedor y volumen de MongoDB..."
	@if $(DOCKER) compose version >/dev/null 2>&1; then \
		$(DOCKER) compose down -v --remove-orphans; \
	else \
		$(DOCKER) rm -f mongo-rift-ledger 2>/dev/null || true; \
		$(DOCKER) volume rm mongo_rift_ledger_data 2>/dev/null || true; \
	fi
	@echo "[OK] Contenedor y volumen de MongoDB eliminados."

init-db: setup
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/init_db.py

bootstrap: db-up setup init-db
	@echo "[OK] Infraestructura base lista (Docker MongoDB 8 rs0 + .venv + esquema + admin RBAC)."

pelado: bootstrap
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/init_db.py --reset
	@echo "[OK] Proyecto listo en modo PELADO (0 registros en la base de datos)."
	@echo "     Ejecuta 'make run' y sincroniza campeones u objetos cuando gustes desde la app."

sync-campeones: setup
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/sync_campeones_ddragon.py

sync-objetos: setup
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/sync_objetos_ddragon.py

seed-2026: setup
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/cargar_seed_2026.py

instalar: bootstrap
	@echo ""
	@echo "============================================================================"
	@echo "  Infraestructura lista. Elige el estado inicial de la base de datos:"
	@echo "    [1] Programa PELADO (vacío, sin datos hasta que tú los cargues)"
	@echo "    [2] Datos oficiales de la temporada 2026 (data/seed_2026.json +"
	@echo "        Riot API campeones/objetos, 16 regiones, 73 equipos, 306 jugadores)"
	@echo "============================================================================"
	@printf "Selecciona una opción [1/2]: "; \
	read opcion; \
	case "$$opcion" in \
		1) \
			MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/init_db.py --reset; \
			echo "[OK] Listo en modo PELADO. Inicia la app con: make run"; \
			;; \
		2) \
			MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/cargar_seed_2026.py; \
			echo "[OK] Temporada oficial 2026 cargada. Inicia la app con: make run"; \
			;; \
		*) \
			echo "[AVISO] Opción no reconocida ('$$opcion'). La base quedó en estado base."; \
			echo "        Puedes elegir luego con 'make pelado' o 'make seed-2026'."; \
			;; \
	esac

analitica: setup
	MONGO_URI="$(MONGO_URI)" DB_NAME="$(DB_NAME)" $(PYTHON) scripts/consultas_avanzadas.py

run: setup
	DB_NAME="$(DB_NAME)" $(STREAMLIT) run src/app.py

docs:
	@mkdir -p doc/pdf /tmp/rift-ledger-latex
	@for base in RiftLedger_Documentacion_Tecnica.tex RiftLedger_Manual_de_Usuario.tex; do \
		echo "[INFO] Compilando $$base -> doc/pdf/$${base%.tex}.pdf ..."; \
		(cd doc/latex && latexmk -interaction=nonstopmode "$$base" >/dev/null); \
	done
	@echo "[OK] PDFs públicos generados en doc/pdf/ (auxiliares aislados en /tmp/rift-ledger-latex)."

docs-guia:
	@mkdir -p doc/pdf /tmp/rift-ledger-latex
	@echo "[INFO] Compilando RiftLedger_Guia_Tecnica_Completa.tex -> doc/pdf/RiftLedger_Guia_Tecnica_Completa.pdf ..."
	@(cd doc/latex && latexmk -interaction=nonstopmode "RiftLedger_Guia_Tecnica_Completa.tex" >/dev/null)
	@echo "[OK] Guía Técnica Completa generada en doc/pdf/."

clean:
	rm -rf $(VENV) __pycache__ src/__pycache__ src/ui/__pycache__ scripts/__pycache__ .pytest_cache

clean-all: db-nuke clean
	@echo "[OK] Entorno limpiado por completo (Docker, volumen de BD, .venv y cachés)."
