"""Comprueba los modelos de dbt sobre el almacén de conftest.py."""


def query(warehouse, sql):
    return warehouse[0].execute(sql).fetchall()


def test_los_tests_de_dbt_pasan(warehouse):
    connection, dbt_tests = warehouse
    assert dbt_tests
    failed = [name for name, sql in dbt_tests.items() if connection.execute(sql).fetchall()]
    assert failed == []


def test_un_piloto_con_dos_numeros_es_uno_solo(warehouse):
    assert query(warehouse, "select driver_id, latest_driver_number, latest_team_name from dim_drivers order by 1") == [
        ('ayumu_iwasa', 36, 'Red Bull Racing'), ('lando_norris', 1, 'McLaren')]
    assert query(warehouse, "select team_name from fact_results where driver_number = 90") == [('Racing Bulls',)]


def test_resultados_de_clasificacion_y_carrera(warehouse):
    columns = 'finishing_position, duration_seconds, q1_seconds, q2_seconds, q3_seconds, gap_to_leader_seconds, laps_behind_leader'
    assert query(warehouse, f'select {columns} from fact_results order by session_id, driver_number') == [
        (None, None, 80.5, 79.9, None, None, None),
        (1, 5400.5, None, None, None, 0.0, None),
        (2, None, None, None, None, None, 2),
    ]


def test_vueltas_con_su_neumatico_y_sin_duplicados(warehouse):
    columns = 'lap_number, is_pit_in_lap, stint_number, tyre_compound, tyre_age_laps'
    assert query(warehouse, f'select {columns} from fact_laps order by lap_number') == [
        (1, False, 1, 'SOFT', 3),
        (2, True, 2, None, 0),
        (3, False, 2, None, 1),
        (4, False, None, None, None),
    ]


def test_parada_de_un_numero_no_inscrito_se_conserva(warehouse):
    assert query(warehouse, 'select driver_number, driver_id from fact_pit_stops order by 1') == [
        (36, 'ayumu_iwasa'), (99, None)]


def test_clima_sin_repetidos_ni_lecturas_en_cero(warehouse):
    assert query(warehouse, 'select avg_track_temperature_c, rain_sample_ratio from fact_session_weather') == [(30.0, 0.5)]
