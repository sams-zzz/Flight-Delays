# ✈️ US Flight Delays: a data pipeline on Azure, deployed with Terraform

[![Build Status](https://dev.azure.com/YOUR_ORG/YOUR_PROJECT/_apis/build/status/flight-delays?branchName=main)](https://dev.azure.com/YOUR_ORG/YOUR_PROJECT/_build)
<!-- Replace YOUR_ORG / YOUR_PROJECT with your Azure DevOps names once the pipeline exists (chapter 5: status badge). -->

End-of-module project for **DevOps CI/CD & IaC**: *"Industrialiser une pipeline Big Data sur cloud Azure avec une infrastructure déployée par Terraform"*.

**Business question:** which airlines, airports and times of day carry the highest delay risk, and how likely is a planned flight to arrive late? The data is the U.S. Department of Transportation's 5.8 million domestic flights of 2015 ([Kaggle: usdot/flight-delays](https://www.kaggle.com/datasets/usdot/flight-delays)).

Everything is plain **Python** (pandas, scikit-learn, Streamlit). All the infrastructure is **Terraform**, and every change goes through **Azure Pipelines** (CI → dev → approval → prod).

---

## Table of contents

1. [What the project does (in 1 minute)](#1-what-the-project-does-in-1-minute)
2. [Architecture](#2-architecture)
3. [Repository structure](#3-repository-structure)
4. [Run it on your laptop first (no Azure)](#4-run-it-on-your-laptop-first-no-azure)
5. [Deploy to Azure, step by step](#5-deploy-to-azure-step-by-step)
6. [Load the real data](#6-load-the-real-data)
7. [The live demo: changing the infrastructure](#7-the-live-demo-changing-the-infrastructure)
8. [How the code works](#8-how-the-code-works)
9. [How it maps to the course](#9-how-it-maps-to-the-course)
10. [Security choices](#10-security-choices)
11. [Costs and cleaning up](#11-costs-and-cleaning-up)
12. [Troubleshooting](#12-troubleshooting)
13. [Questions the jury may ask](#13-questions-the-jury-may-ask)

---

## 1. What the project does (in 1 minute)

1. The 2015 dataset is split into **12 monthly files** and uploaded once to a `source` container. That container plays the role of the data provider.
2. On the **dashboard**, a user picks months to load. They are copied to a `landing` container.
3. Every 10 minutes a **pipeline job** checks `landing`. For each new month it:
   - cleans the file and saves it as Parquet in `silver`;
   - rebuilds the summary tables in `gold`;
   - retrains a model that predicts whether a flight will arrive 15+ minutes late.
4. The **dashboard** reads `gold` and shows:
   - KPIs and trends;
   - an airline ranking and delay causes;
   - an airport map;
   - delay patterns by hour and day;
   - a "will my flight be late?" form.

Two kinds of changes, two different paths:

| Change | How | Goes through Terraform + CI/CD? |
| --- | --- | --- |
| **Data**: load more months | Button on the dashboard's *Data & pipeline* page | No, it's an everyday user action |
| **Infrastructure**: sizes, schedules, retention, environments… | Edit `infra/envs/*.tfvars`, open a pull request | **Yes**: plan → dev → approval → prod (this is the graded live demo) |

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Laptop["One-time, on a laptop"]
        K[Kaggle dataset<br/>flights.csv 5.8M rows] -->|scripts/prepare_data.py| M[12 monthly .csv.gz<br/>+ reference tables]
    end

    subgraph Azure["Azure resource group rg-flights-ENV (all created by Terraform)"]
        subgraph ST["Storage account (Data Lake Gen2)"]
            S[(source)] --> L[(landing)]
            L --> A[(archive<br/>auto-deleted after N days)]
            L --> SI[(silver<br/>Parquet per month)]
            SI --> G[(gold<br/>tables + model)]
        end
        J["Container Apps Job<br/>pipeline (Python)<br/>cron every 10 min"]
        D["Container App<br/>dashboard (Streamlit)<br/>HTTPS"]
        KV[Key Vault<br/>secrets]
        LA[Log Analytics<br/>logs]
    end

    M -->|scripts/upload_source.sh| S
    D -->|"Load months" button| L
    J -->|reads landing, writes silver + gold| ST
    D -->|reads gold| G
    KV -.secrets.-> J
    KV -.secrets.-> D
    J -.logs.-> LA
    D -.logs.-> LA
    U((User)) --> D
```

```mermaid
flowchart LR
    PR[Pull request] --> CI["CI: pytest · fmt · tfsec<br/>terraform test · plan"]
    CI -->|merge to main| B["BUILD: docker build<br/>push to ACR"]
    B --> DEV["CD_DEV: terraform apply<br/>(automatic)"]
    DEV --> AP{Manual approval<br/>environment flights-prod}
    AP --> PROD["CD_PROD: terraform apply"]
```

**Shared resources** (created once by `scripts/bootstrap.sh`, outside Terraform, like TP4): the storage account holding the **Terraform state**, and the **Azure Container Registry** holding the Docker image.

**Per environment** (`dev`, `prod`, created by Terraform):
- resource group;
- storage account with 5 containers and a lifecycle rule;
- Key Vault with 2 secrets;
- Log Analytics workspace;
- Container Apps environment, with the pipeline job and the dashboard app.

**One Docker image, two uses:** the same image (`app/Dockerfile`) runs the dashboard (default command) and the pipeline job (command `python -m flights.pipeline`). If it works locally, it works on Azure.

---

## 3. Repository structure

```
.
├── .azure-pipelines.yml          # CI/CD: CI → BUILD → CD_DEV → CD_PROD (approval)
├── .azure-pipelines-destroy.yml  # manual pipeline to delete an environment
├── docker-compose.yml            # run everything locally without Azure
├── app/                          # all the Python code (one Docker image)
│   ├── Dockerfile
│   ├── requirements.txt          # pinned versions
│   ├── requirements-dev.txt      # + pytest, kagglehub
│   ├── flights/                  # the pipeline package
│   │   ├── config.py             # settings from environment variables
│   │   ├── storage.py            # local folder OR Azure Blob, same interface
│   │   ├── clean.py              # bronze → silver (cleaning rules)
│   │   ├── aggregate.py          # silver → gold (summary tables)
│   │   ├── model.py              # delay prediction (scikit-learn)
│   │   ├── pipeline.py           # the job: landing → silver → gold → model
│   │   ├── loader.py             # used by the dashboard to load months
│   │   └── sample.py             # FAKE data generator (tests / local demo)
│   ├── dashboard/app.py          # Streamlit dashboard (6 pages)
│   └── tests/                    # 22 pytest tests (pipeline + every dashboard page)
├── infra/                        # Terraform
│   ├── versions.tf  providers.tf  main.tf  variables.tf  outputs.tf
│   ├── envs/dev.tfvars  envs/prod.tfvars   # ← the knobs for the demo
│   ├── modules/
│   │   ├── storage/              # ADLS Gen2 + containers + lifecycle rule
│   │   ├── keyvault/             # Key Vault + secrets
│   │   ├── monitoring/           # Log Analytics
│   │   └── container_apps/       # environment + pipeline job + dashboard
│   └── tests/plan.tftest.hcl     # offline Terraform tests (mocked Azure)
└── scripts/
    ├── bootstrap.sh              # one-time: tfstate storage + ACR + providers
    ├── prepare_data.py           # download Kaggle data, split by month
    ├── upload_source.sh          # upload the monthly files to Azure
    └── ci/
        ├── install_tools.sh      # installs Terraform + tfsec on the agent
        └── terraform.sh          # init / workspace / plan / apply / destroy
```

---

## 4. Run it on your laptop first (no Azure)

The storage layer has two backends. Locally, "Blob Storage" is just the folder `./local_storage/`. Nothing else changes.

### Option A: with Docker (closest to Azure)

```bash
docker compose run --rm sample      # creates FAKE data in ./local_storage/source (12 months)
docker compose up dashboard         # http://localhost:8501
```

In the dashboard, open **Data & pipeline**, select a few months and click **Load selected months**. Then, in another terminal, run the job (on Azure it runs on a schedule):

```bash
docker compose run --rm pipeline
```

Refresh the dashboard: all pages now show data.

### Option B: plain Python 3.11

```bash
cd app
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

export STORAGE_MODE=local LOCAL_STORAGE_ROOT=../local_storage   # Windows: set ...
python -m flights.sample --out ../local_storage/source --rows 20000
streamlit run dashboard/app.py          # load months on the Data page, then:
python -m flights.pipeline
```

### Run the tests

```bash
cd app && python -m pytest -q          # 22 tests, ~15 seconds
cd infra && terraform init -backend=false && terraform test   # 4 offline Terraform tests
```

> The fake data (`flights/sample.py`) has exactly the same columns as the Kaggle files, with a made-up delay pattern. It exists only so you can test in seconds. Use the real data for the presentation (section 6).

---

## 5. Deploy to Azure, step by step

Do these steps **in order**. Steps 1 to 3 are done **once**, by **one** member of the group.

### Step 0: prerequisites

- An **Azure for Students** subscription (or any subscription where you are *Owner*).
- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), then `az login`.
- An **Azure DevOps** organization and project ([dev.azure.com](https://dev.azure.com)).
- The code in a **GitHub** repository (branch `main`). Add your teammates as collaborators (chapter 4).
- ⚠️ **Do this today:** a new Azure DevOps organization has no free build agent until Microsoft approves it, which can take a few days. Request it with the form at <https://aka.ms/azpipelines-parallelism-request>. If you can't wait, see [Troubleshooting](#12-troubleshooting).

### Step 1: check which Azure regions you are allowed to use

Student subscriptions only allow some regions. In the Azure portal, open **Policy → Assignments** and look for **Allowed locations**. The project is deployed in `switzerlandnorth`. Container Apps doesn't exist in every region (for example not in `denmarkeast`), so pick a region that is both allowed and offers Container Apps: `bash scripts/diagnose.sh` checks both. If needed, change `location` in `infra/envs/dev.tfvars` and `infra/envs/prod.tfvars`.

### Step 2: bootstrap (creates the Terraform state storage and the image registry)

```bash
bash scripts/bootstrap.sh                 # or: bash scripts/bootstrap.sh westeurope
```

At the end it prints 3 values. Copy them into **both** `.azure-pipelines.yml` and `.azure-pipelines-destroy.yml`:

```yaml
tfstateResourceGroup:  'rg-flights-bootstrap'
tfstateStorageAccount: 'tfstateflightsxxxxxxxx'
acrName:               'acrflightsxxxxxxxx'
```

### Step 3: configure Azure DevOps (one time)

1. **Service connection** (how the pipeline logs in to Azure):
   - *Project settings → Service connections → New service connection → Azure Resource Manager*.
   - Choose **Workload identity federation (automatic)** (or *Service principal (automatic)*, both work).
   - Scope level: **Subscription**. Pick your subscription and leave *Resource group* **empty**.
   - Name: **`sc-flights`**. Tick **Grant access permission to all pipelines**.
2. **Production approval** (do this **before** the first run, otherwise prod deploys without approval):
   - *Pipelines → Environments → New environment*. Name: **`flights-prod`**, resource: *None*.
   - Open it → **⋮ → Approvals and checks → Approvals**, then add yourself and your teammates.
3. **The pipelines**:
   - *Pipelines → New pipeline → GitHub*. Select your repository, then *Existing Azure Pipelines YAML file* → `/.azure-pipelines.yml` → **Run**.
   - Optional: repeat with `/.azure-pipelines-destroy.yml` and rename it "destroy".
4. **Protect `main`** (chapter 5): do this **after** the pipeline has run at least once, otherwise GitHub doesn't list its check yet.
   - On GitHub: repo *Settings → Branches → Add classic branch protection rule* (or *Settings → Rules → Rulesets → New branch ruleset*). Branch name pattern: `main`.
   - Tick **Require a pull request before merging** (untick *Require approvals* if you work alone).
   - Tick **Require status checks to pass before merging**, search `Azure` and select the pipeline's check.
   - On a **private** repo, this needs GitHub Pro/Team (free with GitHub Education), or make the repo public.

### Step 4: first deployment

Push to `main` (or click *Run*). The pipeline:

1. **CI** runs the Python tests, `terraform fmt`, `tfsec`, `terraform test` and `terraform plan`.
2. **BUILD** builds the Docker image and pushes it to your registry.
3. **CD_DEV** runs `terraform apply` for dev. The first time takes about 5 to 10 minutes.
4. **CD_PROD** waits for your approval. Click **Review → Approve**, then it deploys prod.

> **Prod is currently turned off** (`deployProd: 'false'` in `.azure-pipelines.yml`), so CD_PROD shows as *skipped*. Our Azure for Students subscription allows only **one** Container Apps environment, and dev uses it (error `MaxNumberOfGlobalEnvironmentsInSubExceeded`). The prod stage, its approval gate and `envs/prod.tfvars` are kept as is: set `deployProd: 'true'` on a subscription that allows a second environment.

At the end of each CD stage, the log shows the outputs:

```
dashboard_url        = "https://ca-flights-dev-dashboard.<random>.switzerlandnorth.azurecontainerapps.io"
key_vault_name       = "kv-flights-dev-ab12cd"
pipeline_job_name    = "caj-flights-dev-pipeline"
resource_group_name  = "rg-flights-dev"
storage_account_name = "stflightsdevab12cd"
```

### Step 5: open the dashboard

Open `dashboard_url`. The first visit can take about 15 seconds, because the app scales to zero when unused. The *Data & pipeline* page is password-protected. The password was generated by Terraform and stored in Key Vault. To read it, first add your own object ID to `key_vault_admin_object_ids` in the tfvars (`az ad signed-in-user show --query id -o tsv`) and redeploy. Then:

```bash
az keyvault secret show --vault-name <key_vault_name> --name dashboard-admin-password --query value -o tsv
```

### Optional: commit the provider lock file (chapter 4)

```bash
cd infra && terraform init -backend=false && git add .terraform.lock.hcl && git commit -m "Pin provider versions"
```

---

## 6. Load the real data

```bash
pip install -r app/requirements-dev.txt
python scripts/prepare_data.py            # downloads from Kaggle, writes data/source/ (a few minutes)
bash scripts/upload_source.sh dev         # and/or: bash scripts/upload_source.sh prod
```

`prepare_data.py` uses `kagglehub`. If Kaggle asks for credentials, create an API token on kaggle.com (*Settings → API → Create New Token*) and follow the [kagglehub instructions](https://github.com/Kaggle/kagglehub#authenticate). The `data/` folder is in `.gitignore`: never commit the dataset.

Then, on the dashboard:
1. *Data & pipeline* → select e.g. January to March → **Load selected months**.
2. Wait for the next run (every 10 minutes), or start the job immediately:
   ```bash
   az containerapp job start -g rg-flights-dev -n caj-flights-dev-pipeline
   ```
3. Refresh. The last-run section shows rows in/out per month and the model's score.

**Known data issue:** in the real dataset, **October uses numeric airport IDs** instead of 3-letter codes. The cleaning step removes flights whose airports are not in `airports.csv`, so most of October is dropped. The dashboard reports this in the data-quality table. It's a good thing to mention in the presentation: the pipeline detects and reports bad data instead of hiding it.

**Measured performance** (all 12 months loaded at once, 5.4 million rows kept): about 25 seconds and 1.2 GB of memory peak. That fits in dev (1 vCPU / 2 GiB) and prod (2 vCPU / 4 GiB).

---

## 7. The live demo: changing the infrastructure

The jury asks for an infrastructure change. You make it in a `.tfvars` file and let the CI/CD deploy it. Every row below is a change of one or two lines:

| The jury asks… | Change in `infra/envs/<env>.tfvars` | What you show afterwards |
| --- | --- | --- |
| "Keep raw files only 3 days" | `archive_retention_days = 3` | Storage account → *Lifecycle management* rule |
| "Run the pipeline every 5 minutes" | `pipeline_cron = "*/5 * * * *"` | Job → *Configuration* (the dashboard shows the schedule too) |
| "Give the pipeline more power" | `pipeline_cpu = 2` (memory follows automatically) | Job → *Containers*: 2 vCPU / 4 GiB |
| "No cold start for the dashboard in prod" | `dashboard_min_replicas = 1` | App → *Scale*: min 1 replica |
| "Allow scaling under load" | `dashboard_max_replicas = 3` | App → *Scale* |
| "Stop retraining the model" | `train_model = false` | Dashboard → Data page: model "disabled" |
| "Add a cost-center tag" | `tags = { owner = "...", cost_center = "esgi" }` | Every resource → *Tags* |
| "Create a test environment" | new file `envs/test.tfvars` + a CD stage | New resource group `rg-flights-test` |

**Demo script (about 5 minutes):**

```bash
git checkout -b feature/modif-retention      # branch naming from chapter 4
# edit infra/envs/dev.tfvars and prod.tfvars
git commit -am "Reduce archive retention to 3 days" && git push -u origin feature/modif-retention
```

1. Open a **pull request** on GitHub. CI runs. Show the `terraform plan` step: *"1 to change"*.
2. **Merge** (the merge owner, chapter 4). BUILD → CD_DEV applies automatically.
3. Show the change in the Azure portal (dev).
4. **Approve** CD_PROD and show the change in prod. *(Skipped while prod is turned off, see section 5, step 4: edit only `dev.tfvars` for the demo.)*

Tip: rehearse once, and keep the infrastructure deployed the day before. In-place changes like these apply in 1 to 2 minutes. Avoid changes that recreate the whole Container Apps environment during the demo.

---

## 8. How the code works

### Pipeline job (`app/flights/pipeline.py`)

```
landing/flights_2015_03.csv.gz
   │  clean.read_raw_csv()      keep 20 of the 31 columns, airport codes as text
   │  clean.clean_month()       5 cleaning rules, quality report
   ▼
silver/flights/2015-03.parquet  + silver/quality/2015-03.json
   │  (raw file moved to archive/)
   │  aggregate.build_gold()    7 summary tables over ALL loaded months
   ▼
gold/tables/*.parquet           monthly, airlines, airports, hourly, weekday_month, delay_causes, cancellations
gold/model/model.joblib         model.train() on up to 300,000 flights
gold/status.json                what the dashboard shows on the Data page
```

- **Cleaning rules:**
  1. Drop rows with a missing key field.
  2. Drop rows whose airports are unknown (this is what removes most of October).
  3. Treat empty delay-cause minutes as 0.
  4. `IS_DELAYED` = arrived 15+ minutes late, the U.S. DOT definition.
  5. Leave `IS_DELAYED` empty for cancelled or diverted flights.
- **Re-runnable:** each month is written to its own file and overwritten if reloaded, so loading a month twice never duplicates data.
- **Robust:** a bad file is moved to `archive/rejected/` or `archive/failed/`. The other files are still processed, and the job exits with an error code so the failure appears in Azure.
- **Cheap when idle:** if `landing` is empty, the job stops after a few seconds.

### Model (`app/flights/model.py`)

- **Task:** classify whether a flight will arrive 15+ minutes late. The model is a `HistGradientBoostingClassifier`.
- **Inputs:** airline, origin, destination, month, day of week, scheduled hour and distance. These are only facts known **before** departure. Actual departure delay is excluded on purpose, because it would "leak" the answer.
- **Evaluation:** ROC AUC on a 20% held-out set. Expect a modest score, around 0.6 to 0.7. Delays depend a lot on weather and traffic on the day, which these inputs don't contain. Say so honestly, and treat the model as a risk indicator, not an oracle.

### Dashboard (`app/dashboard/app.py`)

There are 6 pages: Overview, Airlines, Airports (map), Delay patterns, *Will my flight be late?* and Data & pipeline. It only reads `gold` (cached for 60 seconds), and only the Data page writes (copies to `landing`).

---

## 9. How it maps to the course

| Course | Where in this project |
| --- | --- |
| Ch. 1: DevOps, IaC | Everything is code: infra (Terraform), app (Docker), pipeline (YAML) |
| Ch. 2: Azure | Resource groups, Storage, Key Vault, Container Apps, Log Analytics, ACR, naming and tags |
| Ch. 3: Terraform, state, modules | 4 modules, `variables.tf` / `outputs.tf` / `.tfvars`, remote state in Azure Blob |
| Ch. 4: Git collaboration | `feature/add-*` / `feature/modif-*` branches, PRs, one merge owner, Terraform `.gitignore`, lock file |
| Ch. 5: CI | `fmt -check`, `validate`, **tfsec**, **terraform test**, `plan` + artifact, pytest, badge, protected `main` |
| Ch. 6: CD | Multi-stage dev → prod, **workspaces** + `envs/*.tfvars`, **manual approval** (Azure DevOps environment) |
| Ch. 7: Secrets | **Key Vault** holds the storage connection string and the dashboard password; nothing secret in Git; secrets passed to containers as *secrets*, never as plain variables |
| TP4 | `scripts/bootstrap.sh` creates the tfstate storage the same way |
| TP7 | `scripts/ci/terraform.sh`: `workspace select dev \|\| workspace new dev`, `-var-file=envs/dev.tfvars` |
| TP8 | Containers reading their credentials from secrets |

**Differences from the TPs, and why:**
- **Azure provider 4.x instead of 3.x.** 4.x is the current major version. It requires `subscription_id`, which comes from `ARM_SUBSCRIPTION_ID`, and it renamed a few arguments (e.g. `storage_account_id` on containers).
- **The CD runs `terraform apply` with the tfvars, like TP7,** rather than re-applying the CI plan artifact. The CI plan is published for review. Re-planning at apply time keeps the dev and prod stages independent.
- **Real approval gate.** TP7 used `sleep 10`. Here, prod waits for an approval on an Azure DevOps *Environment*.

---

## 10. Security choices

- **No secret in Git.** The storage connection string and the dashboard password exist only in the Terraform state (remote, private) and in **Key Vault**. Containers receive them as Container Apps *secrets*.
- **Key Vault access policies,** not RBAC. They take effect instantly, so the first deployment never fails while waiting for a role assignment to propagate. The pipeline identity can manage secrets; people listed in `key_vault_admin_object_ids` can only read them.
- **Purge protection** is on in prod and off in dev, so dev can be destroyed and recreated freely.
- **Storage:** private containers only, TLS 1.2 minimum, HTTPS only.
- **Accepted tfsec findings** (marked `#tfsec:ignore` with a justification in `modules/keyvault/main.tf`):
  - *Key Vault network ACL:* the Microsoft-hosted pipeline agents have changing IP addresses, so a "deny by default" firewall would block deployments. Access is still controlled by Entra ID and access policies.
  - *Purge protection:* see above.
- **Container registry admin credentials** are used to pull the image. That's the simplest setup that works on the first deployment. **Possible improvement:** managed identities with the `AcrPull` and `Storage Blob Data Contributor` roles. That needs the pipeline to be allowed to create role assignments (*User Access Administrator*), and handling the delay before new roles take effect.

---

## 11. Costs and cleaning up

Rough monthly costs **if left running** (check the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/) for your region):

| Resource | Cost driver | Rough cost |
| --- | --- | --- |
| Container Registry (Basic) | fixed per day | ~5 $/month |
| Container Apps (job + dashboard) | per second of use; scales to zero; monthly free grant | ~0 to a few $ |
| Storage | ~1 GB of data | < 1 $ |
| Log Analytics | GB ingested, capped at 0.5 GB/day | < 2 $ |
| Key Vault | per 10,000 operations | ~0 |

`dashboard_min_replicas = 1` keeps a replica running all the time, which costs roughly 30 $/month. Use it only for the demo day.

**Delete an environment** when you don't need it: run the **destroy pipeline** (`.azure-pipelines-destroy.yml`) and choose `dev` or `prod`. To recreate it, re-run the main pipeline, then re-upload the data (section 6).

**At the very end of the project**, also delete the bootstrap resources:

```bash
az group delete -n rg-flights-bootstrap
```

---

## 12. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| *"No hosted parallelism has been purchased or granted"* | New Azure DevOps org | Request the free grant: <https://aka.ms/azpipelines-parallelism-request> (takes a few days). Meanwhile, deploy from your laptop, see [Deploy without the pipeline](#deploy-without-the-pipeline-fallback) below |
| *RequestDisallowedByPolicy* / *location not allowed* | Region forbidden on your subscription | Section 5, step 1: change `location` in both tfvars and re-run the bootstrap with that region |
| *MissingSubscriptionRegistration* / *namespace not registered* | Resource provider not registered | Re-run `bash scripts/bootstrap.sh` (it registers them) |
| *Quota exceeded* / *cores* | Student vCPU quota | Lower `pipeline_cpu` (e.g. 1) |
| Pipeline can't find the service connection | Name mismatch or not authorized | The name must be exactly `sc-flights`, with "Grant access to all pipelines" ticked |
| `terraform init`: *storage account not found* | `tfstateStorageAccount` still `CHANGE_ME` | Paste the bootstrap values into both pipeline YAML files |
| *MaxNumberOfGlobalEnvironmentsInSubExceeded: cannot have more than 1 Container App Environments* | The subscription allows only one Container Apps environment (Azure for Students), and another one exists (another project, or prod) | List them with `az containerapp env list -o table` and delete the unused one. This is why prod is turned off (`deployProd`) |
| Prod deployed without asking for approval | Environment `flights-prod` created by the pipeline itself | Add the approval (step 3.2); it applies from the next run |
| Dashboard says "No data yet" | No month processed yet | Upload data (section 6), load months, `az containerapp job start ...` |
| *Data* page says no monthly file in `source` | Data not uploaded to this environment | `bash scripts/upload_source.sh dev` |
| A month shows an error on the Data page | Bad file in `landing` | It's in `archive/failed/`. See the job logs: Job → *Execution history* → *Logs* |
| *ExpressEnvironmentResourceNotSupported: 'Job' resources are not supported on express environments* | Azure created a Container Apps "express" environment, which has no jobs. A `Consumption` workload profile alone does not prevent it | Fixed in `modules/container_apps/main.tf`: an `azapi_resource_action` PATCHes the environment with `environmentMode = "WorkloadProfiles"` (azurerm cannot set it), and the job waits for it. If it still fails, delete the environment and the dashboard in the portal, then re-run the pipeline |
| Key Vault name already exists | A soft-deleted vault with that name | Can't happen with the random suffix; if it does, `az keyvault purge -n <name>` |

To see the job's logs: Azure portal → `caj-flights-<env>-pipeline` → **Execution history** → a run → **Console logs**. You can also query `ContainerAppConsoleLogs_CL` in Log Analytics.

### Deploy without the pipeline (fallback)

Use this only while waiting for the Azure DevOps agent; the graded demo must go through the pipeline. Requirements: Terraform ≥ 1.6, Docker and `az login`.

```bash
ACR=<acrName from bootstrap>
az acr login -n $ACR
docker build -t $ACR.azurecr.io/flights:latest app && docker push $ACR.azurecr.io/flights:latest

TFSTATE_RG=rg-flights-bootstrap TFSTATE_SA=<tfstateStorageAccount> ACR_NAME=$ACR \
  bash scripts/ci/terraform.sh apply dev latest
```

When the pipeline runs later it uses the same state, so nothing is duplicated. The Key Vault access policy simply switches to the pipeline's identity.

---

## 13. Questions the jury may ask

- **Why is the Terraform state remote?** It's shared by the group and the pipeline, it's locked during an `apply` (blob lease), and it contains secrets, so it must never be in Git (chapter 3).
- **Workspaces or separate tfvars?** Both. Workspaces give one isolated state per environment, and tfvars give the per-environment values.
- **What if someone changes a resource in the portal?** The next `terraform plan` shows the drift, and the next `apply` puts the resource back to what the code says.
- **How do you roll back?** Revert the merge commit on `main`. The pipeline redeploys the previous configuration, and the previous image tag is still in the registry.
- **Why Parquet?** It stores data by column, compressed and typed. The dashboard reads only the columns it needs, and the files are much smaller than the CSVs.
- **Why bronze/silver/gold?** Raw data is kept untouched (archive), cleaned data is reusable (silver), and the dashboard only reads small, ready tables (gold).
- **Why not Spark?** At 5.8 million rows, pandas processes everything in about 25 seconds with about 1.2 GB of memory (measured). Spark clusters (Databricks, HDInsight) are not usable with the 4-vCPU quota of student subscriptions. Processing month by month is what keeps memory bounded, and the same pattern would carry over to Spark if the volume grew 100×.
- **Is the model good?** It is honest, not great: it uses only pre-departure information, and the score is shown on the dashboard. Adding weather data would be the next step.