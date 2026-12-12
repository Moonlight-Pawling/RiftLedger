"""Motor de renderizado HTML/CSS para brackets de torneos y tablas de Draft 5v5.

Genera documentos HTML autocontenidos (sin JavaScript externo) que Streamlit
embebe vía ``components.html()`` con escape sistemático contra XSS (``html.escape``)
y estilos oscuros adaptados a los 6 formatos competitivos soportados.
"""

import html


BASE_CSS = """
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: radial-gradient(circle at 50% 25%, #0c2263 0%, #061031 55%, #03081a 100%);
    color: #eef4ff;
    font-family: 'Segoe UI', system-ui, -apple-system, Roboto, sans-serif;
    padding: 16px 18px 22px 18px;
    overflow-x: auto;
  }
  .board {
    min-width: 980px;
    border: 1px solid rgba(0, 212, 255, 0.22);
    border-radius: 10px;
    background: linear-gradient(180deg, rgba(6, 16, 49, 0.94) 0%, rgba(3, 9, 28, 0.98) 100%);
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
    overflow: hidden;
  }
  .banner {
    text-align: center;
    padding: 16px 20px 10px 20px;
    background: linear-gradient(180deg, #0b1c52 0%, #07143b 100%);
  }
  .banner-title {
    font-size: 26px;
    font-weight: 900;
    letter-spacing: 2.5px;
    text-transform: uppercase;
    color: #ffffff;
    text-shadow: 0 2px 14px rgba(0, 212, 255, 0.35);
  }
  .banner-bar {
    margin-top: 10px;
    padding: 6px 14px;
    background: linear-gradient(90deg, rgba(0, 120, 255, 0.15) 0%, rgba(0, 195, 255, 0.45) 50%, rgba(0, 224, 255, 0.85) 100%);
    border-top: 1px solid rgba(0, 212, 255, 0.45);
    border-bottom: 1px solid rgba(0, 212, 255, 0.45);
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: #f4fbff;
    text-align: center;
  }
  .stage-body {
    padding: 18px 16px 20px 16px;
  }
  .columns {
    display: flex;
    gap: 16px;
    align-items: stretch;
  }
  .col {
    flex: 1;
    min-width: 155px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 14px;
    position: relative;
  }
  .col:not(:last-child)::after {
    content: "";
    position: absolute;
    right: -9px;
    top: 14%;
    bottom: 14%;
    width: 1px;
    background: linear-gradient(180deg, transparent, rgba(0, 212, 255, 0.35), transparent);
  }
  .group-box {
    background: rgba(7, 17, 46, 0.92);
    border: 1px solid rgba(110, 168, 255, 0.25);
    border-radius: 5px;
    overflow: hidden;
  }
  .group-hdr {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 5px 8px;
    background: rgba(14, 34, 86, 0.9);
    border-bottom: 1px solid rgba(0, 212, 255, 0.22);
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.9px;
    text-transform: uppercase;
    color: #b7d5ff;
  }
  .group-hdr .rec {
    color: #00e0ff;
    font-weight: 900;
  }
  .match-row {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: 6px;
    padding: 7px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    background: rgba(5, 12, 34, 0.85);
    font-size: 12px;
  }
  .match-row:last-child { border-bottom: none; }
  .team {
    display: flex;
    align-items: center;
    gap: 5px;
    font-weight: 700;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .team.right { justify-content: flex-end; text-align: right; }
  .team.win { color: #ffffff; }
  .team.loss { color: #6e7fa3; font-weight: 500; }
  .team.pending { color: #c7d6f5; }
  .score {
    display: inline-block;
    min-width: 18px;
    text-align: center;
    padding: 1px 4px;
    border-radius: 3px;
    font-size: 11px;
    font-weight: 800;
    background: rgba(255, 255, 255, 0.08);
    color: #9ab2db;
  }
  .team.win .score {
    background: rgba(0, 212, 255, 0.22);
    color: #00e5ff;
    border: 1px solid rgba(0, 212, 255, 0.45);
  }
  .vs {
    font-size: 10px;
    font-weight: 900;
    color: #7c96c7;
    letter-spacing: 0.8px;
  }
  .empty-slot {
    text-align: center;
    padding: 8px 6px;
    font-size: 11px;
    font-weight: 800;
    color: #4b618f;
    letter-spacing: 1px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  }
  .empty-slot:last-child { border-bottom: none; }
  .status-box {
    border-radius: 5px;
    overflow: hidden;
    border: 1px solid rgba(0, 212, 255, 0.35);
    background: rgba(5, 13, 35, 0.92);
  }
  .status-box.elim {
    border-color: rgba(255, 77, 109, 0.38);
  }
  .status-box.champ {
    border-color: rgba(255, 209, 102, 0.75);
    box-shadow: 0 0 18px rgba(255, 209, 102, 0.2);
  }
  .status-hdr {
    display: flex;
    justify-content: space-between;
    padding: 5px 8px;
    font-size: 10px;
    font-weight: 900;
    letter-spacing: 1px;
    text-transform: uppercase;
  }
  .status-hdr.adv {
    background: linear-gradient(90deg, #00b4d8 0%, #00f0ff 100%);
    color: #031226;
  }
  .status-hdr.elim {
    background: linear-gradient(90deg, #3c1224 0%, #681a34 100%);
    color: #ffb3c1;
  }
  .status-hdr.champ {
    background: linear-gradient(90deg, #d99b00 0%, #ffd166 100%);
    color: #1f1300;
  }
  .status-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    padding: 8px;
    justify-content: center;
    min-height: 36px;
    align-items: center;
  }
  .pill {
    padding: 3px 8px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.5px;
    background: rgba(0, 212, 255, 0.14);
    border: 1px solid rgba(0, 212, 255, 0.4);
    color: #e6fbff;
  }
  .pill.elim {
    background: rgba(255, 77, 109, 0.12);
    border-color: rgba(255, 77, 109, 0.35);
    color: #ff9eb0;
    text-decoration: line-through;
  }
  .pill.champ {
    background: rgba(255, 209, 102, 0.18);
    border-color: rgba(255, 209, 102, 0.65);
    color: #ffe8a3;
    font-size: 13px;
    padding: 5px 12px;
  }
  .pill.muted {
    background: rgba(255, 255, 255, 0.05);
    border-color: rgba(255, 255, 255, 0.1);
    color: #6b7fa8;
  }
  .bracket-section-title {
    font-size: 11px;
    font-weight: 900;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: #00d4ff;
    margin: 4px 0 8px 2px;
  }
  .bracket-section-title.lower { color: #ff8fa3; margin-top: 16px; }
  .groups-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 16px;
  }
  table.standings {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }
  table.standings th {
    text-align: left;
    padding: 6px 8px;
    font-size: 10px;
    text-transform: uppercase;
    color: #8cb0e8;
    background: rgba(14, 34, 86, 0.75);
    border-bottom: 1px solid rgba(0, 212, 255, 0.2);
  }
  table.standings td {
    padding: 7px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  }
  .badge {
    display: inline-block;
    padding: 2px 6px;
    border-radius: 3px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.6px;
  }
  .badge.adv { background: rgba(0, 212, 255, 0.2); color: #00e5ff; border: 1px solid rgba(0, 212, 255, 0.45); }
  .badge.elim { background: rgba(255, 77, 109, 0.16); color: #ff8fa3; border: 1px solid rgba(255, 77, 109, 0.35); }
  .badge.play { background: rgba(255, 255, 255, 0.08); color: #b7c8eb; }
  .legend {
    display: flex;
    gap: 16px;
    justify-content: flex-end;
    padding: 8px 16px 12px 16px;
    font-size: 11px;
    color: #8fa6d4;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
  }
  tr.cutoff-row td {
    border-bottom: 2px solid #00e5ff !important;
  }
  .weeks-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 12px;
    margin-top: 16px;
  }
  .draft-map-card {
    background: rgba(7, 17, 46, 0.94);
    border: 1px solid rgba(0, 212, 255, 0.25);
    border-radius: 7px;
    margin-bottom: 14px;
    overflow: hidden;
  }
  .draft-map-hdr {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 7px 12px;
    background: linear-gradient(90deg, rgba(14, 34, 86, 0.95) 0%, rgba(10, 48, 102, 0.95) 100%);
    border-bottom: 1px solid rgba(0, 212, 255, 0.28);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
    text-transform: uppercase;
  }
  .draft-sides {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    padding: 10px 12px;
  }
  .draft-side {
    background: rgba(4, 10, 30, 0.85);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 5px;
    padding: 8px;
  }
  .draft-side.win-side {
    border-color: rgba(0, 229, 255, 0.45);
    box-shadow: inset 0 0 12px rgba(0, 212, 255, 0.09);
  }
  .draft-side-hdr {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    padding-bottom: 5px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    font-size: 12px;
    font-weight: 800;
  }
  .draft-pick-row {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 4px 4px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.04);
  }
  .draft-pick-row:last-child { border-bottom: none; }
  .champ-thumb {
    width: 34px;
    height: 34px;
    border-radius: 5px;
    border: 1px solid rgba(0, 212, 255, 0.45);
    object-fit: cover;
    background: #08122e;
    flex-shrink: 0;
  }
  .role-pill {
    display: inline-block;
    min-width: 44px;
    text-align: center;
    padding: 2px 5px;
    border-radius: 3px;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    background: rgba(0, 212, 255, 0.14);
    color: #7eeeff;
    border: 1px solid rgba(0, 212, 255, 0.25);
  }
  .pick-meta {
    display: flex;
    flex-direction: column;
    line-height: 1.25;
    min-width: 92px;
    flex: 1;
  }
  .pick-champ {
    font-size: 12px;
    font-weight: 800;
    color: #f3f7ff;
  }
  .pick-player {
    font-size: 11px;
    color: #93add9;
  }
  .build-strip {
    display: flex;
    align-items: center;
    gap: 3px;
    margin-left: auto;
    flex-shrink: 0;
  }
  .item-slot {
    width: 24px;
    height: 24px;
    border-radius: 3px;
    border: 1px solid rgba(140, 176, 232, 0.4);
    background: rgba(6, 15, 38, 0.92);
    object-fit: cover;
    display: inline-block;
    flex-shrink: 0;
  }
  .item-slot.empty {
    border-style: dashed;
    border-color: rgba(140, 176, 232, 0.16);
  }
  .trinket-sep {
    width: 1px;
    height: 18px;
    background: rgba(255, 209, 102, 0.38);
    margin: 0 2px;
  }
  .item-slot.trinket {
    border-radius: 50%;
    border-color: rgba(255, 209, 102, 0.78);
  }
  .item-slot.trinket.empty {
    border-style: dashed;
    border-color: rgba(255, 209, 102, 0.25);
  }
  .fd-pill {
    display: inline-block;
    margin-left: 4px;
    padding: 1px 4px;
    border-radius: 3px;
    font-size: 8px;
    font-weight: 800;
    letter-spacing: 0.4px;
    background: rgba(255, 209, 102, 0.16);
    color: #ffd166;
    border: 1px solid rgba(255, 209, 102, 0.45);
    vertical-align: middle;
  }
</style>
"""


