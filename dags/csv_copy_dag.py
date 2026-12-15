"""One DAG, one task: read orders.csv, write orders_clean.csv."""
import csv
from datetime import datetime
from pathlib import Path

from airflow.decorators import dag, task
from datahub_airflow_plugin.entities import Dataset

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "input" / "orders.csv"
TARGET = ROOT / "data" / "output" / "orders_clean.csv"


@dag(dag_id="csv_copy", start_date=datetime(2026, 1, 1), schedule=None, catchup=False, tags=["change-management"])
def csv_copy():
    @task(
        task_id="copy_orders",
        inlets=[Dataset("file", "data/input/orders.csv")],
        outlets=[Dataset("file", "data/output/orders_clean.csv")],
    )
    def copy_orders() -> int:
        with SOURCE.open(newline="") as src, TARGET.open("w", newline="") as out:
            reader = csv.DictReader(src)
            writer = csv.DictWriter(out, fieldnames=reader.fieldnames)
            writer.writeheader()
            rows = [row for row in reader if row["status"]]
            writer.writerows(rows)
        return len(rows)

    copy_orders()


csv_copy()
