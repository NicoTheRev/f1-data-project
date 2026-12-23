import altair as alt
import streamlit as st

import charts
import data
import metrics
import style

st.set_page_config(page_title='F1 Data Project', page_icon='🏁', layout='wide')

SESSION_NAMES = {'Race': 'Carrera', 'Qualifying': 'Clasificación',
                 'Sprint': 'Sprint', 'Sprint Qualifying': 'Clasificación sprint'}
# Carrera cuya parrilla decide cada clasificación
DECIDES = {'Qualifying': 'Race', 'Sprint Qualifying': 'Sprint'}
REPOSITORY = 'https://github.com/NicoTheRev/f1-data-project'
MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
          'septiembre', 'octubre', 'noviembre', 'diciembre']


def long_date(date):
    return f'{date.day} de {MONTHS[date.month - 1]} de {date.year}'


def session_facts(session):
    facts = [long_date(session['session_started_at'])]
    if session['avg_track_temperature_c'] > 0:
        facts.append(f"pista a {session['avg_track_temperature_c']:.0f} °C de media")
    if session['rain_sample_ratio'] > 0:
        facts.append(f"lluvia en el {session['rain_sample_ratio']:.0%} de las mediciones")
    return ', '.join(facts)


def grand_prix(season, results, teams):
    sessions = data.run_query(data.SESSIONS, season=season)
    names = sessions.drop_duplicates('meeting_id').set_index('meeting_id')['meeting_name']
    left, right = st.columns([1, 2], vertical_alignment='bottom')
    meeting = left.selectbox('Gran premio', names.index.tolist(), format_func=names.get, key=f'meeting_{season}')
    available = sessions[sessions['meeting_id'] == meeting].set_index('session_name')
    options = [name for name in SESSION_NAMES if name in available.index]
    chosen = right.segmented_control('Sesión', options, format_func=SESSION_NAMES.get, default=options[0],
                                     required=True, key=f'session_{meeting}')

    st.title(names[meeting], anchor=False)
    st.markdown(session_facts(available.loc[chosen]))
    weekend = results[results['meeting_id'] == meeting]
    if chosen in DECIDES:
        qualifying(weekend, chosen, teams)
    else:
        race(weekend[weekend['session_name'] == chosen], int(available.loc[chosen, 'session_id']), teams)


def qualifying(weekend, name, teams):
    race_name = DECIDES[name]
    table = metrics.qualifying_table(weekend[weekend['session_name'] == name],
                                     weekend[weekend['session_name'] == race_name])
    st.html(style.qualifying_tower(table, teams, SESSION_NAMES[race_name]))
    st.caption('En morado, el mejor tiempo de cada ronda. La diferencia compara el tiempo de la última ronda de cada '
               'piloto con la pole. El cambio va de la posición en clasificación a la final, sin contar las '
               'sanciones en la parrilla.')


def race(results, session_id, teams):
    laps = data.run_query(data.LAPS, session_id=session_id)
    clean = metrics.representative_laps(laps)
    team_of = results.set_index('full_name')['team_name']

    st.html(style.race_tower(results, metrics.stints(laps), teams))

    st.header('Ritmo de carrera', anchor=False)
    st.caption('Sin la primera vuelta, las de boxes ni las que superan en un 5 % la mediana del piloto '
               '(coche de seguridad, tráfico o errores).')
    left, right = st.columns(2, gap='large')
    with left:
        st.subheader('Mediana y mitad central de las vueltas', anchor=False)
        pace = metrics.race_pace(clean)
        if pace.empty:
            st.info('No hay vueltas suficientes para comparar el ritmo.')
        else:
            pace['team_name'] = pace['full_name'].map(team_of)
            st.altair_chart(charts.ranges(pace, 'full_name', teams, 'Tiempo por vuelta (s)', [
                alt.Tooltip('full_name:N', title='Piloto'),
                alt.Tooltip('median:Q', title='Mediana (s)', format='.3f'),
                alt.Tooltip('delta:Q', title='Diferencia (s)', format='+.3f'),
                alt.Tooltip('q1:Q', title='Primer cuartil (s)', format='.3f'),
                alt.Tooltip('q3:Q', title='Tercer cuartil (s)', format='.3f'),
                alt.Tooltip('laps:Q', title='Vueltas'),
            ]))
    with right:
        st.subheader('Vuelta a vuelta', anchor=False)
        names = [name for name in results['full_name'] if name in set(clean['full_name'])]
        chosen = st.multiselect(f'Pilotos (máximo {charts.MAX_SERIES})', names, default=names[:3],
                                max_selections=charts.MAX_SERIES, key=f'laps_{session_id}')
        if chosen:
            st.altair_chart(charts.lines(
                clean[clean['full_name'].isin(chosen)], 'full_name', charts.series_styles(chosen, team_of, teams),
                x=alt.X('lap_number:Q', title='Vuelta'),
                y=alt.Y('lap_seconds:Q', title='Tiempo por vuelta (s)', scale=alt.Scale(zero=False)),
                details=[alt.Tooltip('lap_number:Q', title='Vuelta'),
                         alt.Tooltip('lap_seconds:Q', title='Tiempo (s)', format='.3f'),
                         alt.Tooltip('tyre_compound:N', title='Compuesto')],
                segment='segment',
            ))

    st.header('Degradación de neumáticos', anchor=False)
    summary, curve = metrics.tyre_degradation(laps)
    if summary.empty:
        st.info('No se puede estimar en esta carrera: fue mojada, corta o con pocas paradas para '
                'separar el desgaste del combustible.')
        return
    for column, row in zip(st.columns(3), summary.itertuples()):
        column.metric(f'{style.COMPOUNDS[row.tyre_compound][0]}, pérdida por vuelta de uso',
                      f'{row.seconds_per_lap:+.2f} s', help=f'Estimado con {row.laps} vueltas.')
    st.altair_chart(charts.degradation(curve))
    st.caption('Estimación aproximada, descontando el piloto y el avance de la carrera (combustible y evolución de la '
               'pista). Un valor cercano a cero o negativo indica que no hubo desgaste medible.')