def _esc(val) -> str:
    """Escapa texto arbitrario para prevenir inyección HTML/XSS dentro del componente."""
    return html.escape(str(val or ""))


def _render_match_row(s: dict) -> str:
    """Renderiza una fila de enfrentamiento ``Equipo A [score] VS [score] Equipo B`` con badge FD."""
    a_acr = _esc(s["equipo_a_acronimo"])
    b_acr = _esc(s["equipo_b_acronimo"])
    a_nom = _esc(s["equipo_a_nombre"])
    b_nom = _esc(s["equipo_b_nombre"])
    if s.get("estado") == "finalizada" and s.get("ganador_id"):
        a_win = s["ganador_id"] == s["equipo_a_id"]
        cls_a = "win" if a_win else "loss"
        cls_b = "win" if not a_win else "loss"
        sc_a = f"<span class='score'>{s['score_a']}</span>"
        sc_b = f"<span class='score'>{s['score_b']}</span>"
    else:
        cls_a = cls_b = "pending"
        sc_a = sc_b = "<span class='score'>-</span>"

    fd_tag = "<span class='fd-pill' title='Fearless Draft activo'>FD</span>" if s.get("fearless_draft") else ""
    return (
        "<div class='match-row'>"
        f"<div class='team {cls_a}' title='{a_nom}'><span>{a_acr}</span>{sc_a}</div>"
        f"<div class='vs'>VS{fd_tag}</div>"
        f"<div class='team right {cls_b}' title='{b_nom}'>{sc_b}<span>{b_acr}</span></div>"
        "</div>"
    )


