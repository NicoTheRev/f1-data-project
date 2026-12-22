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
    pace = clean_laps.groupby('full_name')['lap_seconds'].describe()[['count', '25%', '50%', '75%']]
    pace.columns = ['laps', 'q1', 'median', 'q3']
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