def pit_stops(season, teams):
    stops = data.run_query(data.PIT_STOPS, season=season)
    st.title('Paradas en boxes', anchor=False)
    options = {'Equipos': 'team_name', 'Pilotos': 'full_name'}
    entity = options[st.segmented_control('Agrupar por', list(options), default='Equipos', required=True)]
    ranking = metrics.pit_stop_ranking(stops, entity)
    if ranking.empty:
        st.info('La API no informó tiempos de parada suficientes en esta temporada.')
        return

    left, right = st.columns([3, 2], gap='large')
    with left:
        st.subheader('Tiempo detenido, mediana y mitad central', anchor=False)
        st.altair_chart(charts.ranges(ranking, entity, teams, 'Segundos detenido', [
            alt.Tooltip(f'{entity}:N', title='Nombre'),
            alt.Tooltip('median:Q', title='Mediana (s)', format='.2f'),
            alt.Tooltip('q1:Q', title='Primer cuartil (s)', format='.2f'),
            alt.Tooltip('q3:Q', title='Tercer cuartil (s)', format='.2f'),
            alt.Tooltip('lane_delta:Q', title='Pit lane frente a la carrera (s)', format='+.2f'),
            alt.Tooltip('stops:Q', title='Paradas'),
        ]))
    with right:
        st.subheader('Las más rápidas', anchor=False)
        fastest = metrics.fastest_stops(stops)
        fastest['meeting_name'] = fastest['meeting_name'].str.replace(' Grand Prix', '')
        st.dataframe(
            fastest[['stationary_seconds', 'full_name', 'team_name', 'meeting_name']],
            hide_index=True, column_config={
                'stationary_seconds': st.column_config.NumberColumn('Segundos', format='%.1f'),
                'full_name': 'Piloto', 'team_name': 'Equipo', 'meeting_name': 'Gran premio'})

    st.subheader('Detalle', anchor=False)
    st.dataframe(ranking[[entity, 'median', 'lane_delta', 'stops']], hide_index=True, height='content', column_config={
        entity: 'Equipo' if entity == 'team_name' else 'Piloto',
        'median': st.column_config.NumberColumn('Detenido, mediana (s)', format='%.2f'),
        'lane_delta': st.column_config.NumberColumn('Pit lane frente a la carrera (s)', format='%+.2f'),
        'stops': 'Paradas con tiempo'})
    timed = stops['stationary_seconds'].notna().mean()
    st.caption(f'Carreras y sprints. La API informa el tiempo detenido en el {timed:.0%} de las paradas. Se excluyen las '
               f'de más de {metrics.MAX_PIT_LANE_SECONDS} segundos en el pit lane, por banderas rojas o reparaciones. '
               'La segunda columna compara cada parada con la mediana de su carrera, porque el pit lane de cada '
               'circuito mide distinto.')


