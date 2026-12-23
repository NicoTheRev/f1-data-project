"""Cálculos del dashboard. Funciones puras: reciben y devuelven DataFrames."""
import numpy as np
import pandas as pd

DRY_COMPOUNDS = ['SOFT', 'MEDIUM', 'HARD']

# Una vuelta un 5 % más lenta que la mediana del piloto suele deberse al coche de
# seguridad, al tráfico o a un error, no a su ritmo.
SLOW_LAP_RATIO = 1.05
MIN_LAPS_FOR_PACE = 10
MIN_LAPS_PER_COMPOUND = 60
MIN_LAPS_PER_AGE = 5
# Por encima de este error (s/vuelta) la degradación estimada no distingue nada útil.
MAX_SLOPE_ERROR = 0.02
MAX_WET_LAP_RATIO = 0.05


def cumulative_points(points, entity):
    """Puntos acumulados tras cada evento, incluidos aquellos en los que no puntuó."""
    events = points[['meeting_name', 'meeting_started_at']].drop_duplicates().sort_values('meeting_started_at')
    table = (
        points.pivot_table(index='meeting_started_at', columns=entity, values='points', aggfunc='sum')
        .astype(float)
        .fillna(0)
        .cumsum()
    )
    long = table.reset_index().melt(id_vars='meeting_started_at', var_name=entity, value_name='points')
    events['round'] = range(1, len(events) + 1)
    return long.merge(events, on='meeting_started_at')


def standings(cumulative, entity):
    last = cumulative[cumulative['round'] == cumulative['round'].max()]
    table = last.sort_values('points', ascending=False)[[entity, 'points']].reset_index(drop=True)
    table.insert(0, 'position', table['points'].rank(method='min', ascending=False).astype(int))
    return table


def representative_laps(laps):
    """Vueltas que reflejan el ritmo: sin la primera, sin boxes y sin vueltas lentas."""
    laps = laps[
        (laps['lap_number'] > 1)
        & ~laps['is_pit_in_lap'].astype(bool)
        & ~laps['is_pit_out_lap'].astype(bool)
        & laps['lap_seconds'].notna()
    ].copy()
    laps['lap_seconds'] = laps['lap_seconds'].astype(float)
    median = laps.groupby('full_name')['lap_seconds'].transform('median')
    laps = laps[laps['lap_seconds'] <= SLOW_LAP_RATIO * median].sort_values(['full_name', 'lap_number'])
    # Tramos de vueltas consecutivas, para no dibujar una línea donde se quitaron vueltas
    laps['segment'] = (laps.groupby('full_name')['lap_number'].diff() != 1).cumsum()
    return laps


def race_pace(clean_laps):
    """Mediana y cuartiles por piloto, y diferencia con la mejor mediana."""
    # agg, y no describe, que sin vueltas devuelve un DataFrame sin índice de pilotos
    pace = clean_laps.groupby('full_name')['lap_seconds'].agg(
        laps='count', q1=lambda s: s.quantile(0.25), median='median', q3=lambda s: s.quantile(0.75))
    pace = pace[pace['laps'] >= MIN_LAPS_FOR_PACE].sort_values('median').reset_index()
    pace['delta'] = pace['median'] - pace['median'].min()
    return pace


def stints(laps):
    known = laps[laps['stint_number'].notna()]
    return known.groupby(['full_name', 'stint_number'], as_index=False).agg(
        first_lap=('lap_number', 'min'),
        last_lap=('lap_number', 'max'),
        tyre_compound=('tyre_compound', 'first'),
    )


def tyre_degradation(laps):
    """
    Estima cuánto tiempo pierde cada compuesto por vuelta de uso.

    Ajusta por mínimos cuadrados: tiempo = piloto + compuesto + a · vuelta + b · edad.
    El término de la vuelta absorbe lo que afecta a todos según avanza la carrera
    (el combustible que se quema y la evolución de la pista); sin él, la degradación
    parecería menor de lo que es.

    Devuelve (resumen, curva). Ambos quedan vacíos si los datos no permiten estimarla:
    carrera mojada, pocas vueltas o edad y vuelta imposibles de separar.
    """
    summary = pd.DataFrame(columns=['tyre_compound', 'seconds_per_lap', 'error', 'laps'])
    curve = pd.DataFrame(columns=['tyre_compound', 'tyre_age_laps', 'seconds_lost', 'laps'])

    known = laps[laps['tyre_compound'].notna()]
    if known.empty or (~known['tyre_compound'].isin(DRY_COMPOUNDS)).mean() > MAX_WET_LAP_RATIO:
        return summary, curve

    data = representative_laps(known)
    data = data[data['tyre_age_laps'].notna()]
    counts = data['tyre_compound'].value_counts()
    compounds = [c for c in DRY_COMPOUNDS if counts.get(c, 0) >= MIN_LAPS_PER_COMPOUND]
    data = data[data['tyre_compound'].isin(compounds)]
    if not compounds:
        return summary, curve

    age = data['tyre_age_laps'].astype(float)
    drivers = pd.get_dummies(data['full_name'], dtype=float)
    columns = [drivers, data['lap_number'].astype(float).rename('lap')]
    columns += [(age * (data['tyre_compound'] == c)).rename(f'age_{c}') for c in compounds]
    # El primer compuesto es la referencia
    columns += [(data['tyre_compound'] == c).astype(float).rename(f'is_{c}') for c in compounds[1:]]
    design = pd.concat(columns, axis=1)
    x, y = design.to_numpy(), data['lap_seconds'].to_numpy()

    coefficients, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < x.shape[1] or len(y) <= rank:
        return summary, curve
    residuals = y - x @ coefficients
    variance = residuals @ residuals / (len(y) - rank)
    errors = np.sqrt(np.diag(np.linalg.inv(x.T @ x)) * variance)
    slopes = pd.DataFrame({'value': coefficients, 'error': errors}, index=design.columns)

    # Lo que queda de cada vuelta al quitar todo salvo el desgaste
    lost = residuals + age * data['tyre_compound'].map(lambda c: slopes['value'][f'age_{c}'])
    data = data.assign(seconds_lost=lost)

    reliable = [c for c in compounds if slopes['error'][f'age_{c}'] <= MAX_SLOPE_ERROR]
    if not reliable:
        return summary, curve
    summary = pd.DataFrame([{
        'tyre_compound': c,
        'seconds_per_lap': slopes['value'][f'age_{c}'],
        'error': slopes['error'][f'age_{c}'],
        'laps': int(counts[c]),
    } for c in reliable])
    curve = (
        data[data['tyre_compound'].isin(reliable)]
        .groupby(['tyre_compound', 'tyre_age_laps'], as_index=False)
        .agg(seconds_lost=('seconds_lost', 'median'), laps=('seconds_lost', 'size'))
    )
    return summary, curve[curve['laps'] >= MIN_LAPS_PER_AGE].reset_index(drop=True)