def _render_round_box(titulo: str, sub: str, series: list[dict], min_slots: int = 1) -> str:
    """Renderiza una caja de ronda con sus series y placeholders vacíos hasta ``min_slots``."""
    rows = [_render_match_row(s) for s in series]
    while len(rows) < min_slots:
        rows.append("<div class='empty-slot'>VS</div>")
    return (
        "<div class='group-box'>"
        f"<div class='group-hdr'><span>{_esc(titulo)}</span><span class='rec'>{_esc(sub)}</span></div>"
        + "".join(rows)
        + "</div>"
    )


def _render_status_box(titulo: str, sub: str, equipos: list[dict], tipo: str = "adv") -> str:
    """Renderiza una caja de estado (AVANZA, ELIMINADO o CAMPEÓN) con badges de equipos."""
    box_cls = "status-box" if tipo == "adv" else f"status-box {tipo}"
    hdr_cls = f"status-hdr {tipo}"
    pill_cls = "pill" if tipo == "adv" else f"pill {tipo}"
    if equipos:
        pills = "".join(
            f"<span class='{pill_cls}' title='{_esc(e['nombre'])}'>{_esc(e['acronimo'])}</span>"
            for e in equipos
        )
    else:
        pills = "<span class='pill muted'>Por definir</span>"
    return (
        f"<div class='{box_cls}'>"
        f"<div class='{hdr_cls}'><span>{_esc(titulo)}</span><span>{_esc(sub)}</span></div>"
        f"<div class='status-list'>{pills}</div>"
        "</div>"
    )


