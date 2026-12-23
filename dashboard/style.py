"""Colores, estilos y tablas de cronometraje en HTML."""
from html import escape

import pandas as pd

SURFACE = '#20242b'
TEXT = '#f1f3f5'
MUTED = '#a9b2bd'
# En los monitores de F1 el morado marca el mejor tiempo de todos; aquí significa solo eso.
BEST = '#b794f6'
DUEL = ('#4c9df0', '#f08a45')
UNKNOWN_TEAM = '#8b949e'

COMPOUNDS = {
    'SOFT': ('Blando', '#ec5558'),
    'MEDIUM': ('Medio', '#e8b20e'),
    'HARD': ('Duro', '#e6e8ea'),
    'INTERMEDIATE': ('Intermedio', '#2fa84f'),
    'WET': ('Lluvia', '#4c9df0'),
}
UNKNOWN_COMPOUND = ('Sin dato', '#59626e')

CSS = f"""
<style>
.tower-scroll {{ overflow-x: auto; }}
table.tower {{ width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }}
.tower th {{ color: {MUTED}; font-weight: 400; font-size: .85rem; text-align: left; padding: .3rem .6rem; }}
.tower td {{ padding: .3rem .6rem; border-top: 1px solid #343b46; white-space: nowrap; }}
.tower th.num, .tower td.num {{ text-align: right; }}
.tower .pos {{ font-family: 'Saira Condensed', sans-serif; font-weight: 700; font-size: 1.25rem;
  text-align: right; width: 2.2rem; }}
.tower .driver {{ border-left: 5px solid var(--team); padding-left: .7rem; font-weight: 600; }}
.tower .muted {{ color: {MUTED}; }}
.tower .best {{ color: {BEST}; font-weight: 600; }}
.tower td.stints {{ width: 55%; min-width: 340px; }}
.stint-row {{ display: flex; gap: 2px; height: 1.25rem; }}
.stint-row span {{ border-radius: 3px; min-width: 0; overflow: hidden; text-align: center; color: #16191d;
  font-size: .8rem; font-weight: 600; line-height: 1.25rem; }}
.key {{ display: flex; flex-wrap: wrap; gap: .3rem 1.2rem; margin: .2rem 0 .6rem; color: {MUTED}; font-size: .9rem; }}
.key i {{ display: inline-block; width: .8rem; height: .8rem; border-radius: 3px; margin-right: .4rem;
  vertical-align: -1px; }}
.duel {{ display: grid; grid-template-columns: 5rem 1fr 5rem; gap: .2rem 1rem; align-items: center; max-width: 46rem;
  font-variant-numeric: tabular-nums; }}
.duel .name {{ font-weight: 600; font-size: 1.1rem; }}
.duel .names {{ grid-column: 1 / -1; display: flex; justify-content: space-between; margin-bottom: .4rem; }}
.duel .value {{ font-family: 'Saira Condensed', sans-serif; font-weight: 700; font-size: 1.9rem; line-height: 1.2; }}
.duel .right {{ text-align: right; }}
.duel .label {{ text-align: center; color: {MUTED}; font-size: .95rem; }}
.duel .bar {{ display: flex; gap: 2px; height: .5rem; }}
.duel .bar span {{ border-radius: 3px; }}
</style>
"""


def readable(colour):
    """Aclara el color de un equipo hasta que se distinga del fondo."""
    if not isinstance(colour, str) or len(colour) != 6:
        return UNKNOWN_TEAM
    rgb = [int(colour[i:i + 2], 16) for i in (0, 2, 4)]
    while _contrast(rgb) < 3.5:
        rgb = [min(255, channel + 8) for channel in rgb]
    return '#{:02x}{:02x}{:02x}'.format(*rgb)


def _luminance(rgb):
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(rgb):
    surface = _luminance([int(SURFACE[i:i + 2], 16) for i in (1, 3, 5)])
    return (_luminance(rgb) + 0.05) / (surface + 0.05)


def lap_time(seconds):
    if pd.isna(seconds):
        return ''
    minutes, rest = divmod(round(float(seconds) * 1000), 60000)
    return f'{minutes}:{rest / 1000:06.3f}'


def result_text(row):
    if row['is_dsq']:
        return 'Descalificado'
    if row['is_dns']:
        return 'No salió'
    if row['is_dnf']:
        return 'Abandono'
    if pd.notna(row['laps_behind_leader']):
        laps = int(row['laps_behind_leader'])
        return f"+{laps} vuelta{'s' if laps > 1 else ''}"
    if pd.isna(row['gap_to_leader_seconds']):
        return ''
    return f"+{row['gap_to_leader_seconds']:.3f}" if row['gap_to_leader_seconds'] > 0 else 'Ganador'


def _position(value):
    return '' if pd.isna(value) else str(int(value))


