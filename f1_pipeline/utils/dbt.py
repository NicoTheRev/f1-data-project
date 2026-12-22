"""Ejecución del proyecto de dbt desde Mage."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DBT = '/opt/dbt/bin/dbt'  # Lo instala el Dockerfile
PROJECT_DIR = Path(__file__).parents[2] / 'f1_dbt'


def run_dbt(*commands):
    """
    Ejecuta los comandos en orden y se detiene en el primero que falle.

    Trabaja sobre una copia del proyecto: el contenedor corre como root y, si escribiera
    en la carpeta montada, dejaría archivos que el usuario no podría modificar.
    """
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / 'f1_dbt'
        shutil.copytree(PROJECT_DIR, project,
                        ignore=shutil.ignore_patterns('target', 'dbt_packages', 'logs'))
        for command in commands:
            _run([DBT, *command, '--project-dir', str(project), '--profiles-dir', str(PROJECT_DIR)],
                 log_path=project / 'logs')


def _run(command, log_path):
    # Se ejecuta desde el proyecto original porque la ruta de la llave en profiles.yml es relativa.
    process = subprocess.Popen(
        command,
        cwd=PROJECT_DIR,
        env={**os.environ, 'DBT_LOG_PATH': str(log_path), 'DBT_USE_COLORS': 'false'},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    # Línea a línea, para que la salida llegue a los logs de Mage.
    for line in process.stdout:
        print(line, end='')
    if process.wait() != 0:
        raise RuntimeError(f"dbt {command[1]} falló con código {process.returncode}.")