def _agrupar_por_ronda(series: list[dict]) -> dict[str, list[dict]]:
    """Agrupa las series de una fase preservando su orden de inserción por nombre de ronda."""
    mapa: dict[str, list[dict]] = {}
    for s in series:
        mapa.setdefault(s["ronda"], []).append(s)
    return mapa


def _render_swiss(fase: dict, estado: dict) -> tuple[str, int]:
    """Construye el tablero de 6 columnas del formato Swiss Stage (0-0 hasta 3-2 / 2-3)."""
    por_ronda = _agrupar_por_ronda(fase.get("series") or [])
    bloques = estado["bloques_swiss"]

    # Columna 1: Ronda 1 (0-0)
    col1 = _render_round_box("RONDA 1 · Bo1", "(0-0)", por_ronda.get("0-0", []), min_slots=4)

    # Columna 2: (1-0) y (0-1)
    col2 = (
        _render_round_box("RONDA 2 · Bo1", "(1-0)", por_ronda.get("1-0", []), min_slots=2)
        + _render_round_box("RONDA 2 · Bo1", "(0-1)", por_ronda.get("0-1", []), min_slots=2)
    )

    # Columna 3: (2-0), (1-1), (0-2)
    col3 = (
        _render_round_box("RONDA 3 · Bo3", "(2-0)", por_ronda.get("2-0", []), min_slots=2)
        + _render_round_box("RONDA 3 · Bo1", "(1-1)", por_ronda.get("1-1", []), min_slots=2)
        + _render_round_box("RONDA 3 · Bo3", "(0-2)", por_ronda.get("0-2", []), min_slots=2)
    )

    # Columna 4: AVANZA (3-0), (2-1), (1-2), ELIMINADO (0-3)
    col4 = (
        _render_status_box("AVANZA", "3-0", bloques["avanzan_3_0"], "adv")
        + _render_round_box("RONDA 4 · Bo3", "(2-1)", por_ronda.get("2-1", []), min_slots=2)
        + _render_round_box("RONDA 4 · Bo3", "(1-2)", por_ronda.get("1-2", []), min_slots=2)
        + _render_status_box("ELIMINADO", "0-3", bloques["eliminados_0_3"], "elim")
    )

    # Columna 5: AVANZA (3-1), (2-2), ELIMINADO (1-3)
    col5 = (
        _render_status_box("AVANZA", "3-1", bloques["avanzan_3_1"], "adv")
        + _render_round_box("RONDA 5 · Bo3", "(2-2)", por_ronda.get("2-2", []), min_slots=2)
        + _render_status_box("ELIMINADO", "1-3", bloques["eliminados_1_3"], "elim")
    )

    # Columna 6: AVANZA (3-2) y ELIMINADO (2-3)
    col6 = (
        _render_status_box("AVANZA", "3-2", bloques["avanzan_3_2"], "adv")
        + _render_status_box("ELIMINADO", "2-3", bloques["eliminados_2_3"], "elim")
    )

    cuerpo = (
        "<div class='columns'>"
        f"<div class='col'>{col1}</div>"
        f"<div class='col'>{col2}</div>"
        f"<div class='col'>{col3}</div>"
        f"<div class='col'>{col4}</div>"
        f"<div class='col'>{col5}</div>"
        f"<div class='col'>{col6}</div>"
        "</div>"
    )
    return cuerpo, 740


def _render_single_elim(fase: dict, estado: dict) -> tuple[str, int]:
    """Construye el bracket de eliminación directa (Cuartos → Semifinales → Gran Final)."""
    por_ronda = _agrupar_por_ronda(fase.get("series") or [])
    campeon_list = [estado["campeon"]] if estado.get("campeon") else []

    qf_series = por_ronda.get("Cuartos de Final", [])
    sf_series = por_ronda.get("Semifinales", [])
    gf_series = por_ronda.get("Gran Final", [])

    mostrar_qf = bool(qf_series) or (not sf_series and not gf_series)

    cols = []
    if mostrar_qf:
        cols.append(_render_round_box("CUARTOS DE FINAL · Bo5", "CF", qf_series, min_slots=4))
    cols.append(_render_round_box("SEMIFINALES · Bo5", "SF", sf_series, min_slots=2))
    cols.append(_render_round_box("GRAN FINAL · Bo5", "FINAL", gf_series, min_slots=1))
    cols.append(
        _render_status_box("CAMPEÓN", "1.°", campeon_list, "champ")
        + _render_status_box("ELIMINADO", "FUERA", estado["eliminados"], "elim")
    )

    cuerpo = "<div class='columns'>" + "".join(f"<div class='col'>{c}</div>" for c in cols) + "</div>"
    return cuerpo, 480 if mostrar_qf else 390


