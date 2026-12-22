FROM mageai/mageai:0.9.79

# dbt va en un entorno propio: la imagen trae una versión más antigua, atada a Mage.
COPY f1_dbt/requirements.txt /tmp/dbt-requirements.txt
RUN python -m venv /opt/dbt \
    && /opt/dbt/bin/pip install --no-cache-dir -r /tmp/dbt-requirements.txt
