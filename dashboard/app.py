import altair as alt
import streamlit as st

import charts
import data
import metrics

st.set_page_config(page_title='F1 Data Project', page_icon='🏁', layout='wide')

SESSION_NAMES = {'Race': 'Carrera', 'Sprint': 'Sprint'}


def pick_series(label, options, default, key):
    """Selector que asigna a cada elegido un color y se lo conserva mientras siga elegido."""
    chosen = st.multiselect(label, options, default=default, max_selections=charts.MAX_SERIES, key=key)
    previous = st.session_state.get(f'{key}_slots', {})
    slots = {name: slot for name, slot in previous.items() if name in chosen}
    free = [slot for slot in range(charts.MAX_SERIES) if slot not in slots.values()]
    for name in chosen:
        if name not in slots:
            slots[name] = free.pop(0)
    st.session_state[f'{key}_slots'] = slots
    return slots


def championship(season, palette):
    points = data.run_query(data.POINTS, season=season)
    options = {'Pilotos': ('full_name', 'Piloto'), 'Equipos': ('team_name', 'Equipo')}
    entity, title = options[st.segmented_control(
        'Campeonato', list(options), default='Pilotos', required=True, key='championship')]

    cumulative = metrics.cumulative_points(points, entity)
    table = metrics.standings(cumulative, entity)
    names = table[entity].tolist()

    left, right = st.columns([2, 1], gap='large')
    with left:
        st.subheader('Puntos acumulados')
        slots = pick_series(f'{title}s (máximo {charts.MAX_SERIES})', names, names[:charts.MAX_SERIES],
                            f'{entity}_{season}')
        if slots:
            st.altair_chart(charts.lines(
                cumulative[cumulative[entity].isin(slots)], entity, slots, palette,
                x=alt.X('round:Q', title='Evento', axis=alt.Axis(tickMinStep=1, format='d')),
                y=alt.Y('points:Q', title='Puntos'),
                details=[alt.Tooltip('meeting_name:N', title='Evento'),
                         alt.Tooltip('points:Q', title='Puntos', format='.0f')],
            ))
    with right:
        st.subheader('Clasificación')
        st.dataframe(table, hide_index=True, height=520, column_config={
            'position': 'Pos.', entity: title, 'points': st.column_config.NumberColumn('Puntos', format='%.0f')})
    st.caption('Suma de los puntos de carreras y sprints. No refleja sanciones que no figuren en los resultados.')


def result_text(row):
    if row['is_dsq']:
        return 'Descalificado'
    if row['is_dns']:
        return 'No salió'
    if row['is_dnf']:
        return 'Abandono'
    if row['laps_behind_leader'] > 0:
        return f"+{int(row['laps_behind_leader'])} vuelta{'s' if row['laps_behind_leader'] > 1 else ''}"
    if row['gap_to_leader_seconds'] == 0:
        return 'Ganador'
    if row['gap_to_leader_seconds'] > 0:
        return f"+{row['gap_to_leader_seconds']:.3f} s"
    return ''