def _render_double_elim(fase: dict, estado: dict, es_playin: bool = False) -> tuple[str, int]:
    """Construye el bracket de doble eliminación (Llave Superior e Inferior) o Play-In."""
    por_ronda = _agrupar_por_ronda(fase.get("series") or [])

    if es_playin:
        playin_final = por_ronda.get("Play-In Final", [])
        col_pf = (
            f"<div class='col'>{_render_round_box('FINAL PLAY-IN · Bo5', 'CLASIF.', playin_final, min_slots=1)}</div>"
            if playin_final
            else ""
        )
        upper = (
            "<div class='bracket-section-title'>LLAVE SUPERIOR (PLAY-IN)</div>"
            "<div class='columns'>"
            f"<div class='col'>{_render_round_box('RONDA 1 SUP. · Bo5', 'SUP-R1', por_ronda.get('Upper R1', []), min_slots=2)}</div>"
            f"<div class='col'>{_render_round_box('FINAL SUPERIOR · Bo5', 'SUP-FIN', por_ronda.get('Upper Final', []), min_slots=1)}</div>"
            f"{col_pf}"
            f"<div class='col'>{_render_status_box('AVANZA', 'FASE PRINCIPAL', estado['avanzan'], 'adv')}</div>"
            "</div>"
        )
        lower = (
            "<div class='bracket-section-title lower'>LLAVE INFERIOR (ELIMINACIÓN)</div>"
            "<div class='columns'>"
            f"<div class='col'>{_render_round_box('RONDA 1 INF. · Bo5', 'INF-R1', por_ronda.get('Lower R1', []), min_slots=1)}</div>"
            f"<div class='col'>{_render_round_box('FINAL INFERIOR · Bo5', 'INF-FIN', por_ronda.get('Lower Final', []), min_slots=1)}</div>"
            f"<div class='col'>{_render_status_box('ELIMINADO', 'FUERA', estado['eliminados'], 'elim')}</div>"
            "</div>"
        )
        return upper + lower, 560

    campeon_list = [estado["campeon"]] if estado.get("campeon") else []
    upper = (
        "<div class='bracket-section-title'>LLAVE SUPERIOR</div>"
        "<div class='columns'>"
        f"<div class='col'>{_render_round_box('RONDA 1 SUP. · Bo5', 'SUP-R1', por_ronda.get('Upper R1', []), min_slots=4)}</div>"
        f"<div class='col'>{_render_round_box('SEMIFINALES SUP.', 'SUP-SF', por_ronda.get('Upper Semifinals', []), min_slots=2)}</div>"
        f"<div class='col'>{_render_round_box('FINAL SUPERIOR', 'SUP-FIN', por_ronda.get('Upper Final', []), min_slots=1)}</div>"
        f"<div class='col'>{_render_round_box('GRAN FINAL · Bo5', 'FINAL', por_ronda.get('Gran Final', []), min_slots=1)}</div>"
        f"<div class='col'>{_render_status_box('CAMPEÓN', '1.°', campeon_list, 'champ')}</div>"
        "</div>"
    )
    lower = (
        "<div class='bracket-section-title lower'>LLAVE INFERIOR (ELIMINACIÓN)</div>"
        "<div class='columns'>"
        f"<div class='col'>{_render_round_box('RONDA 1 INF.', 'INF-R1', por_ronda.get('Lower R1', []), min_slots=2)}</div>"
        f"<div class='col'>{_render_round_box('RONDA 2 INF.', 'INF-R2', por_ronda.get('Lower R2', []), min_slots=2)}</div>"
        f"<div class='col'>{_render_round_box('SEMIFINALES INF.', 'INF-SF', por_ronda.get('Lower Semifinals', []), min_slots=1)}</div>"
        f"<div class='col'>{_render_round_box('FINAL INFERIOR', 'INF-FIN', por_ronda.get('Lower Final', []), min_slots=1)}</div>"
        f"<div class='col'>{_render_status_box('ELIMINADO', 'FUERA', estado['eliminados'], 'elim')}</div>"
        "</div>"
    )
    return upper + lower, 740