def _driver_cells(row, teams):
    team = escape(row['team_name'] or '')
    return (f'<td class="pos">{_position(row["finishing_position"])}</td>'
            f'<td class="driver" style="--team:{teams.get(row["team_name"], UNKNOWN_TEAM)}">'
            f'{escape(row["full_name"])}</td><td class="muted">{team}</td>')


def _table(head, rows):
    cells = ''.join(f'<th class="{css}">{label}</th>' for label, css in head)
    return f'<div class="tower-scroll"><table class="tower"><thead><tr>{cells}</tr></thead><tbody>{rows}</tbody></table></div>'


def race_tower(results, stints, teams):
    """Resultado de la carrera con la estrategia de neumáticos en la misma fila."""
    total = max([0, *stints['last_lap'].astype(int)])
    rows = ''
    for _, row in results.iterrows():
        points = '' if pd.isna(row['points']) or row['points'] == 0 else f"{row['points']:g}"
        rows += (f'<tr>{_driver_cells(row, teams)}<td class="num">{result_text(row)}</td>'
                 f'<td class="num">{points}</td>'
                 f'<td class="stints">{_stint_row(stints[stints["full_name"] == row["full_name"]], total)}</td></tr>')
    head = [('', 'num'), ('Piloto', ''), ('Equipo', ''), ('Diferencia', 'num'), ('Puntos', 'num'),
            (f'Neumáticos, vueltas 1 a {total}' if total else '', '')]
    return _compound_key(stints) + _table(head, rows)


def _stint_row(stints, total):
    parts, lap = '', 0
    for stint in stints.sort_values('first_lap').itertuples():
        if stint.first_lap - 1 > lap:
            parts += f'<span style="flex:{stint.first_lap - 1 - lap} 0 0"></span>'
        name, colour = COMPOUNDS.get(stint.tyre_compound, UNKNOWN_COMPOUND)
        laps = stint.last_lap - stint.first_lap + 1
        parts += (f'<span style="flex:{laps} 0 0;background:{colour}" title="{name}: vueltas {stint.first_lap} a '
                  f'{stint.last_lap} ({laps})">{laps if laps >= total / 12 else ""}</span>')
        lap = stint.last_lap
    if total > lap:
        parts += f'<span style="flex:{total - lap} 0 0"></span>'
    return f'<div class="stint-row">{parts}</div>'


def _compound_key(stints):
    used = set(stints['tyre_compound'])
    entries = [value for key, value in COMPOUNDS.items() if key in used]
    if any(key not in COMPOUNDS for key in used):
        entries.append(UNKNOWN_COMPOUND)
    return '<div class="key">' + ''.join(
        f'<span><i style="background:{colour}"></i>{name}</span>' for name, colour in entries) + '</div>'


def qualifying_tower(table, teams, race_name):
    best = {part: table[part].astype(float).min() for part in ('q1_seconds', 'q2_seconds', 'q3_seconds')}
    rows = ''
    for _, row in table.iterrows():
        times = ''.join(
            f'<td class="num{" best" if row[part] == fastest else ""}">{lap_time(row[part])}</td>'
            for part, fastest in best.items())
        gap = row['gap_to_pole']
        gap = '' if pd.isna(gap) else 'Pole' if _position(row['finishing_position']) == '1' else f'{gap:+.3f}'
        rows += (f'<tr>{_driver_cells(row, teams)}{times}<td class="num">{gap}</td>'
                 f'<td class="num">{_position(row["race_position"])}</td><td class="num">{_gained(row)}</td></tr>')
    return _table([('', 'num'), ('Piloto', ''), ('Equipo', ''), ('Q1', 'num'), ('Q2', 'num'), ('Q3', 'num'),
                   ('Diferencia', 'num'), (race_name, 'num'), ('Cambio', 'num')], rows)


def _gained(row):
    gained = row['positions_gained']
    if pd.isna(gained):
        return '<span class="muted">Sin clasificar</span>'
    if gained == 0:
        return '<span class="muted">Igual</span>'
    return f'{"▲" if gained > 0 else "▼"} {abs(int(gained))}'


def duel(first, second, rows):
    """Marcador cara a cara. rows: (etiqueta, valor de first, valor de second)."""
    html = (f'<div class="duel"><div class="names"><span class="name">{_chip(DUEL[0])}{escape(first)}</span>'
            f'<span class="name">{escape(second)} {_chip(DUEL[1])}</span></div>')
    for label, one, two in rows:
        html += (f'<div class="value">{one:g}</div><div><div class="label">{label}</div><div class="bar">'
                 f'<span style="flex:{one} 0 0;background:{DUEL[0]}"></span>'
                 f'<span style="flex:{two} 0 0;background:{DUEL[1]}"></span></div></div>'
                 f'<div class="value right">{two:g}</div>')
    return html + '</div>'


def _chip(colour):
    return f'<span class="key" style="display:inline"><i style="background:{colour}"></i></span>'
