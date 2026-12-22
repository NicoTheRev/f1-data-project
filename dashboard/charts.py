"""Gráficos de Altair."""
import altair as alt

COMPOUND_NAMES = {'SOFT': 'Blando', 'MEDIUM': 'Medio', 'HARD': 'Duro',
                  'INTERMEDIATE': 'Intermedio', 'WET': 'Lluvia', None: 'Sin dato'}

MAX_SERIES = 5
# El orden de las series está elegido para que se distingan con daltonismo.
PALETTES = {
    'light': {
        'series': ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac'],
        'compounds': ['#ec4647', '#f2a600', '#8a8a8a', '#008a17', '#257de0', '#dcdcdc'],
        'surface': '#ffffff', 'text': '#191919',
    },
    'dark': {
        'series': ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b'],
        'compounds': ['#e24a4b', '#d28e05', '#b5b5b5', '#0a8f2f', '#338ced', '#4a4a4a'],
        'surface': '#191919', 'text': '#efefef',
    },
}


def _compound_scale(palette):
    return alt.Scale(domain=list(COMPOUND_NAMES.values()), range=palette['compounds'])


def lines(df, entity, slots, palette, x, y, details, segment=None):
    """
    Líneas por piloto o equipo. slots asigna a cada uno su color, fijo mientras siga elegido.
    segment es la columna que separa los tramos que no deben unirse.
    """
    names = sorted(slots, key=slots.get)
    color = alt.Color(f'{entity}:N', title=None, sort=names, legend=alt.Legend(orient='top', columns=3),
                      scale=alt.Scale(domain=names, range=[palette['series'][slots[name]] for name in names]))
    base = alt.Chart(df).encode(x=x, y=y)
    hover = alt.selection_point(nearest=True, on='pointerover', fields=[x.shorthand.split(':')[0]],
                                empty=False, clear='pointerout')
    points = base.mark_circle(size=70, stroke=palette['surface'], strokeWidth=2).encode(
        color=color, opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip(f'{entity}:N', title='Nombre'), *details]).add_params(hover)
    line = base.mark_line(strokeWidth=2).encode(color=color)
    if segment:
        line = line.encode(detail=f'{segment}:N')
    return (line + points).properties(height=380)


def pace(df, palette):
    y = alt.Y('full_name:N', title=None, axis=alt.Axis(labelLimit=200), sort=df['full_name'].tolist())
    tooltip = [
        alt.Tooltip('full_name:N', title='Piloto'),
        alt.Tooltip('median:Q', title='Mediana (s)', format='.3f'),
        alt.Tooltip('delta:Q', title='Diferencia (s)', format='+.3f'),
        alt.Tooltip('q1:Q', title='Primer cuartil (s)', format='.3f'),
        alt.Tooltip('q3:Q', title='Tercer cuartil (s)', format='.3f'),
        alt.Tooltip('laps:Q', title='Vueltas'),
    ]
    scale = alt.Scale(zero=False, padding=12)
    base = alt.Chart(df).encode(y=y, tooltip=tooltip)
    spread = base.mark_bar(size=6, cornerRadius=3, color=palette['series'][0], opacity=0.35).encode(
        x=alt.X('q1:Q', title='Tiempo por vuelta (s)', scale=scale), x2='q3:Q')
    median = base.mark_circle(size=90, color=palette['series'][0], opacity=1,
                              stroke=palette['surface'], strokeWidth=2).encode(x=alt.X('median:Q', scale=scale))
    return (spread + median).properties(height=alt.Step(22))


def strategy(df, order, palette):
    df = df.assign(
        compound=df['tyre_compound'].map(lambda c: COMPOUND_NAMES.get(c, COMPOUND_NAMES[None])),
        start=df['first_lap'] - 1,
        laps=df['last_lap'] - df['first_lap'] + 1,
    )
    df['middle'] = (df['start'] + df['last_lap']) / 2
    y = alt.Y('full_name:N', title=None, axis=alt.Axis(labelLimit=200), sort=order)
    present = [name for name in COMPOUND_NAMES.values() if name in set(df['compound'])]
    bars = alt.Chart(df).mark_bar(size=16, cornerRadius=4, stroke=palette['surface'], strokeWidth=2).encode(
        x=alt.X('start:Q', title='Vuelta', scale=alt.Scale(domain=[0, int(df['last_lap'].max())], nice=False)),
        x2='last_lap:Q', y=y,
        color=alt.Color('compound:N', title=None, scale=_compound_scale(palette),
                        legend=alt.Legend(orient='top', values=present)),
        tooltip=[
            alt.Tooltip('full_name:N', title='Piloto'), alt.Tooltip('compound:N', title='Compuesto'),
            alt.Tooltip('first_lap:Q', title='Desde la vuelta'), alt.Tooltip('last_lap:Q', title='Hasta la vuelta'),
            alt.Tooltip('laps:Q', title='Vueltas'),
        ])
    # La inicial hace que el compuesto no dependa solo del color
    labels = alt.Chart(df[df['laps'] >= 3]).mark_text(fontSize=11, fontWeight='bold', color='#191919').encode(
        x='middle:Q', y=y, text=alt.Text('initial:N')).transform_calculate(initial='slice(datum.compound, 0, 1)')
    return (bars + labels).properties(height=alt.Step(22))


def degradation(df, palette):
    df = df.assign(compound=df['tyre_compound'].map(COMPOUND_NAMES))
    present = [name for name in COMPOUND_NAMES.values() if name in set(df['compound'])]
    base = alt.Chart(df).encode(
        x=alt.X('tyre_age_laps:Q', title='Vueltas de uso del neumático'),
        y=alt.Y('seconds_lost:Q', title='Tiempo perdido por vuelta (s)'),
        color=alt.Color('compound:N', title=None, scale=_compound_scale(palette),
                        legend=alt.Legend(orient='top', values=present)),
        tooltip=[
            alt.Tooltip('compound:N', title='Compuesto'),
            alt.Tooltip('tyre_age_laps:Q', title='Vueltas de uso'),
            alt.Tooltip('seconds_lost:Q', title='Tiempo perdido (s)', format='+.2f'),
            alt.Tooltip('laps:Q', title='Vueltas analizadas'),
        ])
    return (base.mark_line(strokeWidth=2) + base.mark_circle(size=70, opacity=1)).properties(height=340)