def _render_grupos(fase: dict, estado: dict) -> tuple[str, int]:
    """Construye la cuadrícula de tablas de posiciones y series por grupo."""
    standings = estado["standings_grupos"]
    por_ronda = _agrupar_por_ronda(fase.get("series") or [])

    if not standings:
        cuerpo = "<div class='empty-slot'>Aún no hay equipos ni partidas registradas en esta fase de grupos.</div>"
        return cuerpo, 260

    tarjetas = []
    for g_nombre, tabla in standings.items():
        filas_html = []
        for idx, fila in enumerate(tabla, start=1):
            est_g = fila.get("estado_grupo", "EN JUEGO")
            b_cls = "adv" if est_g == "AVANZA" else ("elim" if est_g == "ELIMINADO" else "play")
            dif = fila.get("dif", 0)
            dif_str = f"+{dif}" if dif > 0 else str(dif)
            filas_html.append(
                "<tr>"
                f"<td><strong>{idx}°</strong></td>"
                f"<td><strong>{_esc(fila['acronimo'])}</strong> <span style='color:#7d94be;font-size:11px;'>{_esc(fila['nombre'])}</span></td>"
                f"<td><strong>{fila['wins']}-{fila['losses']}</strong></td>"
                f"<td>{dif_str}</td>"
                f"<td><span class='badge {b_cls}'>{_esc(est_g)}</span></td>"
                "</tr>"
            )
        series_g = por_ronda.get(g_nombre, [])
        series_html = "".join(_render_match_row(s) for s in series_g)
        tarjetas.append(
            "<div class='group-box'>"
            f"<div class='group-hdr'><span>{_esc(g_nombre)}</span><span class='rec'>POSICIONES</span></div>"
            "<table class='standings'>"
            "<thead><tr><th>#</th><th>Equipo</th><th>V-D</th><th>Dif</th><th>Estado</th></tr></thead>"
            f"<tbody>{''.join(filas_html)}</tbody>"
            "</table>"
            + (
                f"<div class='group-hdr' style='border-top:1px solid rgba(0,212,255,0.2);'><span>SERIES</span><span class='rec'>{len(series_g)}</span></div>{series_html}"
                if series_g
                else ""
            )
            + "</div>"
        )

    cuerpo = f"<div class='groups-grid'>{''.join(tarjetas)}</div>"
    altura = 360 + min(340, max(len(t) for t in standings.values()) * 32)
    return cuerpo, altura


def _render_liga_round_robin(fase: dict, estado: dict) -> tuple[str, int]:
    """Construye la tabla general Round Robin con línea de corte a Playoffs y calendario por jornada."""
    tabla = estado.get("standings_liga") or []
    cupos = estado.get("cupos_playoffs") or fase.get("cupos_playoffs") or 6
    modalidad = fase.get("modalidad_liga") or "Single Round Robin"
    modalidad_es = (
        "Todos contra todos (1 vuelta)"
        if modalidad == "Single Round Robin"
        else ("Todos contra todos (2 vueltas)" if modalidad == "Double Round Robin" else modalidad)
    )
    por_ronda = _agrupar_por_ronda(fase.get("series") or [])

    if not tabla:
        cuerpo = "<div class='empty-slot'>Aún no hay equipos ni series registradas en esta liga.</div>"
        return cuerpo, 260

    filas_html = []
    for idx, fila in enumerate(tabla, start=1):
        est_l = fila.get("estado_liga", "EN JUEGO")
        b_cls = "adv" if est_l == "CLASIFICA" else ("elim" if est_l == "ELIMINADO" else "play")
        dif = fila.get("dif", 0)
        dif_str = f"+{dif}" if dif > 0 else str(dif)
        row_cls = " class='cutoff-row'" if idx == cupos and idx < len(tabla) else ""
        filas_html.append(
            f"<tr{row_cls}>"
            f"<td><strong>{idx}°</strong></td>"
            f"<td><strong>{_esc(fila['acronimo'])}</strong> "
            f"<span style='color:#7d94be;font-size:11px;'>{_esc(fila['nombre'])}</span></td>"
            f"<td><strong>{fila['wins']}-{fila['losses']}</strong></td>"
            f"<td>{fila['mapas_f']}-{fila['mapas_c']}</td>"
            f"<td>{dif_str}</td>"
            f"<td><span class='badge {b_cls}'>{_esc(est_l)}</span></td>"
            "</tr>"
        )

    tabla_box = (
        "<div class='group-box'>"
        f"<div class='group-hdr'>"
        f"<span>TABLA GENERAL · {_esc(modalidad_es)}</span>"
        f"<span class='rec'>TOP {cupos} AVANZAN A PLAYOFFS</span>"
        "</div>"
        "<table class='standings'>"
        "<thead><tr><th>#</th><th>Equipo</th><th>Series (V-D)</th><th>Mapas</th><th>Dif</th><th>Estado</th></tr></thead>"
        f"<tbody>{''.join(filas_html)}</tbody>"
        "</table>"
        "</div>"
    )

    semanas_html = ""
    if por_ronda:
        tarjetas_sem = []
        for ronda_nom, s_list in por_ronda.items():
            rows = "".join(_render_match_row(s) for s in s_list)
            tarjetas_sem.append(
                "<div class='group-box'>"
                f"<div class='group-hdr'><span>{_esc(ronda_nom)}</span><span class='rec'>{len(s_list)} SERIES</span></div>"
                f"{rows}"
                "</div>"
            )
        semanas_html = (
            "<div class='bracket-section-title' style='margin-top:16px;'>CALENDARIO Y RESULTADOS POR JORNADA</div>"
            f"<div class='weeks-grid'>{''.join(tarjetas_sem)}</div>"
        )

    cuerpo = tabla_box + semanas_html
    filas_sem = (len(por_ronda) + 3) // 4 if por_ronda else 0
    altura = 260 + len(tabla) * 34 + (filas_sem * 195 if filas_sem else 0)
    return cuerpo, min(altura, 1280)