def qualifying_table(qualifying, race):
    """Clasificación con la diferencia con la pole y las posiciones ganadas en carrera."""
    table = qualifying.reset_index(drop=True).copy()
    times = table[['q1_seconds', 'q2_seconds', 'q3_seconds']].astype(float)
    # El tiempo que cuenta es el de la última ronda que disputó
    table['best_seconds'] = times['q3_seconds'].fillna(times['q2_seconds']).fillna(times['q1_seconds'])
    pole = table.loc[table['finishing_position'] == 1, 'best_seconds']
    table['gap_to_pole'] = table['best_seconds'] - (pole.iloc[0] if len(pole) else np.nan)
    finish = race.set_index('full_name')['finishing_position'].astype(float)
    table['race_position'] = table['full_name'].map(finish)
    table['positions_gained'] = table['finishing_position'].astype(float) - table['race_position']
    return table


# Una parada más larga incluye una bandera roja o una reparación
MAX_PIT_LANE_SECONDS = 60
MIN_STOPS = 5


def pit_stop_ranking(stops, entity):
    """
    Mediana y cuartiles del tiempo detenido, y tiempo en el pit lane frente a la mediana
    de cada carrera, que descuenta la longitud del pit lane de cada circuito.
    """
    stops = stops[stops['pit_lane_seconds'].astype(float) <= MAX_PIT_LANE_SECONDS].copy()
    lane = stops['pit_lane_seconds'].astype(float)
    stops['lane_delta'] = lane - lane.groupby(stops['session_id']).transform('median')
    stops['stationary'] = stops['stationary_seconds'].astype(float)
    ranking = stops.groupby(entity).agg(
        median=('stationary', 'median'),
        q1=('stationary', lambda s: s.quantile(0.25)),
        q3=('stationary', lambda s: s.quantile(0.75)),
        stops=('stationary', 'count'),
        lane_delta=('lane_delta', 'median'),
        team_name=('team_name', 'last'),
    )
    ranking = ranking[ranking['stops'] >= MIN_STOPS].sort_values(['median', 'lane_delta'])
    if entity == 'team_name':
        ranking = ranking.drop(columns='team_name')
    return ranking.reset_index()


def fastest_stops(stops, count=10):
    timed = stops[stops['stationary_seconds'].notna()]
    return timed.sort_values(['stationary_seconds', 'pit_lane_seconds']).head(count).reset_index(drop=True)


def qualifying_duel(results, first, second):
    """Diferencia (first - second) en la última ronda que disputaron ambos, por gran premio."""
    both = _paired(results[results['session_name'] == 'Qualifying'], first, second)
    delta = pd.Series(np.nan, index=both.index)
    for part in ('q3_seconds', 'q2_seconds', 'q1_seconds'):
        delta = delta.fillna(both[f'{part}_first'].astype(float) - both[f'{part}_second'].astype(float))
    return both.assign(delta=delta)


def race_duel(results, laps, first, second):
    """Diferencia (first - second) entre las medianas de ritmo, por gran premio."""
    both = _paired(results[results['session_name'] == 'Race'], first, second)
    medians = {}
    for session_id, race_laps in laps.groupby('session_id'):
        pace = race_pace(representative_laps(race_laps)).set_index('full_name')['median']
        if first in pace and second in pace:
            medians[session_id] = pace[first] - pace[second]
    return both.assign(delta=both['session_id_first'].map(medians))


def _paired(results, first, second):
    one, two = (results[results['full_name'] == name] for name in (first, second))
    keys = ['meeting_name', 'meeting_started_at']
    return one.merge(two, on=keys, suffixes=('_first', '_second')).sort_values('meeting_started_at')


def wins(pairs):
    """Veces que cada uno terminó por delante, contando solo cuando ambos se clasificaron."""
    ranked = pairs.dropna(subset=['finishing_position_first', 'finishing_position_second'])
    ahead = ranked['finishing_position_first'] < ranked['finishing_position_second']
    return int(ahead.sum()), int((~ahead).sum())
