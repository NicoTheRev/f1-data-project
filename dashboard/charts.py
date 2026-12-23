"""Gráficos de Altair."""
import altair as alt

from style import BEST, COMPOUNDS, DUEL, SURFACE

MAX_SERIES = 5
# Diferencia a pilotos del mismo equipo, que comparten color
DASHES = [[1, 0], [6, 4], [2, 3], [10, 3, 2, 3], [4, 2]]


def series_styles(names, team_of, teams):
    """Color del equipo para cada nombre y, si comparten equipo, un trazo distinto."""
    styles, used = {}, {}
    for name in names:
        team = team_of[name]
        styles[name] = (teams[team], DASHES[used.get(team, 0)])
        used[team] = used.get(team, 0) + 1
    return styles


def lines(df, entity, styles, x, y, details, segment=None):
    """Líneas por piloto o equipo. segment separa los tramos que no deben unirse."""
    names = list(styles)
    legend = alt.Legend(orient='top', columns=3, symbolType='stroke', symbolSize=300, symbolStrokeWidth=3)
    color = alt.Color(f'{entity}:N', title=None, sort=names, legend=legend,
                      scale=alt.Scale(domain=names, range=[styles[name][0] for name in names]))
    dash = alt.StrokeDash(f'{entity}:N', title=None, sort=names, legend=legend,
                          scale=alt.Scale(domain=names, range=[styles[name][1] for name in names]))
    base = alt.Chart(df).encode(x=x, y=y)
    hover = alt.selection_point(nearest=True, on='pointerover', fields=[x.shorthand.split(':')[0]],
                                empty=False, clear='pointerout')
    points = base.mark_circle(size=70, stroke=SURFACE, strokeWidth=2).encode(
        color=color, opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip(f'{entity}:N', title='Nombre'), *details]).add_params(hover)
    line = base.mark_line(strokeWidth=2.5).encode(color=color, strokeDash=dash)
    if segment:
        line = line.encode(detail=f'{segment}:N')
    return (line + points).properties(height=400)


def ranges(df, entity, colours, title, tooltip):
    """Mediana y cuartiles por fila. La mejor mediana va en morado."""
    df = df.assign(colour=df['team_name'].map(colours), best=df['median'] == df['median'].min())
    y = alt.Y(f'{entity}:N', title=None, axis=alt.Axis(labelLimit=200), sort=df[entity].tolist())
    scale = alt.Scale(zero=False, padding=12)
    base = alt.Chart(df).encode(y=y, tooltip=tooltip)
    spread = base.mark_bar(size=7, cornerRadius=3, opacity=0.45).encode(
        x=alt.X('q1:Q', title=title, scale=scale), x2='q3:Q', color=alt.Color('colour:N', scale=None))
    median = base.mark_circle(size=110, opacity=1, stroke=SURFACE, strokeWidth=2).encode(
        x=alt.X('median:Q', scale=scale),
        color=alt.condition('datum.best', alt.value(BEST), alt.Color('colour:N', scale=None)))
    return (spread + median).properties(height=alt.Step(23))


def degradation(df):
    df = df.assign(compound=df['tyre_compound'].map(lambda c: COMPOUNDS[c][0]))
    present = [value for key, value in COMPOUNDS.items() if key in set(df['tyre_compound'])]
    base = alt.Chart(df).encode(
        x=alt.X('tyre_age_laps:Q', title='Vueltas de uso del neumático'),
        y=alt.Y('seconds_lost:Q', title='Tiempo perdido por vuelta (s)'),
        color=alt.Color('compound:N', title=None, legend=alt.Legend(orient='top'),
                        scale=alt.Scale(domain=[n for n, _ in present], range=[c for _, c in present])),
        tooltip=[
            alt.Tooltip('compound:N', title='Compuesto'),
            alt.Tooltip('tyre_age_laps:Q', title='Vueltas de uso'),
            alt.Tooltip('seconds_lost:Q', title='Tiempo perdido (s)', format='+.2f'),
            alt.Tooltip('laps:Q', title='Vueltas analizadas'),
        ])
    return (base.mark_line(strokeWidth=2.5) + base.mark_circle(size=70, opacity=1)).properties(height=340)


def duel_bars(df, first, second):
    """Barras hacia el lado del más rápido en cada gran premio."""
    df = df.dropna(subset=['delta']).assign(
        faster=lambda d: d['delta'].map(lambda v: first if v < 0 else second),
        margin=lambda d: d['delta'].abs(),
        event=lambda d: d['meeting_name'].str.replace(' Grand Prix', ''))
    limit = float(df['margin'].max()) * 1.05 or 1
    return alt.Chart(df).mark_bar(size=13, cornerRadiusEnd=3).encode(
        x=alt.X('delta:Q', title='Ventaja (s)', scale=alt.Scale(domain=[-limit, limit]),
                axis=alt.Axis(tickCount=8, labelExpr="format(abs(datum.value), '.1f')")),
        y=alt.Y('event:N', title=None, sort=df['event'].tolist(), axis=alt.Axis(labelLimit=200)),
        color=alt.Color('faster:N', title='Más rápido', legend=alt.Legend(orient='top'),
                        scale=alt.Scale(domain=[first, second], range=list(DUEL))),
        tooltip=[alt.Tooltip('meeting_name:N', title='Gran premio'), alt.Tooltip('faster:N', title='Más rápido'),
                 alt.Tooltip('margin:Q', title='Ventaja (s)', format='.3f')],
    ).properties(height=alt.Step(20))
