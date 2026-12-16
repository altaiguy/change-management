# Change Management

A pull request that changes an Airflow DAG is enriched with its blast radius from BMC Beacon.

```
dags/csv_copy_dag.py   one DAG, one task: orders.csv -> orders_clean.csv
```

## What the check does

When a PR touches `dags/**/*.py`, the `Beacon impact analysis` workflow:

1. Reads `dag_id` and `task_id` from the changed DAG file.
2. Finds the matching Airflow job in Beacon.
3. Reads upstream and downstream lineage (depth in `.github/beacon.json`).
4. Reads the owners of every asset in that lineage.
5. Writes the report into the PR description, requests the owners as reviewers, and flags assets with no owner.
6. Fails the check when the changed task has no owner in Beacon, or is not in Beacon.

## Setup

| What | Where |
|---|---|
| Beacon API token | Repository secret `BEACON_API_TOKEN` |
| Beacon URL, depth | `.github/beacon.json` |
| Beacon owner to GitHub login | `.github/beacon-owners.json` (only where the ids differ) |
| Airflow | DataHub plugin installed, pointed at Beacon, so the DAG run and the inlets/outlets reach Beacon |

Make `impact` a required status check on `main` to block merges.