def race(season, palette):
    races = data.run_query(data.RACES, season=season).set_index('session_id')
    session_id = st.selectbox(
        'Carrera', races.index.tolist(), key=f'race_{season}',
        format_func=lambda key: f"{races.loc[key, 'meeting_name']} · "
                                f"{SESSION_NAMES.get(races.loc[key, 'session_name'], races.loc[key, 'session_name'])}")
    selected = races.loc[session_id]
    results = data.run_query(data.RESULTS, session_id=int(session_id))
    laps = data.run_query(data.LAPS, session_id=int(session_id))
    clean = metrics.representative_laps(laps)
    order = results['full_name'].tolist()

    facts = [selected['session_started_at'].strftime('%d/%m/%Y')]
    if selected['avg_track_temperature_c'] > 0:
        facts.append(f"pista a {selected['avg_track_temperature_c']:.0f} °C de media")
    if selected['rain_sample_ratio'] > 0:
        facts.append(f"lluvia en el {selected['rain_sample_ratio']:.0%} de las mediciones")
    st.caption(' · '.join(facts))

    left, right = st.columns(2, gap='large')
    with left:
        st.subheader('Resultado')
        table = results.assign(
            result=results.fillna({'laps_behind_leader': 0, 'gap_to_leader_seconds': -1}).apply(result_text, axis=1))
        st.dataframe(table[['finishing_position', 'full_name', 'team_name', 'result', 'points']],
                     hide_index=True, height=560, column_config={
                         'finishing_position': 'Pos.', 'full_name': 'Piloto', 'team_name': 'Equipo',
                         'result': 'Resultado', 'points': st.column_config.NumberColumn('Puntos', format='%.0f')})
    with right:
        st.subheader('Estrategia de neumáticos')
        stints = metrics.stints(laps)
        if stints.empty:
            st.info('La API no informó los neumáticos de esta carrera.')
        else:
            st.altair_chart(charts.strategy(stints, order, palette))

    st.subheader('Ritmo de carrera')
    st.caption('Sin la primera vuelta, las de boxes ni las que superan en un 5 % la mediana del piloto '
               '(coche de seguridad, tráfico o errores).')
    left, right = st.columns(2, gap='large')
    with left:
        pace = metrics.race_pace(clean)
        if pace.empty:
            st.info('No hay vueltas suficientes para comparar el ritmo.')
        else:
            st.markdown('**Mediana por piloto** y rango de la mitad central de sus vueltas')
            st.altair_chart(charts.pace(pace, palette))
    with right:
        with_laps = [name for name in order if name in set(clean['full_name'])]
        st.markdown('**Vuelta a vuelta**')
        slots = pick_series(f'Pilotos (máximo {charts.MAX_SERIES})', with_laps, with_laps[:3], f'laps_{session_id}')
        if slots:
            st.altair_chart(charts.lines(
                clean[clean['full_name'].isin(slots)], 'full_name', slots, palette,
                x=alt.X('lap_number:Q', title='Vuelta'),
                y=alt.Y('lap_seconds:Q', title='Tiempo por vuelta (s)', scale=alt.Scale(zero=False)),
                details=[alt.Tooltip('lap_number:Q', title='Vuelta'),
                         alt.Tooltip('lap_seconds:Q', title='Tiempo (s)', format='.3f'),
                         alt.Tooltip('tyre_compound:N', title='Compuesto')],
                segment='segment',
            ))

    st.subheader('Degradación de neumáticos')
    summary, curve = metrics.tyre_degradation(laps)
    if summary.empty:
        st.info('No se puede estimar en esta carrera: fue mojada, corta o con pocas paradas para '
                'separar el desgaste del combustible.')
        return
    for column, row in zip(st.columns(3), summary.itertuples()):
        column.metric(f'{charts.COMPOUND_NAMES[row.tyre_compound]} · pérdida por vuelta de uso',
                      f'{row.seconds_per_lap:+.2f} s', border=True, help=f'Estimado con {row.laps} vueltas.')
    st.altair_chart(charts.degradation(curve, palette))
    st.caption('Estimación aproximada, descontando el piloto y el avance de la carrera (combustible y evolución de la '
               'pista). Un valor cercano a cero o negativo indica que no hubo desgaste medible.')


theme = st.context.theme.type
palette = charts.PALETTES['dark' if theme == 'dark' else 'light']

st.title('Fórmula 1')
seasons = data.run_query(data.SEASONS)['season_year'].tolist()
if not seasons:
    st.warning('Todavía no hay resultados. Ejecuta el pipeline f1_refresh para cargarlos.')
    st.stop()
season = int(st.selectbox('Temporada', seasons, width=160))
tab_race, tab_championship = st.tabs(['Carreras', 'Campeonato'])
with tab_race:
    race(season, palette)
with tab_championship:
    championship(season, palette)
