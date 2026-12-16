# Lab: Lineage in Your Pull Request

You will change a data pipeline in GitHub.
A GitHub Action will ask Beacon what that change breaks.
The answer shows up in your pull request.

**Time:** about 2 hours.
**Works on:** macOS or Linux. On Windows, use WSL2.

## What you will build

```
 YOUR LAPTOP                                              BEACON (SaaS)
 +--------------------------------------------+          +-------------------+
 |  Airflow 3 (Docker)                        |          |                   |
 |   DAG csv_copy, DAG orders_report          |          |  Lineage graph    |
 |   + beacon-airflow-plugin                  |          |  Asset owners     |
 |        |  lineage events                   |          |  REST API         |
 |        v                                   |  HTTPS   |                   |
 |  Remote Executor :9001  ------------------------------>                   |
 |  (outbound only, polls Beacon)             |  out     |                   |
 +--------------------------------------------+          +---------+---------+
                                                                   ^
 GITHUB                                                            | API call
 +--------------------------------------------+                    | (Beacon API token)
 |  Your repo: dags/, data/, .github/         |                    |
 |  Pull request  --->  GitHub Action  -----------------------------+
 |        ^                   |           |
 |        +---- report  ------+           |
 +--------------------------------------------+
```

## Words you will see

| Word | Plain meaning |
|---|---|
| Lineage | A map of where data comes from and where it goes |
| DAG | One Airflow pipeline |
| Task | One step inside a DAG |
| Dataset, asset | A file or table that Beacon knows about |
| Upstream | Feeds the thing you changed |
| Downstream | Reads the thing you changed. It can break. |
| Inlets, outlets | The lines in a DAG that say what a task reads and writes |
| Remote Executor | A small Docker stack on your laptop. It is the only door between your laptop and Beacon. |
| Owner | The person in Beacon who is responsible for an asset |

One road leads into Beacon: the Airflow plugin, through the Remote Executor.
It carries the DAG, the tasks, and the input and output files.

The Action only **reads** from Beacon.

## The four tokens

You will meet four different tokens. Do not mix them up.

| Token | Looks like | You get it from | Used by | Used for |
|---|---|---|---|---|
| Bootstrap token | long string, one use | Beacon: Remote Executors, Create Token | `run.sh` on your laptop | Register the Remote Executor |
| Ingestion token | `bdi_...` | Beacon: Remote Executors, Agent Detail | Airflow plugin | Send lineage in |
| Beacon API token | long string | Beacon: Settings, Access Tokens | GitHub Action | Read lineage out |
| GitHub token | `github_pat_...` | GitHub: Settings, Developer settings (see "Make a GitHub token") | You, for `git push` | Push code |

Rules:
- Never put a token in a file in git.
- Never paste a token in a pull request or a chat.
- If a token leaks, revoke it at once.

## Before you start

You need:

| Item | Where to get it |
|---|---|
| Docker Desktop (or Docker on Linux) with Compose | docker.com |
| `git`, `curl` | your package manager |
| A GitHub account | github.com |
| Beacon tenant URL, tenant id, and a login with Editor or Admin | Instructor |
| Remote Executor package (`beacon-remote-agent-split-...`) | Instructor, or **Download Agent** on the Remote Executors page |
| Plugin wheel: `beacon_airflow_plugin-*.whl` | In the starter files, under `airflow/wheels/` |
| Starter repo files | Instructor |

The plugin is **not** on PyPI. Use only the wheel that comes with the starter files.

Write these down. You will use them often:

```
TENANT_URL     = https://<your-tenant>.platform.bmc.com
TENANT_ID      = <your tenant id>
AGENT_ID       = <a name you choose, for example lab-agent-01>
CLOUD_ENDPOINT = https://<your-tenant>.platform.bmc.com/beacon/agent-controller
```

`CLOUD_ENDPOINT` is the tenant URL plus `/beacon/agent-controller`.
`run.sh` needs this one, not the plain tenant URL.

Example for tenant `se1`:

```
TENANT_URL     = https://se1.platform.bmc.com
TENANT_ID      = se1
CLOUD_ENDPOINT = https://se1.platform.bmc.com/beacon/agent-controller
```

### Make a GitHub token

**Goal:** a token so `git push` works. GitHub no longer accepts your password.

You have two ways. Pick one.

**Way 1. Easiest: GitHub CLI**

```bash
gh auth login
```

Choose **GitHub.com**, then **HTTPS**, then **Login with a web browser**.
No token to copy. Skip the rest of this section.