def renderizar_fase_html(torneo: dict, fase: dict, estado: dict) -> tuple[str, int]:
    """
    Genera el HTML completo y altura sugerida (px) para visualizar el avance/eliminación
    de una fase en Streamlit al estilo visual oficial de LoL Esports.
    """
    tipo = fase["tipo"]
    if tipo == "Liga (Round Robin)":
        cuerpo, altura = _render_liga_round_robin(fase, estado)
    elif tipo == "Swiss Stage":
        cuerpo, altura = _render_swiss(fase, estado)
    elif tipo == "Playoffs (Eliminación Directa)":
        cuerpo, altura = _render_single_elim(fase, estado)
    elif tipo == "Playoffs (Doble Eliminación)":
        cuerpo, altura = _render_double_elim(fase, estado, es_playin=False)
    elif tipo == "Play-In":
        cuerpo, altura = _render_double_elim(fase, estado, es_playin=True)
    else:
        cuerpo, altura = _render_grupos(fase, estado)

    subtitulo = f"{fase['nombre']} — {tipo}"
    if tipo == "Liga (Round Robin)" and fase.get("cupos_playoffs"):
        subtitulo += f" · TOP {fase['cupos_playoffs']} A PLAYOFFS"
    if torneo.get("parche"):
        subtitulo += f" · PARCHE {torneo['parche']}"

    doc_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        + BASE_CSS
        + "</head><body><div class='board'>"
        + "<div class='banner'>"
        + f"<div class='banner-title'>{_esc(torneo['nombre'])}</div>"
        + f"<div class='banner-bar'>{_esc(subtitulo)}</div>"
        + "</div>"
        + f"<div class='stage-body'>{cuerpo}</div>"
        + "<div class='legend'>"
        + "<span><strong style='color:#00e5ff;'>■ AVANZA / CLASIFICA</strong> Clasifica a la siguiente fase</span>"
        + "<span><strong style='color:#ff8fa3;'>■ ELIMINADO</strong> Eliminado del torneo</span>"
        + "<span><strong style='color:#ffd166;'>■ CAMPEÓN</strong> Campeón del torneo</span>"
        + "<span><span class='fd-pill'>FD</span> Enfrentamiento con Fearless Draft</span>"
        + "</div>"
        + "</div></body></html>"
    )
    return doc_html, altura


_ROL_CORTO = {
    "Top Laner": "TOP",
    "Jungler": "JNG",
    "Mid Laner": "MID",
    "ADCarry": "ADC",
    "Support": "SUP",
}