def head_to_head(season, results):
    st.title('Cara a cara', anchor=False)
    races = results[results['session_name'].isin(['Race', 'Sprint'])]
    totals = races.groupby('full_name')['points'].sum().sort_values(ascending=False)
    names = totals.index.tolist()
    # De entrada, el líder y su compañero con más puntos
    team_of = races.sort_values('meeting_started_at').groupby('full_name')['team_name'].last()
    mates = [name for name in names[1:] if team_of[name] == team_of[names[0]]]
    left, right = st.columns(2)
    first = left.selectbox('Primer piloto', names, key=f'first_{season}')
    second = right.selectbox('Segundo piloto', names, index=names.index((mates or names[1:] or names)[0]),
                             key=f'second_{season}')
    if first == second:
        st.info('Elige dos pilotos distintos.')
        return

    laps = data.run_query(data.DUEL_LAPS, season=season, first=first, second=second)
    grid = metrics.qualifying_duel(results, first, second)
    pace = metrics.race_duel(results, laps, first, second)
    podiums = races[(races['session_name'] == 'Race') & (races['finishing_position'] <= 3)]['full_name'].value_counts()
    st.html(style.duel(first, second, [
        ('Puntos', totals[first], totals[second]),
        ('Por delante en clasificación', *metrics.wins(grid)),
        ('Por delante en carrera', *metrics.wins(pace)),
        ('Podios', podiums.get(first, 0), podiums.get(second, 0)),
    ]))

    left, right = st.columns(2, gap='large')
    for column, title, duel in ((left, 'Ventaja en clasificación', grid), (right, 'Ventaja de ritmo en carrera', pace)):
        with column:
            st.subheader(title, anchor=False)
            if duel['delta'].notna().any():
                st.altair_chart(charts.duel_bars(duel, first, second))
            else:
                st.info('No coincidieron en ninguna sesión con tiempos comparables.')
    st.caption('Los puntos incluyen sprints; lo demás, solo grandes premios, y "por delante" cuenta las sesiones en que '
               'ambos se clasificaron. En clasificación se compara la última ronda que disputaron los dos. El ritmo es la '
               'diferencia entre medianas de vuelta, y depende también de la estrategia y el tráfico.')


def championship(season, results, teams):
    st.title(f'Campeonato {season}', anchor=False)
    points = results[results['session_name'].isin(['Race', 'Sprint'])]
    options = {'Pilotos': ('full_name', 'Piloto'), 'Equipos': ('team_name', 'Equipo')}
    entity, title = options[st.segmented_control(
        'Clasificación de', list(options), default='Pilotos', required=True, key='championship')]
    cumulative = metrics.cumulative_points(points, entity)
    table = metrics.standings(cumulative, entity)
    names = table[entity].tolist()
    team_of = points.sort_values('meeting_started_at').groupby(entity)['team_name'].last()

    left, right = st.columns([2, 1], gap='large')
    with left:
        st.subheader('Puntos acumulados', anchor=False)
        chosen = st.multiselect(f'{title}s (máximo {charts.MAX_SERIES})', names, default=names[:charts.MAX_SERIES],
                                max_selections=charts.MAX_SERIES, key=f'{entity}_{season}')
        if chosen:
            st.altair_chart(charts.lines(
                cumulative[cumulative[entity].isin(chosen)], entity, charts.series_styles(chosen, team_of, teams),
                x=alt.X('round:Q', title='Gran premio', axis=alt.Axis(tickMinStep=1, format='d')),
                y=alt.Y('points:Q', title='Puntos'),
                details=[alt.Tooltip('meeting_name:N', title='Gran premio'),
                         alt.Tooltip('points:Q', title='Puntos', format='.0f')],
            ))
    with right:
        st.subheader('Clasificación', anchor=False)
        st.dataframe(table, hide_index=True, height=560, column_config={
            'position': 'Pos.', entity: title, 'points': st.column_config.NumberColumn('Puntos', format='%.0f')})
    st.caption('Suma de los puntos de carreras y sprints. No refleja sanciones que no figuren en los resultados.')


def footer():
    last_session = data.run_query(data.LAST_SESSION)['last_session_at'].iloc[0]
    st.divider()
    st.caption(f'Datos de [OpenF1](https://openf1.org) hasta el {long_date(last_session)}. '
               f'[Código en GitHub]({REPOSITORY}). Proyecto personal no oficial, sin relación con Formula 1 ni la FIA.')


st.html(style.CSS)
seasons = data.run_query(data.SEASONS)['season_year'].tolist()
if not seasons:
    st.warning('Todavía no hay resultados. Ejecuta el pipeline f1_refresh para cargarlos.')
    st.stop()
season = int(st.selectbox('Temporada', seasons, width=160))
season_results = data.run_query(data.RESULTS, season=season)
colours = data.run_query(data.TEAMS, season=season).set_index('team_name')['team_colour']
team_colours = {team: style.readable(colour) for team, colour in colours.items()}

tabs = st.tabs(['Gran premio', 'Campeonato', 'Cara a cara', 'Paradas'])
with tabs[0]:
    grand_prix(season, season_results, team_colours)
with tabs[1]:
    championship(season, season_results, team_colours)
with tabs[2]:
    head_to_head(season, season_results)
with tabs[3]:
    pit_stops(season, team_colours)
footer()