**Way 2. Fine-grained token**

Make it **after** you create the repo in Part 1, step 1. The token is tied to that repo.

1. On github.com, click your photo (top right), then **Settings**.
2. At the bottom of the left menu, click **Developer settings**.
3. Click **Personal access tokens**, then **Fine-grained tokens**.
4. Click **Generate new token**.
5. Fill in the form:

   | Field | Value |
   |---|---|
   | Token name | `change-management-lab` |
   | Expiration | 7 days (or the length of the class) |
   | Resource owner | Your own account |
   | Repository access | **Only select repositories**, then pick `change-management` |

6. Open **Repository permissions**. Set only these:

   | Permission | Access | Why |
   |---|---|---|
   | **Contents** | **Read and write** | Required for `git push` |
   | **Workflows** | **Read and write** | Required to push files in `.github/workflows/` |
   | **Pull requests** | **Read and write** | To open a PR with `gh pr create` |
   | **Secrets** | **Read and write** | Only for `gh secret set` in Part 7 |
   | Metadata | Read-only | Added for you. You cannot remove it. |

   Leave every other permission at **No access**.
   Do not touch **Account permissions**.

7. Click **Generate token**.
8. Copy it now. It starts with `github_pat_`. GitHub shows it **once**.

Use it on the first `git push`:

```
Username: <your GitHub username>
Password: <paste the github_pat_ token>
```

Common problems:

| What you see | Why | Fix |
|---|---|---|
| `Password authentication is not supported` | You typed your GitHub password | Paste the token instead |
| `403` or `Permission denied` on push | **Contents** is not **Read and write**, or wrong repo selected | Edit the token. Fix the permission or repository |
| `refusing to allow a Personal Access Token to create or update workflow ... without workflow scope` | **Workflows** permission is missing | Edit the token. Set **Workflows** to **Read and write** |
| `Repository not found` | Token cannot see the repo | Edit the token. Add `change-management` under **Repository access** |
| `401` after a few days | Token expired | Make a new one |

A **classic** token also works: **Tokens (classic)**, scopes `repo` and `workflow`.
Fine-grained is safer because it only reaches one repo.

When the class is over, delete the token in the same place.

---

## Part 1. Create your Git repo

**Goal:** a GitHub repo with two DAGs, one CSV, and the Action.

1. On github.com, create a new **public** repo. Name it `change-management`.
2. Clone it:
   ```bash
   git clone https://github.com/<you>/change-management.git
   cd change-management
   ```
3. Copy the starter files in. You need this tree:

   ```
   change-management/
   ├── dags/
   │   ├── csv_copy_dag.py
   │   └── orders_report_dag.py
   ├── data/
   │   ├── input/orders.csv
   │   └── output/.gitkeep            <- keeps the output folder in git. The DAGs fail without it.
   ├── airflow/
   │   ├── Dockerfile
   │   ├── docker-compose.yaml
   │   ├── install-airflow.sh
   │   └── wheels/                    <- holds the one Beacon plugin .whl. It comes with the starter files
   ├── .github/
   │   ├── workflows/beacon-impact.yml
   │   ├── scripts/beacon_impact.py
   │   ├── beacon.json
   │   └── beacon-owners.json
   └── .gitignore
   ```

4. Set your tenant in `.github/beacon.json`:
   ```json
   {
     "base_url": "https://<your-tenant>.platform.bmc.com",
     "depth": 2,
     "block_when_changed_asset_has_no_owner": true,
     "missing_owner_label": "beacon: missing owner"
   }
   ```
5. Check `.gitignore` has these lines:
   ```
   data/output/*.csv
   .env
   ```
6. Commit and push to `main`:
   ```bash
   git add -A && git commit -m "Starter: DAGs, data, Beacon impact Action" && git push origin main
   ```

### What the two DAGs do

| DAG | Task | Reads | Writes |
|---|---|---|---|
| `csv_copy` | `copy_orders` | `data/input/orders.csv` | `data/output/orders_clean.csv` |
| `orders_report` | `build_report` | `data/output/orders_clean.csv` | `data/output/orders_report.csv` |

`orders_report` is the **downstream** DAG. It makes the lab show something that can break.

### The most important lines in a DAG

```python
inlets=[Dataset("git", "data/input/orders.csv")],
outlets=[Dataset("airflow", "data/output/orders_clean.csv")],
```

- The plugin reads `inlets` and `outlets` to draw the lineage.
- The plugin also creates each file as a dataset in Beacon. Nothing else has to create them first.
- The platform name is a label you choose. Use the same one every time for the same file.
- The Action looks files up by their path in these lines.

