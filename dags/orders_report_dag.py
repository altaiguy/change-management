"""One DAG, one task: count orders per status from orders_clean.csv into orders_report.csv."""
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

from airflow.sdk import dag, task
from datahub_airflow_plugin.entities import Dataset

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "output" / "orders_clean.csv"
TARGET = ROOT / "data" / "output" / "orders_report.csv"


@dag(dag_id="orders_report", start_date=datetime(2026, 1, 1), schedule=None, catchup=False, tags=["change-management"])
def orders_report():
    @task(
        task_id="build_report",
        inlets=[Dataset("airflow", "data/output/orders_clean.csv")],
        outlets=[Dataset("airflow", "data/output/orders_report.csv")],
    )
    def build_report() -> int:
        with SOURCE.open(newline="") as src:
            counts = Counter(row["status"] for row in csv.DictReader(src))
        with TARGET.open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["status", "orders"])
            writer.writerows(sorted(counts.items()))
        return sum(counts.values())

    build_report()


orders_report()
