FROM apache/airflow:3.0.6-python3.11
COPY wheels/ /tmp/wheels/
RUN pip install --no-cache-dir "apache-airflow==3.0.6" "apache-airflow-providers-openlineage>=1.0.0" apache-airflow-providers-sqlite apache-airflow-providers-common-sql /tmp/wheels/*.whl