`csv_copy` also runs a SQL step (`CREATE TABLE ... AS SELECT order_id, customer, amount, status ...`).
The plugin reads that SQL. This is the only way it can find **column** edges.

---

## Part 2. Install the Remote Executor

**Goal:** a Docker stack on your laptop that talks to Beacon and listens on port 9001.

### 2.1 Get a bootstrap token

Create it yourself in Beacon:

1. Open **Remote Executors** in the left menu.
2. Click **Create Token** (top right, next to **Download Agent**).
3. Type your `AGENT_ID` in the **Agent ID** box, then click **Create Token**.
4. Copy the token when it shows. It works once.

The ID is built into the token. The token only works for that one agent.
So use the **same** `AGENT_ID` in `run.sh` below.

You can also get the install package here with **Download Agent**.

(Admins can also call `POST /api/v1/agents/bootstrap-tokens` on the agent controller.)

### 2.2 Install and run

```bash
tar xzf beacon-remote-agent-split-<VERSION>.tar.gz
cd beacon-remote-agent-split-<VERSION>
chmod +x install.sh run.sh
./install.sh

./run.sh \
  --agent-id   "$AGENT_ID" \
  --agent-name "Lab agent" \
  --tenant-id  "$TENANT_ID" \
  --cloud-endpoint "$CLOUD_ENDPOINT" \
  --bootstrap-token "<paste the bootstrap token>"
```

The same command on one line, with example values (tenant `se1`):

```bash
./run.sh --agent-id lab-agent-01 --tenant-id se1 --agent-name "Lab agent" --bootstrap-token <paste the bootstrap token> --cloud-endpoint https://se1.platform.bmc.com/beacon/agent-controller
```

These flags are required on the first start. `--agent-name` is only a display name, but use it:

| Flag | Value |
|---|---|
| `--agent-id` | Your `AGENT_ID`. Same one you typed when you created the token. |
| `--tenant-id` | Your `TENANT_ID` |
| `--agent-name` | Any friendly name. Use quotes if it has spaces. |
| `--bootstrap-token` | The one-use token from 2.1 |
| `--cloud-endpoint` | `https://<your-tenant>.platform.bmc.com/beacon/agent-controller` |

Rules for this step:
- Always start the stack with `./run.sh`.
- **Never** run a bare `docker compose up` in this folder. It tears down the running containers.
- The bootstrap token works once. After a good start, the agent keeps its own credentials.

### 2.3 Check it

```bash
docker ps --filter name=executor-core
curl -sk https://localhost:9001/health
```

You want:
- `executor-core` shows `healthy`.
- The health JSON has `"status": "ok"`.

In Beacon, open **Remote Executors**. Your agent shows as a card.
The card should say **Healthy**, and the top boxes should show 1 registered and 1 healthy.
"No connectors" on the card is normal for this lab.
Open the agent card for **Agent Detail** (you need it in Part 3).

---

## Part 3. Create the data ingestion token

**Goal:** a `bdi_...` token that lets Airflow send lineage to your executor.

You need the role Editor or Admin, and data ingress must be on.

**In the UI**
1. Beacon, **Remote Executors**.
2. Open your agent card (**Agent Detail**).
3. Find **Ingestion token**, click **Issue token**.
4. Copy the `bdi_...` value now. It shows once.

**Or with the API**
```bash
curl -sS -X POST \
  "$TENANT_URL/beacon/agent-management/api/v1/agents/$AGENT_ID/ingestion-token" \
  -H "Authorization: Bearer <your Beacon access token>" \
  -H "Accept: application/json"
```
The answer has a `token` field.

Then:
- Wait about **30 seconds**. The agent learns the new token on its next poll.
- Before that, sending lineage returns **503**.
- Keep the token in your shell, not in a file:
  ```bash
  export BEACON_INGEST_TOKEN='bdi_...'
  ```

To rotate: issue a new token. The old one still works for up to 24 hours.
To revoke: call `DELETE` on the same URL. It stops in about 30 seconds.

---

## Part 4. Install Airflow with the Beacon plugin

**Goal:** Airflow 3.0.6 in Docker, with the plugin, sending lineage to your executor.

### What the script sets up

| Piece | What it is |
|---|---|
| Image | `apache/airflow:3.0.6` plus the plugin and the SQLite provider |
| Plugin | `beacon-airflow-plugin` (module name is still `datahub_airflow_plugin`) |
| Connection | type `beacon-rest`, id `beacon_rest_default`, host `https://host.docker.internal:9001` |
| Airflow UI | `http://localhost:8089` |

