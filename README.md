<div align="center">

# FraudLoop

### Transaction scoring. Automated delivery. Observable operations.

A compact fraud-scoring service built to demonstrate an end-to-end DevOps workflow.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Jenkins](https://img.shields.io/badge/CI%2FCD-Jenkins-D24939?style=flat-square&logo=jenkins&logoColor=white)
![Docker](https://img.shields.io/badge/Containers-Docker-2496ED?style=flat-square&logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Runtime-Kubernetes-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![Ansible](https://img.shields.io/badge/Provisioning-Ansible-EE0000?style=flat-square&logo=ansible&logoColor=white)

[![Docker Hub](https://img.shields.io/badge/Docker%20Hub-fraudloop--scorer-2496ED?style=flat-square&logo=docker&logoColor=white)](https://hub.docker.com/r/kaushalrajpuwar/fraudloop-scorer)

**[Container image](https://hub.docker.com/r/kaushalrajpuwar/fraudloop-scorer) · [Setup guide](docs/SETUP-GUIDE.md) · [Project report](docs/Report.pdf) · [Architecture](#architecture) · [Quick start](#quick-start) · [Team](#team)**

</div>

---

## Overview

FraudLoop accepts a simulated card transaction and returns a risk score, an **ALLOW** or **BLOCK** recommendation, and the features influencing that result. No real payment is processed.

The application stays intentionally small. The engineering focus is the system around it: reproducible provisioning, automated tests, model quality checks, container publishing, Kubernetes deployment, secrets management and centralized logging.

> **Scope:** a local DevOps and MLOps demonstration, not a production payment-security service.

## Highlights

- **Automated delivery:** GitHub changes flow through Jenkins to Docker Hub and Kubernetes.
- **Model quality gate:** training must reach a minimum PR-AUC of 0.60 before the pipeline proceeds.
- **Reproducible data:** 50,000 synthetic transactions generated with a fixed seed, without external dataset downloads.
- **Explainable scoring:** feature contributions accompany model output.
- **Kubernetes operations:** replicas, health checks, rolling updates, HPA and a disruption budget.
- **Secrets integration:** a Vault-managed key signs responses using HMAC, with a visible fallback when Vault is unavailable.
- **Centralized logs:** structured events flow through Logstash into Elasticsearch and Kibana.
- **Configuration as code:** Ansible provisions the platform; Jenkins startup scripts configure users, credentials and jobs.

## Architecture

~~~mermaid
flowchart TD
    GitHub[GitHub repository] -->|SCM polling| Jenkins[Jenkins in Docker Compose]
    Ansible[Ansible provisioning] -.-> Jenkins
    Ansible -.-> Cluster
    Jenkins --> Checks[Lint and tests]
    Checks --> Training[Train model and quality gate]
    Training --> Image[Build container image]
    Image --> Registry[Docker Hub]
    Jenkins -->|Deploy commit-tagged image| App
    Registry -->|Image pull| App
    subgraph Cluster[Local Kubernetes cluster with k3d]
        Ingress[Ingress and Service] --> App[FastAPI scoring replicas]
        HPA[Horizontal Pod Autoscaler] -.-> App
        Vault[HashiCorp Vault] -->|Signing key| App
        App -->|JSON logs over TCP| Logstash
        Logstash --> Elasticsearch
        Elasticsearch --> Kibana
    end
~~~

### Delivery pipeline

~~~text
Checkout → CI image → Lint → Tests → Train + quality gate
         → Application image → Docker Hub → Kubernetes → Smoke test
~~~

Images carry the source commit hash. The dashboard displays build and model identity so a deployed version can be traced back to its pipeline run.

## Technology

| Layer | Tools | Responsibility |
| :--- | :--- | :--- |
| Application | Python, FastAPI, vanilla HTML/CSS/JavaScript | Scoring API and dashboard |
| Machine learning | scikit-learn, pandas, NumPy | Synthetic data and logistic regression |
| Continuous delivery | Jenkins, GitHub | Tests, training, publishing and deployment |
| Packaging | Docker, Docker Hub | Application and CI images |
| Provisioning | Ansible | Cluster, ELK, Vault and Jenkins roles |
| Runtime | k3d, K3s, Kubernetes | Local orchestration and autoscaling |
| Secrets | HashiCorp Vault | Policy-scoped access to the signing key |
| Logging | Elasticsearch, Logstash, Kibana | Storage, search and visualization |

## Quick start

### Prerequisites

Python 3.12, Git, Docker with a running daemon, kubectl, k3d and Ansible. Ansible also needs the Kubernetes Python dependency. An 8 GB host is the practical minimum; more memory is preferable when running Jenkins and ELK together.

**New machine or Windows/WSL2? Start with the [setup guide](docs/SETUP-GUIDE.md).** Run each block only after the previous one succeeds.

### 1. Clone and prepare

~~~bash
git clone https://github.com/KaushalrajPuwar/fraudloop.git
cd fraudloop
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python ml/generate_data.py
python ml/train.py
~~~

### 2. Configure Jenkins

~~~bash
cp compose/.env.example compose/.env
~~~

Edit the environment file with your admin credentials and Docker Hub username/token. **Never commit secrets.** If using another Docker Hub namespace, update the application image reference and Jenkins image name as described in the setup guide.

### 3. Provision and deploy

~~~bash
(cd ansible && ansible-playbook site.yml)
kubectl apply -f k8s/
kubectl -n fraudloop rollout status deployment/scorer --timeout=600s
bash scripts/smoke.sh http://fraudloop.localhost:8080
~~~

The first deployment expects the configured application image to be available in Docker Hub. For local image building and importing, follow the setup guide. If a saved cluster is stopped, start it with k3d before provisioning.

### Local addresses

| Service | Address | Requirement |
| :--- | :--- | :--- |
| FraudLoop | http://fraudloop.localhost:8080 | Application deployment ready |
| Jenkins | http://localhost:8090/job/fraudloop/ | Compose service running |
| Kibana | http://localhost:5601/app/dashboards#/view/fl-dashboard | Port-forward below |
| API documentation | http://fraudloop.localhost:8080/docs | Application deployment ready |

In a separate terminal, leave the Kibana connection running:

~~~bash
kubectl -n logging port-forward svc/kibana 5601:5601
~~~

Then provision its dashboard from the project root:

~~~bash
.venv/bin/python scripts/kibana_setup.py --url http://localhost:5601
~~~

## Demo workflow

1. **Score one transaction** and inspect its decision and feature explanation.
2. **Generate traffic** with the command below. It stops automatically after 30 seconds.
3. **Inspect Kibana** to see volume, decision distribution and scoring latency.
4. **Push a small change** and follow the specific new Jenkins build. SCM polling checks for changes every two minutes once registered.
5. **Refresh the application after deployment** to show the updated build number and commit hash.
6. **Inspect Kubernetes** to show replicas, routing and the autoscaler.

~~~bash
.venv/bin/python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 10 --duration 30
kubectl -n fraudloop get pods,svc,ingress,hpa
~~~

<details>
<summary><strong>How to read the dashboard</strong></summary>

- **Scored, Blocked and Block rate** describe the browser-cached sample, capped at 200 transactions. They are not cluster-wide lifetime totals.
- **Kibana** counts indexed scoring events in the selected time range. Its percentage can differ from the application sample.
- **Freeze** pauses display updates, not server-side scoring.
- **Signing key source** must read **vault** to demonstrate a successful Vault fetch. **generated** means the service used its fallback.
- **Risk score** is the class-weighted model output, not a calibrated guarantee of fraud likelihood. The trained threshold is shown separately.

</details>

## Development and validation

~~~bash
.venv/bin/python -m pytest
.venv/bin/ruff check app ml tests scripts
~~~

The existing suite contains 14 tests covering API contracts and model behavior. Historical end-to-end runs include successful Jenkins builds, registry publishing, deployment and smoke checks. The technology badges above are labels, not live build-status indicators.

### Drift-check extension

A feature-distribution checker and scheduled Jenkins job are included as an extension.

~~~bash
.venv/bin/python ml/drift_check.py --url http://fraudloop.localhost:8080
~~~

Exit codes are **0** for no drift, **2** for detected drift and **3** for an unavailable baseline or service. The standalone checker was exercised. **The scheduled job still needs workspace and baseline-artifact integration fixes before claiming a verified automatic retraining loop.** Retraining currently uses generated training data, not newly collected production labels.

## Repository layout

~~~text
fraudloop/
├── app/          Scoring service and browser dashboard
├── ml/           Dataset generation, training and drift checks
├── tests/        API and model tests
├── docker/       Application and CI image definitions
├── k8s/          Kubernetes manifests
├── ansible/      Platform provisioning roles
├── jenkins/      Delivery and drift pipeline definitions
├── compose/      Jenkins container and startup configuration
├── scripts/      Preflight, load generation, smoke and Kibana setup
└── docs/         Setup guide, final report and screenshots
~~~

## Stop without deleting data

Stop traffic generators and port-forwards with Ctrl-C, then run from the repository root:

~~~bash
docker compose -f compose/docker-compose.yml down
k3d cluster stop fraudloop
~~~

This preserves the Jenkins named volume and cluster state. Quit Docker Desktop afterwards to release its VM resources.

## Project boundaries

- Synthetic data and simulated decisions only. No real payment processing.
- Vault uses development mode; Elasticsearch security is disabled for this local demonstration.
- Docker socket access gives Jenkins broad access to the local daemon. Do not expose this setup publicly.
- The two-node cluster does not provide infrastructure-level high availability.
- Restarts under sustained heavy load were observed and remain a tuning item. Rehearse load tests on the demo machine.
- Offline dataset generation does not mean an entirely offline first setup. Image pulls, dependency installation and registry publishing require network access.

## Team

### ChaasBetterThanLassi

**CSE 816 Software Production Engineering**

| Member | Roll number | GitHub |
| :--- | :--- | :--- |
| Kaushalraj Puwar | IMT2023063 | [@KaushalrajPuwar](https://github.com/KaushalrajPuwar) |
| Harsh Gupta | IMT2023121 | [@reverent2005](https://github.com/reverent2005) |

---

<div align="center">

**[Read the setup guide](docs/SETUP-GUIDE.md) · [Download the report](docs/Report.pdf) · [Browse the source](https://github.com/KaushalrajPuwar/fraudloop)**

Built for demonstrating software delivery, not adding application complexity.

</div>