def renderizar_draft_serie_html(serie: dict, fearless_draft: bool | None = None) -> tuple[str, int]:
    """
    Renderiza en HTML los mapas jugados de una serie con los 10 campeones (miniaturas oficiales
    de Riot Data Dragon), posiciones y alias de los jugadores en cada partida.
    """
    partidas = sorted(serie.get("partidas") or [], key=lambda x: x["numero_mapa"])
    es_fearless = (
        bool(fearless_draft)
        if fearless_draft is not None
        else bool(serie.get("fearless_draft", False))
    )
    fecha_s = serie.get("fecha")
    fecha_txt = f" · {fecha_s.strftime('%Y-%m-%d')}" if hasattr(fecha_s, "strftime") else ""
    titulo_serie = (
        f"{serie['equipo_a_acronimo']} {serie['score_a']} - {serie['score_b']} {serie['equipo_b_acronimo']}"
        f" · {serie['ronda']} ({serie['formato']}){fecha_txt}"
    )
    sub = "SELECCIÓN DE CAMPEONES POR MAPA"
    if es_fearless:
        sub += " · FEARLESS DRAFT ACTIVO (SIN REPETIDOS EN LA SERIE)"
    else:
        sub += " · DRAFT ESTÁNDAR"

    if not partidas:
        cuerpo = "<div class='empty-slot'>Aún no se han registrado drafts de campeones para los mapas de esta serie.</div>"
        altura = 210
    else:
        tarjetas = []
        for p in partidas:
            gano_a = p["ganador_id"] == serie["equipo_a_id"]
            ganador_acr = serie["equipo_a_acronimo"] if gano_a else serie["equipo_b_acronimo"]

            def _build_html(pk: dict) -> str:
                objs = list(pk.get("objetos") or [])[:6]
                baratija = pk.get("baratija")
                celdas = []
                for idx in range(6):
                    if idx < len(objs):
                        o = objs[idx]
                        celdas.append(
                            f"<img class='item-slot' src='{_esc(o['miniatura_url'])}' "
                            f"alt='{_esc(o['nombre'])}' title='{_esc(o['nombre'])}' loading='lazy'/>"
                        )
                    else:
                        celdas.append("<span class='item-slot empty' title='Espacio de objeto vacío'></span>")
                celdas.append("<span class='trinket-sep'></span>")
                if isinstance(baratija, dict) and baratija.get("miniatura_url"):
                    celdas.append(
                        f"<img class='item-slot trinket' src='{_esc(baratija['miniatura_url'])}' "
                        f"alt='{_esc(baratija['nombre'])}' title='Baratija: {_esc(baratija['nombre'])}' loading='lazy'/>"
                    )
                else:
                    celdas.append(
                        "<span class='item-slot trinket empty' title='Sin baratija registrada'></span>"
                    )
                return "<div class='build-strip'>" + "".join(celdas) + "</div>"

            def _side_html(acr: str, nom: str, picks: list[dict], es_ganador: bool, lado_txt: str) -> str:
                rows = []
                for pk in picks:
                    rol_c = _ROL_CORTO.get(pk["posicion"], pk["posicion"][:3].upper())
                    rows.append(
                        "<div class='draft-pick-row'>"
                        f"<span class='role-pill'>{_esc(rol_c)}</span>"
                        f"<img class='champ-thumb' src='{_esc(pk['miniatura_url'])}' alt='{_esc(pk['campeon_nombre'])}' loading='lazy'/>"
                        "<div class='pick-meta'>"
                        f"<span class='pick-champ'>{_esc(pk['campeon_nombre'])}</span>"
                        f"<span class='pick-player'>{_esc(pk['jugador_alias'])}</span>"
                        "</div>"
                        f"{_build_html(pk)}"
                        "</div>"
                    )
                cls_side = "draft-side win-side" if es_ganador else "draft-side"
                badge = "<span class='badge adv'>VICTORIA</span>" if es_ganador else "<span class='badge play'>DERROTA</span>"
                return (
                    f"<div class='{cls_side}'>"
                    f"<div class='draft-side-hdr'>"
                    f"<span>{_esc(acr)} <span style='color:#7d94be;font-weight:500;font-size:11px;'>({_esc(lado_txt)})</span></span>"
                    f"{badge}"
                    "</div>"
                    + "".join(rows)
                    + "</div>"
                )

            side_a = _side_html(
                serie["equipo_a_acronimo"], serie["equipo_a_nombre"], p.get("draft_a") or [], gano_a, "Lado Azul"
            )
            side_b = _side_html(
                serie["equipo_b_acronimo"], serie["equipo_b_nombre"], p.get("draft_b") or [], not gano_a, "Lado Rojo"
            )
            tarjetas.append(
                "<div class='draft-map-card'>"
                f"<div class='draft-map-hdr'><span>MAPA {p['numero_mapa']}</span>"
                f"<span style='color:#00e5ff;'>GANADOR: {_esc(ganador_acr)}</span></div>"
                f"<div class='draft-sides'>{side_a}{side_b}</div>"
                "</div>"
            )

        cuerpo = "".join(tarjetas)
        altura = 165 + len(partidas) * 295

    doc_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        + BASE_CSS
        + "<style>.board { min-width: 820px; }</style>"
        + "</head><body><div class='board'>"
        + "<div class='banner'>"
        + f"<div class='banner-title' style='font-size:20px;'>{_esc(titulo_serie)}</div>"
        + f"<div class='banner-bar'>{_esc(sub)}</div>"
        + "</div>"
        + f"<div class='stage-body'>{cuerpo}</div>"
        + "</div></body></html>"
    )
    return doc_html, min(altura, 1450)