### Do it

1. Check that `airflow/wheels/` holds one file: `beacon_airflow_plugin-*.whl`.
2. Make sure the token is in your shell:
   ```bash
   export BEACON_INGEST_TOKEN='bdi_...'
   ```
3. Check first. This changes nothing:
   ```bash
   cd airflow
   ./install-airflow.sh --check
   ```
   Every line must say `ok`.
4. Install:
   ```bash
   ./install-airflow.sh
   ```
   The script builds the image, starts Airflow, waits, and unpauses both DAGs.
   It prints the Airflow login at the end.
5. Stop it later with:
   ```bash
   ./install-airflow.sh --down
   ```

### What the plugin settings mean

These are already set in `docker-compose.yaml`:

| Setting | Value | Why |
|---|---|---|
| `AIRFLOW__DATAHUB__ENABLED` | `true` | Turn the plugin on |
| `AIRFLOW__DATAHUB__CONN_ID` | `beacon_rest_default` | Which connection to use |
| `AIRFLOW__DATAHUB__CAPTURE_EXECUTIONS` | `true` | Send DAG and task runs |
| `AIRFLOW__DATAHUB__MATERIALIZE_IOLETS` | `true` | The plugin creates every dataset you list in `inlets` and `outlets`. It only writes, so it works through the ingress |

The connection reads your token from `BEACON_INGEST_TOKEN`. The token is never written to a file.
If you open a new terminal, export the token again. Docker warns about an empty `BEACON_INGEST_TOKEN` otherwise.

### Run the DAGs

Run `csv_copy` first, then `orders_report`. Run these from the `airflow/` folder:

```bash
docker compose exec airflow airflow dags trigger csv_copy
docker compose exec airflow airflow dags trigger orders_report
```

If a DAG is missing from `airflow dags list`, Airflow has not seen its file yet. It can take a few minutes after you add a file.
Speed it up with:
```bash
docker compose exec airflow airflow dags reserialize
```

A DAG can start paused after Airflow is recreated. If a run stays `queued`, unpause it:
```bash
docker compose exec airflow airflow dags unpause csv_copy
docker compose exec airflow airflow dags unpause orders_report
```

Wait for both to say `success`:
```bash
docker compose exec airflow airflow dags list-runs csv_copy
docker compose exec airflow airflow dags list-runs orders_report
```

### Prove the lineage left your laptop

```bash
curl -sk https://localhost:9001/health
```

- `ingestion_accepted_total` must **go up** after each run.
- `ingestion_401_total` going up means a wrong token.
- `ingestion_503_total` going up means you ran too soon after issuing the token.

---

## Part 5. See the lineage in Beacon

In Beacon, search for `csv_copy` and `orders_clean.csv`.

You should find:

| Asset | Type |
|---|---|
| `csv_copy` | DAG (data flow) |
| `copy_orders` | Task (data job) |
| `orders_report`, `build_report` | The second DAG and task |
| `orders.public.orders` and `orders.public.orders_clean` | Two SQLite tables made by the SQL step, platform `sqlite` |
| `data/input/orders.csv` | Dataset, platform `git` |
| `data/output/orders_clean.csv` | Dataset, platform `airflow` |
| `data/output/orders_report.csv` | Dataset, platform `airflow` |

The chain should read:

```
orders.csv  ->  copy_orders  ->  orders_clean.csv  ->  build_report  ->  orders_report.csv
```

The tasks show the owner `airflow`. The plugin sets that by default. It matches no GitHub user, and that is fine.

### About columns

- The plugin finds column edges from the SQL in `csv_copy`.
- Beacon only draws column lineage when both datasets have a full column list.
- Nothing reads the column names of the CSV files, so Beacon has no column list for them.
- So **you may not see column lineage in this lab**. That is a known limit, not a mistake of yours.

---

## Part 6. Create the Beacon API token

**Goal:** a token the GitHub Action uses to read lineage.

1. In Beacon, open **Settings, Access Tokens**.
2. Click **Generate new token**.
3. Give it a name, for example `github-action-lab`.
4. Pick an expiry, for example 1 month.
5. Click **Create**, then copy the token. It shows once.

(Some tenants call this area Settings, Developer. It is the same kind of token.)

Test it before you use it:

```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer <the token>" \
  "$TENANT_URL/beacon/api/v2/public/assets?q=orders"
```

`200` means it works. `401` means the token is wrong or expired.

This is **not** the bootstrap token and **not** the `bdi_` token.

---

## Part 7. Connect GitHub to Beacon

**Goal:** the Action can read from Beacon.

1. In your repo: **Settings, Secrets and variables, Actions, New repository secret**.
2. Name: `BEACON_API_TOKEN`. Value: the token from Part 6.
3. Or from your terminal:
   ```bash
   gh secret set BEACON_API_TOKEN -R <you>/change-management
   ```
   and paste the token when asked.
4. Check that Actions are on: **Settings, Actions, General, Allow all actions**.

What the Action does on each pull request:

| Step | What happens |
|---|---|
| 1 | Finds changed files in `dags/` and `data/` |
| 2 | Maps each changed file to its DAG, using `inlets` and `outlets` |
| 3 | Looks each dataset up in Beacon: `GET /assets?q=...` |
| 4 | Reads the lineage: `GET /lineage/{urn}?direction=both&depth=2` |
| 5 | Reads the owners: `GET /assets/{urn}` |
| 6 | Writes the report into the PR description, and asks the owners to review |

The report lists every API call it made.
The token shows as `****` plus its last 4 characters, never in full.

Pull requests from **forks** do not get secrets. Use a branch in the same repo.

---

## Part 8. Run the pull request test

### Test A. Change the task file

**Goal:** change what the `csv_copy` task reads, open a pull request, and read the Beacon report in its description.

1. Start from a clean `main`, then make a branch:
   ```bash
   git checkout main && git pull
   git checkout -b test/task-reads-returns
   ```
2. Change the task file `dags/csv_copy_dag.py`. It must read `returns.csv`, a file Beacon has never seen. Two lines change: the `SOURCE` path and the `inlets`. This one command does both:
   ```bash
   sed -i.bak 's#"orders.csv"#"returns.csv"#; s#input/orders.csv#input/returns.csv#' dags/csv_copy_dag.py && rm dags/csv_copy_dag.py.bak
   ```
   (It works on macOS, Linux and WSL.) Or edit the file by hand.
3. Check the change. You must see exactly these two lines changed:
   ```bash
   git diff
   ```
   ```diff
   -SOURCE = ROOT / "data" / "input" / "orders.csv"
   +SOURCE = ROOT / "data" / "input" / "returns.csv"
   ...
   -        inlets=[Dataset("git", "data/input/orders.csv")],
   +        inlets=[Dataset("git", "data/input/returns.csv")],
   ```
4. **Do not run this DAG in Airflow.** The test only works while Beacon has never seen `returns.csv`.
5. Commit, push, and open the pull request:
   ```bash
   git add dags/csv_copy_dag.py
   git commit -m "csv_copy: read from returns.csv"
   git push -u origin test/task-reads-returns
   gh pr create --base main --title "csv_copy: read from returns.csv" --body "Lab test"
   ```
   No `gh`? Open the link that `git push` prints.
6. Wait about a minute. On GitHub open the PR, stay on the **Conversation** tab, and look at the **description** (the first box, written by you). The Action adds the report to the bottom of it. Under **Checks** at the bottom of the page you see **Beacon impact analysis** running, then done.

If the description has no report after 3 minutes, open the **Actions** tab, open the latest **Beacon impact analysis** run, and read the log. See Troubleshooting.

You should see:

| Part of the report | What it means |
|---|---|
| **Reads** `returns.csv` (new, not in Beacon) | The API search returned 0 items |
| Warning: Beacon has no lineage for `returns.csv` | What it feeds is unknown |
| **Downstream impact** | The assets that read `orders_clean.csv`: `orders_report.csv` and `build_report` |
| Upstream lineage (folded) | What Beacon knew before your change |
| **Evidence** | Every API call, its status, and the masked token |

The check stays **red** on this PR, on purpose. It is blocked because `returns.csv` is new and `orders_clean.csv` has no owner.
Adding owners does not turn this PR green, because the new file is still unknown to Beacon.
Close this PR when you are done reading it. Then go back to `main` (`git checkout main`) before Test B.

### Test B. Change the task file again, this time with known files

**Goal:** a pull request that Beacon knows everything about. It turns green once the owners are set (Part 9).

The task still reads `orders.csv`. Only a comment is added. Both files are already in Beacon.

1. Go back to `main` and make a new branch:
   ```bash
   git checkout main && git pull
   git checkout -b test/task-comment
   ```
2. Add one comment line to the task file:
   ```bash
   echo "# lab test: harmless change" >> dags/csv_copy_dag.py
   ```
3. Check it. You must see one added line:
   ```bash
   git diff
   ```
4. Commit, push, and open the pull request:
   ```bash
   git add dags/csv_copy_dag.py
   git commit -m "csv_copy: add a comment"
   git push -u origin test/task-comment
   gh pr create --base main --title "csv_copy: add a comment" --body "Lab test"
   ```
5. Wait about a minute. Open the PR, **Conversation** tab, and read the report at the bottom of the description.

You should see:

| Part of the report | What it means |
|---|---|
| **Reads** `orders.csv`, no "new" tag | Beacon knows the file |
| No yellow warning about missing lineage | Nothing is unknown |
| **Downstream impact** lists `orders_report.csv` and `build_report` | What can break |
| Red **blocked** box naming `orders.csv` and `orders_clean.csv` | They have no owner yet. Part 9 fixes this |

---

---

## Part 9. Add owners

**Goal:** turn the check on the Test B pull request green.

1. In Beacon, open each of these assets and add an owner. (The owner box is on the asset page. Its name can differ a little in your tenant.)
   - `data/input/orders.csv`
   - `data/output/orders_clean.csv`
2. If the owner's Beacon id is the same as a GitHub login, nothing else is needed.
3. If they differ, map them in `.github/beacon-owners.json`:
   ```json
   {
     "owners": {
       "alice@example.com": "alice-gh"
     }
   }
   ```
   (Beacon owner on the left, GitHub login on the right.)
4. The GitHub user must be a collaborator on the repo to be a reviewer.
5. GitHub does not let the PR author review their own PR. If the owner opened the PR, the report says so.
6. Re-run the check on the Test B PR: on GitHub open the PR, click **Checks**, open **Beacon impact analysis**, click **Re-run all jobs**. The `beacon: missing owner` label goes away.

---

## Troubleshooting

| What you see | Likely cause | Fix |
|---|---|---|
| `ingestion_503_total` goes up | You sent lineage too soon after issuing the token | Wait 30 seconds, run the DAG again |
| `ingestion_401_total` goes up | Wrong or old `bdi_` token | Issue a new one, restart with `./install-airflow.sh` |
| `ingestion_accepted_total` stays 0 | Airflow cannot reach the executor | Run `--check`. The compose file already maps `host.docker.internal` for Linux. |
| DAG is not in the list after you add its file | Airflow has not rescanned yet | Wait a few minutes, or run `airflow dags reserialize` |
| DAG fails: `No such file or directory: data/output/...` | `data/output/.gitkeep` is missing from your repo | Add it (Part 1) |
| DAG fails: `Permission denied` on `data/output` (Linux) | The Airflow user cannot write to the folder | `chmod -R a+w data` |
| DAG and task appear but no files | Datasets not declared | Check `inlets` and `outlets` |
| `No module named datahub_airflow_plugin` | Wheels not in the image | Put the plugin wheel in `airflow/wheels/`, rebuild |
| The PR description has no report | The Action did not run, or failed | Actions tab, open the run, read the log. Check the secret (Part 7) and that Actions are on |
| The Action says `BEACON_API_TOKEN secret is not set` | Missing secret, or PR from a fork | Part 7; use a branch in the same repo |
| `401` from the Action | Beacon API token expired or wrong | Make a new one in Part 6 |
| Action says "not found in Beacon" for a file you expect | No DAG run has created it yet | Run the DAG, then re-run the check |
| No column lineage | Datasets have no full column list | Known limit of this lab |
| Everything vanished after `docker compose up` in the executor folder | You used a bare `docker compose up` | Always use `./run.sh` there |

---

## Clean up

```bash
cd airflow && ./install-airflow.sh --down
```

Then:
- Revoke the ingestion token and the Beacon API token.
- Delete the GitHub secret `BEACON_API_TOKEN`.
- To remove the Remote Executor, follow the "Clean reinstall" steps in its README, or ask your instructor.

## Final check

- [ ] Remote Executor shows healthy, and port 9001 answers
- [ ] `git:data/input/orders.csv` is in Beacon after the first DAG run
- [ ] `ingestion_accepted_total` goes up after a DAG run
- [ ] DAG, task, input and output files all show in Beacon
- [ ] The Beacon API token returns `200`
- [ ] The Action writes a report with an Evidence section into the PR description
- [ ] The report lists `orders_report` as downstream impact
- [ ] After you add owners, the check passes
