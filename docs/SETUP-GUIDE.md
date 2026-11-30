# FraudLoop — Complete Setup Guide

A from-scratch guide for someone who has never seen this project. It assumes
you know nothing about it and takes you to a working, verified system.

Written for both people and AI agents. Every command is copy-pasteable, and
every step says what success looks like.

**Repository:** https://github.com/KaushalrajPuwar/fraudloop (public)

---

## Contents

- [Part 0 — Start here](#part-0--start-here)
- [Part 1 — Before you install](#part-1--before-you-install)
- [Part 2 — Install on Windows](#part-2--install-on-windows)
- [Part 3 — Install on Linux or macOS](#part-3--install-on-linux-or-macos)
- [Part 4 — Get the code running](#part-4--get-the-code-running)
- [Part 5 — Bring up the platform](#part-5--bring-up-the-platform)
- [Part 6 — Docker Hub](#part-6--docker-hub)
- [Part 7 — Configure Jenkins](#part-7--configure-jenkins)
- [Part 8 — Kibana](#part-8--kibana)
- [Part 9 — Understanding the dashboard](#part-9--understanding-the-dashboard)
- [Part 10 — Verification checklist](#part-10--verification-checklist)
- [Part 11 — The demo](#part-11--the-demo)
- [Part 12 — Everyday operations](#part-12--everyday-operations)
- [Part 13 — Troubleshooting](#part-13--troubleshooting)
- [Part 14 — Reference](#part-14--reference)
- [Part 15 — What remains, in order](#part-15--what-remains-in-order)

**Short on time?** Read [0.6 Current state](#06-current-state--what-is-done-and-what-is-not)
and [Part 15](#part-15--what-remains-in-order) first — they tell you what is
already built and exactly what is left.

---

# Part 0 — Start here

## 0.1 What is this project?

FraudLoop is **two things at once**, and the difference matters:

1. **A small fraud-scoring web service.** You send it a card transaction, it
   replies with a fraud probability and a BLOCK or ALLOW decision. It is about
   450 lines of Python. It is deliberately boring.

2. **A complete automated delivery pipeline wrapped around it.** Push a commit
   and, with no human involvement, the code is tested, a model is retrained and
   quality-checked, a container image is built and published, the cluster is
   updated, and the logs show up in a dashboard.

**The second one is the project.** The course is *Software Production
Engineering*, and the marking scheme rewards DevOps engineering, not application
complexity. The fraud service exists only to give the pipeline something real to
build, test, deploy, and observe.

If you remember one sentence: **the app is the excuse, the pipeline is the work.**

## 0.2 What the marking actually rewards

The course PDF gives 30 marks:

| Marks | What it is | How this project earns it |
|---|---|---|
| **20** | A working, deployable project | The pipeline runs end to end and the app is live on Kubernetes |
| **3** | Vault, Ansible roles, Kubernetes HPA | All three are implemented |
| **2** | Innovation | Drift-triggered automatic retraining |
| **5** | A domain-specific project | MLOps × Finance |

Note the shape: **20 of 30 marks ride on "does it work"**. That is why this guide
is so long — a demo that fails costs more than any feature is worth.

## 0.3 The seven pieces

| Piece | What it is | Why it exists |
|---|---|---|
| **The app** | FastAPI service, one container | The thing being deployed |
| **Jenkins** | CI/CD server, runs on your machine in Docker | Builds, tests, and ships the app automatically |
| **k3d cluster** | A real Kubernetes cluster running inside Docker | Where the app runs |
| **Docker Hub** | Public image registry | Where the built image is stored |
| **Ansible** | Configuration management | Sets up the cluster and everything on it, from one command |
| **Vault** | Secrets manager | Holds the app's signing key |
| **ELK** | Elasticsearch + Logstash + Kibana | Collects and displays the app's logs |

Everything runs **on your laptop**. There is no cloud bill and no external
service except Docker Hub, which is free.

## 0.4 What happens when someone pushes code

This is the single most important thing to understand. Read it twice.

```
You run:  git push
   │
   ▼
GitHub notifies Jenkins (or Jenkins polls every 2 minutes)
   │
   ▼
Jenkins runs jenkins/Jenkinsfile, stage by stage:
   │
   ├─ 1. Checkout ............ pull the commit
   ├─ 2. CI image ............ build a Python image with test dependencies
   ├─ 3. Lint ................ ruff — style and obvious bugs
   ├─ 4. Test ................ pytest — 14 tests must pass
   ├─ 5. Train + gate ........ retrain the model; FAIL THE BUILD if PR-AUC < 0.60
   ├─ 6. Build image ......... docker build, with the commit SHA baked in
   ├─ 7. Push ................ docker push to Docker Hub
   ├─ 8. Deploy .............. kubectl set image -> Kubernetes rolls out new pods
   └─ 9. Smoke test .......... exec into a pod and hit /readyz
   │
   ▼
The new version is live. Refresh the dashboard: the build number changed.
```

If any stage fails, **nothing is deployed**. That is the point — a bad model or
broken code cannot reach production.

## 0.5 Glossary

Terms you will see in the commands and in conversation.

| Term | Plain meaning |
|---|---|
| **Cluster** | A group of machines (here: containers pretending to be machines) that run your app |
| **Pod** | The smallest unit Kubernetes runs — usually one container |
| **Deployment** | A Kubernetes object that keeps N copies of a pod running |
| **Replica** | One copy of your app. Two replicas = two pods |
| **Rollout** | Replacing old pods with new ones without downtime |
| **HPA** | Horizontal Pod Autoscaler — adds replicas when CPU is high |
| **Ingress** | The front door that routes outside traffic to a service |
| **Namespace** | A folder for Kubernetes objects. We use `fraudloop`, `logging`, `vault` |
| **Image** | A packaged, immutable snapshot of an application |
| **Registry** | Where images are stored. Ours is Docker Hub |
| **Pipeline** | The automated sequence Jenkins runs |
| **Quality gate** | A check that fails the build if a metric is too low |
| **Drift** | When live data stops looking like the data the model was trained on |
| **Playbook** | An Ansible script that configures machines |
| **Role** | A reusable, self-contained chunk of an Ansible playbook |
| **Port-forward** | Tunnelling a cluster service to your laptop so a browser can reach it |

## 0.6 Current state — what is done and what is not

Read this before you start. It tells you what you are inheriting and what you
are expected to finish.

### Built and verified

| Component | State | Evidence |
|---|---|---|
| Application + dashboard | Working | 14 tests pass, dashboard renders, screenshots in `docs/images/` |
| Container image | Working | builds to 546 MB, runs non-root, healthcheck passes |
| Kubernetes manifests | Working | deployed and serving on `fraudloop.localhost:8080` |
| Ansible playbook | Working | full from-scratch run: 28 tasks, 0 failures |
| ELK stack | Working | logs indexed; index template pins aggregatable field types |
| Vault integration | Working | app reports `source: vault` with a scoped token |
| HPA | Working | scales 2 → 6 under load, back down after |
| Zero-downtime rollout | Working | 5,600/5,600 requests during a rolling restart |
| Drift detection | Working | clean data exits 0, drifted data exits 2 |
| **Docker Hub push** | Working | image pushed and pulled back by the cluster |
| **Jenkins configuration** | Working | admin, credential and both jobs created from code on first boot |
| **The pipeline itself** | **Green end to end** | build #3: all nine stages, deploy set the image, smoke test passed |

### Still to do

| Item | Why it matters | Where |
|---|---|---|
| **Kibana panels not visually confirmed** | The saved objects import and the fields now aggregate, but nobody has looked at the rendered dashboard | Part 8 |
| **GitHub webhook** | Optional; the pipeline polls SCM every two minutes instead | Part 7.6 |
| **Report (4–6 pages)** | A graded deliverable | — |
| **Screen recording** | Backup for the live demo | — |
| **Contribution statement** | Signed by both members | — |

The pipeline has now executed successfully at least once. That is the
difference between "we built a pipeline" and "the pipeline works", and it is
what the 20-mark criterion measures.

Do not assume every build is green, though. Five runs produced three genuine
pipeline bugs and one network flake before the first success; all four are
listed with their symptoms in Part 7.8.

---

# Part 1 — Before you install

## 1.1 Hardware

| | Minimum | Comfortable |
|---|---|---|
| RAM | 8 GB | 16 GB |
| Free disk | 20 GB | 40 GB |
| CPUs | 4 | 6+ |

**8 GB is the practical floor.** The stack uses about 2.7 GB inside Docker plus
whatever your OS needs. On 8 GB you must close browsers and chat apps during the
demo — Elasticsearch gets killed without the headroom. This is not a
preference, it is a hard limit.

## 1.2 Accounts you need

| Account | Why | Cost |
|---|---|---|
| **GitHub** | The repository lives there | Free |
| **Docker Hub** | Images are pushed there | Free |

You also need to be **added as a collaborator** on
`github.com/KaushalrajPuwar/fraudloop`. Ask Kaushal to send the invite and
accept it, otherwise you cannot push.

## 1.3 Files you will be sent, and where they go

Some files arrive out of band — over a messaging app, email, or a shared drive.
Here is exactly where each one belongs.

| If you receive… | Put it here | Commit it? |
|---|---|---|
| Course PDFs (`FinalProjectGuidelinesAndEvaluationCriteria.pdf`, `SPE_Capstone_Project.md`) | `docs/` | Already committed — no action |
| Screenshots for the report | `docs/images/` | Yes |
| A report draft | `docs/` | Yes |
| **Docker Hub access token** | **Nowhere.** Paste it into Jenkins as a credential (Part 6) | **Never** |
| A `.env` file | Repository root | **Never** — already gitignored |
| SSH keys, `.pem`, `.key` | `~/.ssh/` on your machine | **Never** — already gitignored |
| Anything with a password in it | Nowhere near the repo | **Never** |

**Rule of thumb:** if it is a secret, it goes into Jenkins or Vault, never into a
file that gets committed. The `.gitignore` already blocks `.env`, `*.pem`,
`*.key`, and `kubeconfig*`.

If you are unsure where something goes, put it in `docs/` and ask.

---

# Part 2 — Install on Windows

Everything below runs **inside Ubuntu under WSL2**, not in PowerShell. Docker,
k3d, and Ansible are all far more reliable there.

## 2.1 Install WSL2 and Ubuntu

Open PowerShell **as Administrator**:

```powershell
wsl --install -d Ubuntu
```

Reboot when prompted. Ubuntu asks for a UNIX username and password on first
launch — this is separate from your Windows login and you will need it.

Verify from PowerShell:

```powershell
wsl -l -v
```

**Success looks like:** `Ubuntu`, `STATE=Running`, `VERSION=2`.

If it says version 1:

```powershell
wsl --set-version Ubuntu 2
```

## 2.2 Install Docker Desktop

1. Download from https://www.docker.com/products/docker-desktop/ and install.
2. Start it and wait for the whale icon to stop animating.
3. **Settings → General** → tick *Use the WSL 2 based engine*.
4. **Settings → Resources → WSL Integration** → enable the toggle for **Ubuntu**.
5. **Settings → Resources → Advanced** → **Memory 4.5 GB**, **CPUs 6**.
6. Click **Apply & restart**.

Verify inside Ubuntu:

```bash
docker version
docker info --format '{{.MemTotal}} {{.NCPU}}'
```

**Success looks like:** both Client and Server print a version, and the second
command prints roughly `4630000000 6`.

If `MemTotal` is under 4 GB the memory setting did not apply — restart Docker
Desktop and check again.

## 2.3 Keep the repository in the Linux filesystem

Clone into `~/fraudloop`, **never** into `/mnt/c/...`. Cross-filesystem I/O
from WSL2 to Windows is roughly 10× slower and will make `docker build` and the
Ansible playbook crawl.

You will do this in Part 4.

## 2.4 Make `fraudloop.localhost` resolve

The ingress routes by hostname, and Windows does not resolve arbitrary
`*.localhost` names the way macOS does.

Open Notepad **as Administrator**, open
`C:\Windows\System32\drivers\etc\hosts`, and add:

```
127.0.0.1 fraudloop.localhost
```

Save. If you cannot edit that file, the fallback is to always send the header
explicitly:

```bash
curl -H "Host: fraudloop.localhost" http://localhost:8080/healthz
```

## 2.5 WSL2 memory, only if you have 16 GB or more

Create `C:\Users\<YourName>\.wslconfig`:

```ini
[wsl2]
memory=6GB
processors=6
swap=2GB
```

Then from PowerShell: `wsl --shutdown`, and reopen Ubuntu.

**On 8 GB, skip this.** Let WSL2 use its defaults and close other apps instead.
Capping it further will starve the cluster.

---

# Part 3 — Install on Linux or macOS

Skip Part 2 entirely. You need Docker running, then continue to Part 4.

On macOS, `fraudloop.localhost` already resolves to 127.0.0.1 — no hosts file
edit needed.

Install Docker Desktop (macOS) or Docker Engine (Linux), then set the memory
limit to 4.5 GB in Docker Desktop's resources panel.

---

# Part 4 — Get the code running

## 4.1 Install the tooling

These are the command-line tools. Run them in Ubuntu (Windows) or your normal
shell (Linux/macOS).

### Base packages (Ubuntu only)

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-venv python3-pip pipx
pipx ensurepath
```

Close and reopen your terminal so `pipx` is on your PATH.

### kubectl

```bash
curl -fsSL -o /tmp/kubectl "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -m 0755 /tmp/kubectl /usr/local/bin/kubectl
kubectl version --client
```

On Apple Silicon or Linux ARM, replace `linux/amd64` with `linux/arm64`.

On macOS you can just run `brew install kubectl`.

### k3d

```bash
curl -s https://raw.githubusercontent.com/k3d-io/k3d/main/install.sh | bash
k3d version
```

On macOS: `brew install k3d`.

### Ansible

```bash
pipx install --include-deps ansible
ansible --version | head -1
```

On macOS: `brew install ansible`.

### The Kubernetes Python library

**This one is easy to miss and everything breaks without it.** The
`kubernetes.core` Ansible collection shells out to the `kubernetes` Python
package. Without it every cluster task fails with
*"Failed to import the required Python library (kubernetes)"*.

```bash
python3 -m pip install --break-system-packages kubernetes
python3 -c "import kubernetes; print(kubernetes.__version__)"
```

If `--break-system-packages` is rejected, pick one:

```bash
# option A — dedicated venv, then point Ansible at it
python3 -m venv ~/.ansible-k8s
~/.ansible-k8s/bin/pip install kubernetes
# then add to ansible/inventory.ini:
#   localhost ansible_connection=local ansible_python_interpreter=~/.ansible-k8s/bin/python

# option B — inject into the pipx environment
pipx inject ansible kubernetes
```

## 4.2 Clone the repository

```bash
cd ~
git clone https://github.com/KaushalrajPuwar/fraudloop.git
cd fraudloop
```

**Success looks like:** `ls` shows `app  ansible  compose  docker  docs  jenkins  k8s  ml  scripts  tests`.

## 4.3 Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
```

Your prompt should now start with `(.venv)`. **Every command from here on
assumes the venv is active.** If you open a new terminal, re-run
`source .venv/bin/activate`.

## 4.4 Generate the things that are not in the repo

Two directories are **gitignored** — a fresh clone has neither. This trips people
up constantly.

```bash
python ml/generate_data.py
```

**Success looks like:** `wrote data/transactions.csv  rows=50,000  fraud=1,004 (2.01%)`

```bash
python ml/train.py
```

**Success looks like:**

```
model      m-20261115053313
rows       50,000
PR-AUC     0.7284
ROC-AUC    0.9899
gate       >= 0.60

quality gate passed
```

That wrote `artifacts/model.pkl` and `artifacts/model_meta.json`. **The Docker
image copies `artifacts/` at build time.** If you skip this step the container
builds fine but `/readyz` returns 503 and the pod never becomes ready.

## 4.5 Check the code is sound

```bash
pytest -q
```

**Success looks like:** `14 passed`

```bash
ruff check app ml tests scripts
```

**Success looks like:** `All checks passed!`

## 4.6 Optional: run the app before touching Kubernetes

Worth doing once so you know the app itself works before adding cluster
complexity.

```bash
uvicorn app.main:app --port 8000
```

Open http://localhost:8000. You should see the dashboard. Press `Ctrl-C` to stop.

## 4.7 Preflight

```bash
./scripts/preflight.sh
```

This checks tooling, Docker memory, Python, host RAM, disk, ports, and cluster
reachability.

**Success looks like:** `passed N   warnings N   failed 0`

If it reports failures, fix them before continuing. Warnings are fine.

---

# Part 5 — Bring up the platform

## 5.1 One command

```bash
ansible-playbook ansible/site.yml
```

This takes **8–15 minutes** on a first run because Docker has to pull the
Elasticsearch, Logstash, and Kibana images.

**Success looks like:** `PLAY RECAP ... failed=0`

## 5.2 What it actually does

| Role | Effect |
|---|---|
| `cluster` | Creates the k3d cluster `fraudloop` (1 server, 1 agent), waits for both nodes, applies three namespaces |
| `elk` | Deploys Elasticsearch, Logstash, Kibana into `logging`, waits for all three to be ready |
| `vault` | Deploys Vault into `vault`, installs a read-only policy, stores the API key, issues a 24-hour scoped token, writes it as a Kubernetes secret |
| `jenkins` | Rewrites your kubeconfig so containers can reach the API, builds the Jenkins image, starts it with Compose, confirms it can see the cluster |

It is **idempotent** — running it again is safe and is the first thing to try
when something looks wrong.

Run one role at a time with `--tags`:

```bash
ansible-playbook ansible/site.yml --tags cluster
ansible-playbook ansible/site.yml --tags elk
ansible-playbook ansible/site.yml --tags vault
ansible-playbook ansible/site.yml --tags jenkins
```

## 5.3 Verify the platform

```bash
kubectl get nodes
```

**Success looks like:** two nodes, both `Ready`.

```bash
kubectl get pods -A | grep -v kube-system
```

**Success looks like:** `elasticsearch-...`, `kibana-...`, `logstash-...`,
`vault-...` all `Running`.

```bash
docker ps --filter name=fraudloop-jenkins
```

**Success looks like:** status contains `(healthy)`.

## 5.4 Deploy the application

The playbook sets up the platform but **not the app** — the app is supposed to be
deployed by Jenkins. For the first run, do it by hand so you can verify before
adding the pipeline.

```bash
docker build -f docker/Dockerfile \
  --build-arg APP_VERSION=0.1.0 \
  --build-arg BUILD_NUMBER=1 \
  --build-arg GIT_SHA=$(git rev-parse --short HEAD) \
  -t kaushalrajpuwar/fraudloop-scorer:latest .

k3d image import kaushalrajpuwar/fraudloop-scorer:latest -c fraudloop

kubectl apply -f k8s/
kubectl -n fraudloop rollout status deployment/scorer --timeout=180s
```

**Success looks like:** `deployment "scorer" successfully rolled out`

```bash
./scripts/smoke.sh http://fraudloop.localhost:8080
```

**Success looks like:** five `ok` lines and `all checks passed`.

Open http://fraudloop.localhost:8080 — you should see the dashboard.

---

# Part 6 — Docker Hub

The pipeline pushes images to Docker Hub and Kubernetes pulls them from there.

**The repository is hardcoded to the account `kaushalrajpuwar`.** If you are
setting this up under a different account, change all three places:

| File | Change |
|---|---|
| `k8s/20-deployment.yaml` | `image: docker.io/<you>/fraudloop-scorer:latest` |
| `jenkins/Jenkinsfile` | `IMAGE_NAME = 'docker.io/<you>/fraudloop-scorer'` |
| `README.md` | the `docker build` / `docker push` lines |

## 6.1 Create an access token

1. Sign in at https://hub.docker.com
2. **Account Settings → Security → New Access Token**
3. Description `fraudloop-jenkins`, permissions **Read & Write**
4. Copy it — it is shown once

Never use your account password for this.

## 6.2 Log in from the shell

```bash
docker login -u <your-dockerhub-username>
```

Paste the token when it asks for a password.

## 6.3 Push one image by hand

Proves the account works before Jenkins is involved.

```bash
docker build -f docker/Dockerfile \
  --build-arg APP_VERSION=0.1.0 --build-arg BUILD_NUMBER=0 \
  --build-arg GIT_SHA=$(git rev-parse --short HEAD) \
  -t <you>/fraudloop-scorer:latest .

docker push <you>/fraudloop-scorer:latest
```

**Success looks like:** a progress bar ending in `digest: sha256:...`

---

# Part 7 — Configure Jenkins

Good news: **there is almost nothing to click.** Jenkins is configured from code
on first boot. A previous version of this guide walked through the setup wizard,
the plugins page, the credentials page, and two job-creation forms. None of that
is needed any more.

## 7.1 What configures itself

On first boot, `compose/init.groovy.d/` runs three scripts:

| Script | Creates |
|---|---|
| `01-security.groovy` | the admin account, and turns on security |
| `02-credentials.groovy` | the `dockerhub` credential, from `compose/.env` |
| `03-jobs.groovy` | the `fraudloop` and `fraudloop-drift` pipeline jobs |

Plugins are baked into the image with `jenkins-plugin-cli`, not installed
through the UI: workflow-aggregator, git, credentials, credentials-binding,
pipeline-stage-view, timestamper, ansicolor.

## 7.2 The one file you must create

`compose/.env` is gitignored, so it is not in the repository. Create it:

```bash
cp compose/.env.example compose/.env
```

Then edit it:

```ini
JENKINS_ADMIN_USER=admin
JENKINS_ADMIN_PASSWORD=<pick something>
DOCKERHUB_USER=<your docker hub username>
DOCKERHUB_TOKEN=<the access token from Part 6>
FRAUDLOOP_REPO=https://github.com/KaushalrajPuwar/fraudloop.git
```

**If you skip this, Jenkins still boots but has no Docker Hub credential** and
the push stage will fail. Check the bootstrap log to confirm:

```bash
docker logs fraudloop-jenkins 2>&1 | grep FRAUDLOOP
```

Success looks like:

```
FRAUDLOOP: created admin user admin
FRAUDLOOP: dockerhub credential created for <your-user>
FRAUDLOOP: job fraudloop -> jenkins/Jenkinsfile
FRAUDLOOP: job fraudloop-drift -> jenkins/Jenkinsfile.drift
```

## 7.3 Verify

```bash
curl -s -u admin:<password> http://127.0.0.1:8090/api/json \
  | python3 -c "import json,sys; print([j['name'] for j in json.load(sys.stdin)['jobs']])"
```

**Success looks like:** `['fraudloop', 'fraudloop-drift']`

Then open http://127.0.0.1:8090 and log in with the credentials from `.env`.

## 7.4 Changing the configuration later

Edit `compose/.env`, then recreate the container so the scripts run again:

```bash
cd compose && docker compose up -d --force-recreate
```

The scripts are idempotent — they update rather than duplicate.

To change the *job definitions* (repository URL, script path), edit
`compose/init.groovy.d/03-jobs.groovy` and force-recreate.

## 7.5 Starting from a clean slate

If Jenkins gets into a bad state, delete its volume and let the scripts rebuild
it:

```bash
cd compose && docker compose down -v && docker compose up -d --build
```

That wipes jobs, credentials, and build history. Everything comes back from the
scripts in under two minutes.

## 7.6 Triggering on push

The delivery pipeline polls SCM every two minutes, so a push starts a build with
no extra setup.

To use a real GitHub webhook — the mechanism the course PDF names — expose your
local Jenkins:

```bash
gh auth login
gh webhook forward --repo=KaushalrajPuwar/fraudloop \
  --events=push --url=http://localhost:8090/github-webhook/
```

Leave it running during the demo. Once it works you can delete the `pollSCM`
block from `jenkins/Jenkinsfile` to avoid duplicate builds.

## 7.7 Run it

Click **Build Now** on `fraudloop`, or push a commit and wait for the poll.

| Stage | Expected | Typical time |
|---|---|---|
| Checkout | commit hash printed | 1s |
| CI image | `fraudloop-ci:latest` built | 16s |
| Lint | `All checks passed!` | 2s |
| Test | `14 passed` | 8s |
| Train and quality gate | `PR-AUC 0.72...`, `quality gate passed` | 5s |
| Build image | two tags | 1m30s |
| Push to Docker Hub | both tags pushed | 1m30s |
| Deploy to Kubernetes | `successfully rolled out` | 1m–5m |
| Smoke test | `{"status":"ready",...}` | 2s |

**Whole run: about 5 minutes.** If the HPA has scaled the deployment up, Deploy
is the long stage — it replaces replicas one at a time.

## 7.8 Four failures we already hit and fixed

If you see one of these, the cause is known:

| Symptom | Cause | Status |
|---|---|---|
| `ruff`: *No such file or directory*` for app/ml/tests | `docker run -v "$PWD"` refers to a path that only exists inside Jenkins | fixed — mounts the workspace volume |
| `deployments.apps "scorer" not found` | the app was never applied to a fresh cluster | not a bug — run `kubectl apply -f k8s/` once (Part 5.4) |
| `error: timed out waiting for the condition` at Deploy | rollout outlived the timeout at six replicas | fixed — timeout raised to 600s |
| `Connection refused` at Smoke test | exec'd into a pod that was already terminating | fixed — picks a Ready pod and retries |
| `Could not find a version that satisfies ... (from versions: none)` | pip could not reach PyPI | mitigated — 60s timeout and 5 retries |

# Part 8 — Kibana

Kibana is where the logs live. It is a cluster service, so it needs a
port-forward, and the dashboard objects have to be created through its API
because Kibana has no declarative config file.

## 8.1 Provision the dashboard

```bash
# terminal 1 — leave this running
kubectl -n logging port-forward svc/kibana 5601:5601
```

```bash
# terminal 2
source .venv/bin/activate
python scripts/kibana_setup.py --url http://localhost:5601
```

**Success looks like:** five `ok` lines.

```
  ok    index-pattern/fl-logs
  ok    visualization/fl-traffic
  ok    visualization/fl-decisions
  ok    visualization/fl-latency
  ok    dashboard/fl-dashboard

dashboard ready: http://localhost:5601/app/dashboards#/view/fl-dashboard
```

Open that URL.

## 8.2 What the three panels show

| Panel | Type | Shows |
|---|---|---|
| **Scored transactions over time** | histogram | volume of `POST /score` calls per 30s bucket |
| **Decision split** | donut | share of BLOCK vs ALLOW — should settle near 2% BLOCK |
| **Average scoring latency** | metric | mean `latency_ms` |

All three filter to `message:scored`, so they ignore startup and request logs.

**Generate traffic first**, or the panels are empty:

```bash
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 20 --duration 20
```

Set the time range to **Last 30 minutes**.

The BLOCK slice on the donut is a useful sanity check: if it reads 2%, the
model and its threshold are behaving. If it reads 0% or 40%, something is off —
see Part 9.4 for the threshold explanation.

## 8.3 Why the script recreates everything

It deletes the index pattern and the three panels before creating them. That is
deliberate: an existing index pattern keeps a cached field list, so overwriting
it in place would not pick up a change in the Elasticsearch mapping. Re-running
the script is safe and is the fix when a panel shows stale data.

## 8.4 Failures we already hit

If you are modifying these panels, these are the traps:

| Symptom | Cause |
|---|---|
| `Fielddata is disabled on [decision]` from Elasticsearch | the field was dynamically mapped as `text`; the index template in Part 5 fixes it |
| `Provided column name or index is invalid: decision` | Lens panels hand-written against its internal `state` schema. Use classic `visState` panels instead — that is what the script does now |
| A panel saves fine but renders blank | same cause: the saved object was accepted but the renderer could not resolve its columns |

**The general lesson:** the Lens format is undocumented and version-specific.
The classic visualization format (`visState` plus `aggs`) is a public API and
is what `scripts/kibana_setup.py` uses.

---

# Part 9 — Understanding the dashboard

The dashboard at http://fraudloop.localhost:8080 is what you will point at during
the demo. This section explains every part of it so you are never guessing.

## 9.1 What it is, technically

One static HTML file — `app/static/index.html`, about 420 lines. No React, no
npm, no build step. Vanilla JavaScript. FastAPI serves it as a plain file.

```
Browser loads the page once
   │
   ├─ every 3 seconds: GET /stats   -> all the numbers refresh
   └─ on button click: POST /score  -> one transaction is scored
```

**Every number on screen comes from that one `/stats` call.** There is no
WebSocket and no server-side rendering.

## 9.2 Why things move on their own

The page re-reads `/stats` every 3 seconds. That is the only reason anything
appears to "happen automatically".

**The counters only change when a transaction is actually scored.** They do not
drift on their own. If nothing is sending traffic, the numbers sit still — the
page just redraws the same values.

Three things produce traffic:

1. **The "Score one transaction" button** — one request per click
2. **`scripts/loadgen.py`** — sustained traffic, this is what makes a demo look alive
3. **The drift demo** — same script with `--drift`

If the numbers are climbing and you did not click anything, a load generator is
still running somewhere:

```bash
ps aux | grep loadgen
```

**If the page feels busy, press Freeze.** The numbers stop updating, an amber
banner appears, and you can read everything at your own pace. Press Resume to go
live again. This is the single most useful button on the page.

## 9.3 The explainer panel

At the top of the page there is a collapsible panel titled **"What am I looking
at?"**. It is open by default and answers four questions:

- **What gets scored** — one card transaction, described by eight numbers
- **How** — a logistic regression turns those eight numbers into a probability
- **What BLOCK means** — probability at or above 0.50; in a real system that
  would decline the payment or send it to a human. ALLOW means below 0.50.
- **Why things move** — the 3-second refresh, and what produces traffic

If you ever forget what the page is showing, that panel is the answer.

## 9.4 Every element, explained

### Header strip

```
v0.1.0 · build #5 · e5c658a
```

| Piece | Where it comes from | What it tells you |
|---|---|---|
| `v0.1.0` | `APP_VERSION` build arg | image version |
| `build #5` | Jenkins `BUILD_NUMBER` | which pipeline run built this |
| `e5c658a` | `GIT_SHA` build arg | the exact commit that is running |

**This is the most important element for the demo.** It is baked into the image
at build time, so it is proof that a specific commit is live. Push a change, let
the pipeline run, refresh — the string changes.

### Status line

```
● live · served by scorer-94f8fddc8-tqhj8
```

| Piece | Meaning |
|---|---|
| Green dot / `live` | the last `/stats` call succeeded |
| Red dot / `disconnected` | the call failed — app down, pods rolling, ingress broken |
| Amber dot / `frozen` | you pressed Freeze |
| `served by ...` | which replica answered this poll — **it alternates every 3 seconds, and that is the load balancer working** |

### The four counters

| Card | Counts | Subtitle | What is normal |
|---|---|---|---|
| **Scored** | transactions this browser has observed | "transactions this browser has seen" | climbs with traffic |
| **Blocked** | those that returned `BLOCK` | "of N · score ≥ 0.50" | about 2% of Scored |
| **Block rate** | `Blocked / Scored` | "dataset is ~2% fraud" | **near 2.0%** |
| **p95 latency** | 95th percentile of scoring time | "slowest 5% of the last 500" | single-digit to low-tens of ms |

**Block rate shows a dash until there are 20 samples.** With three transactions,
one block reads as 33.3%, which looks broken. The card says
*"needs 20+ samples (have 3)"* until there is enough data to be meaningful.

The block rate settling near 2% is your sanity check. If it reads 0% or 50% with
a large sample, something is wrong with the model or the threshold.

### Model card

```
version     m-20261115080410
trained     2026-11-15 08:04:10
PR-AUC      0.728
ROC-AUC     0.990
block at    0.9374
```

Read from `artifacts/model_meta.json`, which the training stage baked into the
image. **Model version tracks image version** — that is why there is no MLflow
in this project.

PR-AUC 0.728 is the number the CI gate checks against 0.60.

**Why the threshold is 0.9374 and not 0.5.** The model is trained with
`class_weight="balanced"` to cope with the 2% fraud rate, and that inflates the
predicted probabilities — a fixed 0.5 cut-off blocked about 15% of transactions.
Training now computes the threshold that reproduces the training base rate (the
98th percentile of predicted probabilities) and writes it into
`model_meta.json` as `decision_threshold`. The app reads it from there.

If an examiner asks why a transaction with a score of 0.61 was allowed: because
0.61 is below 0.9374, and 0.9374 is the number that makes the block rate match
the data. The model card shows the threshold for exactly this reason.

### Signing key card

```
source       vault
fingerprint  42aeab4dc485
```

- **`source`** is the one that matters. `vault` means the app fetched its HMAC
  signing key from HashiCorp Vault at startup. `env` or `generated` means Vault
  was unreachable and it fell back.
- **`fingerprint`** is the first 12 characters of the SHA-256 of that key.

This is your proof that Vault is load-bearing rather than decorative.

### Most recent transaction panel

For the newest transaction the browser has seen:

```
0.7059  BLOCK     fraud probability · threshold 0.50

Why: Pushed toward fraud: amount $2,400.00 ↑ · distance from home 420.0 km ↑
     · transactions in 24h 18 ↑

amount $2,400.00 · hour 3:00 · txns/24h 18 · 30d avg $40.00
· distance 420.0 km · merchant foreign · risk 0.92 · card age 45 days
```

**The "Why" line is the important bit.** The model is a logistic regression, so
each feature's contribution is exactly its coefficient times its scaled value —
no approximation. The three largest are shown, with ↑ for pushing toward fraud
and ↓ for pushing toward legitimate.

That single line turns "everything looks the same" into "this one was blocked
because the amount was enormous relative to the card's history and it was 420 km
from home".

### The table

Recent transactions, newest first, with a **Main driver** column naming the
biggest contributing feature. The newest row is highlighted.

## 9.5 Why the list used to flicker (and why it no longer does)

Worth knowing, because it explains the architecture.

The service runs **two replicas**, and each keeps its state in process memory.
`/stats` is load balanced, so consecutive polls land on different pods and each
returns only its own transactions. One pod might have three transactions while
the other has none — so the page alternated between a short list and
"Nothing scored yet", while the counters above said three.

The browser now merges rows by `txn_id` across polls, so **the list accumulates
and never empties**. The counters are derived from that same merged set, which
keeps everything consistent.

The trade-off: the page shows what *this browser* has observed since it loaded,
not the whole cluster's history. Reload the page and it starts empty again. The
durable, complete record is in Kibana — which is exactly why Kibana exists
alongside this dashboard.

## 9.6 What the numbers are not

Important for a viva, because an examiner may probe this.

- **Not persisted.** Everything is in process memory on the server and in a
  JavaScript object in the browser. A pod restart resets the server side; a page
  reload resets the browser side.
- **Per replica.** Each pod counts independently. The browser merges what it
  sees, but nothing aggregates server-side.
- **Not a metrics system.** There is no Prometheus here. The durable, queryable
  record of every transaction is in Elasticsearch, which is what Kibana shows.

If asked "why not Prometheus?", the honest answer: the course rubric mandates
the ELK stack for logging, the HPA uses the metrics-server that ships with K3s,
and adding Prometheus would have cost another ~400 MB on an 8 GB laptop for no
extra marks.

## 9.7 The button

**"Score one transaction"** builds a random transaction in the browser — the same
shape as one row of the synthetic training data — and `POST`s it to `/score`.

The result is merged into the list immediately rather than waiting for the next
poll, so you can click once and see the full explanation straight away.

It is the simplest way to produce a single, readable event when you want to show
the detail panel without running a load generator.

# Part 10 — Verification checklist

Run these in order. Every one should pass before you consider the setup done.

| # | Command | Expected |
|---|---|---|
| 1 | `./scripts/preflight.sh` | `failed 0` |
| 2 | `pytest -q` | `14 passed` |
| 3 | `ruff check app ml tests scripts` | `All checks passed!` |
| 4 | `kubectl get nodes` | 2 nodes `Ready` |
| 5 | `kubectl get pods -A \| grep -v kube-system` | 6 pods `Running` |
| 6 | `./scripts/smoke.sh http://fraudloop.localhost:8080` | `all checks passed` |
| 7 | `curl -s http://fraudloop.localhost:8080/stats \| python -m json.tool` | `"source": "vault"` |
| 8 | `kubectl -n fraudloop get hpa` | `cpu: NN%/60%`, 2–6 replicas |
| 9 | `docker exec fraudloop-jenkins kubectl get nodes` | 2 nodes |
| 10 | Jenkins `fraudloop` job | all stages green |
| 11 | Kibana dashboard | panels render with data |

**Check 7 is the one people skip.** If it says `"source": "env"` or
`"generated"` instead of `"vault"`, the Vault role did not finish. Fix:

```bash
ansible-playbook ansible/site.yml --tags vault
kubectl -n fraudloop rollout restart deployment/scorer
```

---

# Part 11 — The demo

The order that shows every rubric item in about eight minutes.

**1. Push a change.** Edit the version string in `app/config.py`, commit, push.
Jenkins picks it up, runs the whole pipeline, deploys. Refresh the dashboard —
the build number and commit hash in the header change.
*This is the "new changes visible seamlessly" requirement.*

**2. Prove zero downtime.** Terminal 1:

```bash
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 80 --duration 70
```

Terminal 2, while it runs:

```bash
kubectl -n fraudloop rollout restart deployment/scorer
kubectl -n fraudloop rollout status deployment/scorer
```

The load generator must report **zero failures**. If it drops requests, the
`preStop` drain is missing from the deployment.

**3. Show the logs.** Kibana dashboard. Every scored transaction is a document
with amount, score, decision, latency, and model version.

**4. Scale.** With load running:

```bash
kubectl -n fraudloop get hpa scorer -w
```

Replicas climb from 2 toward 6.

**5. Close the loop.**

```bash
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 40 --duration 15 --drift
python ml/drift_check.py --url http://fraudloop.localhost:8080   # exits 2
```

Trigger `fraudloop-drift` in Jenkins (or wait for the cron). It detects drift
and fires the delivery pipeline, which retrains, re-gates, and redeploys.

**6. Show Vault is load-bearing.**

```bash
kubectl -n vault scale deployment/vault --replicas=0
kubectl -n fraudloop rollout restart deployment/scorer
# the Signing key card flips from "vault" to "generated"
kubectl -n vault scale deployment/vault --replicas=1
ansible-playbook ansible/site.yml --tags vault
```

---

# Part 12 — Everyday operations

## Bring everything up from cold

```bash
open -a Docker                      # macOS; on Windows launch Docker Desktop
cd ~/fraudloop && source .venv/bin/activate
./scripts/preflight.sh
ansible-playbook ansible/site.yml
```

If the cluster was **deleted** (not just stopped) you must also redeploy the app —
see Part 5.4.

## From paused

```bash
open -a Docker
k3d cluster start fraudloop
cd compose && docker compose up -d
kubectl -n fraudloop rollout status deployment/scorer --timeout=120s
```

## Shut down

Four levels, pick by what you are doing next.

**Level 1 — stop looking at it.** Close the browser, `Ctrl-C` the port-forwards.
Everything keeps running.

**Level 2 — stop Jenkins only.**

```bash
cd compose && docker compose down
```

Jobs and credentials survive in the `jenkins_home` volume.

**Level 3 — pause the cluster (recommended for a break).**

```bash
k3d cluster stop fraudloop
cd compose && docker compose down
```

Keeps all cluster state — deployments, secrets, ELK indices. Fast to resume and
frees the RAM.

**Level 4 — full teardown.**

```bash
k3d cluster delete fraudloop
cd compose && docker compose down -v     # -v also drops the Jenkins volume
docker system prune -af
```

`-v` is the flag that matters: without it `jenkins_home` survives. With it you
are back to a first-run Jenkins.

## Port-forwards

Not persistent — they die when you close the terminal or the pod restarts.

```bash
kubectl -n logging port-forward svc/kibana 5601:5601
kubectl -n logging port-forward svc/elasticsearch 9200:9200
kubectl -n vault  port-forward svc/vault 8200:8200
```

The app (8080) and Jenkins (8090) do not need one.

## Generate traffic

```bash
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 20 --duration 30
```

`--rate` is requests per second, `--duration` is seconds. 120 rps is enough to
push the HPA to its maximum.

---

# Part 13 — Troubleshooting

## WSL2 specific

**`docker: command not found` inside Ubuntu.** Docker Desktop WSL integration is
off. Settings → Resources → WSL Integration → enable Ubuntu, restart the shell.

**`docker info` reports under 4 GB.** The memory setting did not apply. Change
it, click *Apply & restart*, confirm with `docker info --format '{{.MemTotal}}'`.

**Browser cannot reach localhost:8080.** Check the port is published:
`docker ps | grep 8080`. If not, the cluster was created without the port
mapping — `k3d cluster delete fraudloop` then
`ansible-playbook ansible/site.yml --tags cluster`.

**`fraudloop.localhost` does not resolve.** Part 2.4 — add the hosts entry, or
pass `-H "Host: fraudloop.localhost"`.

**Everything is slow.** The repo is on `/mnt/c`. Move it to `~/fraudloop`.

## General

| Symptom | Cause | Fix |
|---|---|---|
| `Failed to import the required Python library (kubernetes)` | missing Python package | Part 4.1 |
| `readyz` returns 503 | no model in the image | `python ml/train.py` before `docker build` |
| Pods `ImagePullBackOff` | image not pushed, or wrong account | Part 6 |
| Elasticsearch `OOMKilled` | heap too large for the node | keep `-Xmx384m`; `kubectl top pods -n logging` |
| Kibana crash-loops with a V8 heap error | heap below ~512 MB | `NODE_OPTIONS` must stay `--max-old-space-size=640` |
| Logstash never ready | Elasticsearch not up first | `kubectl -n logging logs deploy/logstash` — it retries |
| Logstash restarts repeatedly, `OOMKilled`, exit 137 | heap plus JVM overhead exceeded a 512 Mi limit | already fixed — limit is 1 Gi and `XPACK_MONITORING_ENABLED=false`. If it returns, check `kubectl -n logging top pod -l app=logstash` |
| HPA shows `<unknown>` | metrics-server still starting | wait 60 s, then `kubectl top pods -n fraudloop` |
| Jenkins cannot reach the cluster | kubeconfig points at 0.0.0.0 | `ansible-playbook ansible/site.yml --tags jenkins` |
| Pipeline fails at Push | `dockerhub` credential missing or misnamed | Part 7.3 |
| Dashboard numbers jumping between two values | two replicas, polled alternately | fixed — the dashboard sums across replicas. If it still jumps, hard-refresh the page |
| Dashboard shows 0 after a deploy | counters are per-process and reset on restart | expected, not a bug |

**When in doubt, re-run the playbook.** It is idempotent:

```bash
ansible-playbook ansible/site.yml
```

---

# Part 14 — Reference

## Repository layout

```
app/        FastAPI service, model loader, secret resolution, logging, dashboard
ml/         data generator, training with quality gate, drift check
tests/      14 tests covering the API contract and model behaviour
docker/     application image and CI image
k8s/        namespaces, config, deployment, service, ingress, HPA, PDB
ansible/    site.yml plus cluster, elk, vault, jenkins roles
jenkins/    delivery pipeline and scheduled drift pipeline
compose/    host-side Jenkins
scripts/    preflight, load generator, smoke test, Kibana provisioning
docs/       requirements analysis, plan, proposal, runbook, this guide
```

## Ports

| Port | What | Reachable from |
|---|---|---|
| 8080 | the application, via k3d load balancer | browser |
| 8090 | Jenkins | browser |
| 5601 | Kibana | port-forward only |
| 9200 | Elasticsearch | port-forward only |
| 8200 | Vault | port-forward only |

## Command cheat sheet

```bash
# platform
ansible-playbook ansible/site.yml
./scripts/preflight.sh

# app by hand
python ml/train.py
docker build -f docker/Dockerfile -t <you>/fraudloop-scorer:latest .
docker push <you>/fraudloop-scorer:latest
kubectl -n fraudloop set image deployment/scorer scorer=<you>/fraudloop-scorer:latest
kubectl -n fraudloop rollout status deployment/scorer

# inspect
kubectl -n fraudloop get pods,svc,ingress,hpa
kubectl -n fraudloop logs deploy/scorer --tail=50
kubectl -n logging logs deploy/logstash --tail=50
docker logs fraudloop-jenkins --tail=50

# traffic
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 20 --duration 30
python scripts/loadgen.py --url http://fraudloop.localhost:8080 --rate 40 --duration 15 --drift
python ml/drift_check.py --url http://fraudloop.localhost:8080

# smoke
./scripts/smoke.sh http://fraudloop.localhost:8080

# lifecycle
k3d cluster stop fraudloop
k3d cluster start fraudloop
k3d cluster delete fraudloop
cd compose && docker compose down
cd compose && docker compose down -v
```

## Known limitations

Deliberate, documented, and worth knowing before a viva.

- **Vault runs in dev mode.** In-memory storage, fixed root token. The
  application-facing contract — policy-scoped token, KV v2 path — is real, but a
  restart loses the secret until the playbook re-seeds it.
- **Elasticsearch has security disabled.** Single-node local cluster, not
  exposed beyond the port-forward.
- **Logs ship from the app directly to Logstash over TCP**, not through
  Filebeat. Keeps a DaemonSet off an 8 GB laptop. `kubectl logs` still works.
- **The cluster is not highly available.** One server, one agent. The
  zero-downtime guarantee is about pods, not nodes.
- **Dashboard counters are in process memory.** They reset on restart and are
  not aggregated across the cluster by any server-side mechanism — the browser
  does the summing.

---

# Part 15 — What remains, in order

Everything in Parts 1–8 gets you a running platform. This part is the actual
to-do list. Work top to bottom; each item has an acceptance test.

## 15.1 Get the platform running (Parts 1–5)

**Done when:** `./scripts/preflight.sh` reports `failed 0`, `ansible-playbook
ansible/site.yml` reports `failed=0`, and `./scripts/smoke.sh` passes.

## 15.2 Docker Hub (Part 6)

**Done when:** `docker push <you>/fraudloop-scorer:latest` succeeds and the
image is visible at `hub.docker.com/r/<you>/fraudloop-scorer`.

If you use your own Docker Hub account, change the three files listed in Part 6
first — otherwise the pipeline pushes to Kaushal's account and the cluster pulls
from it.

## 15.3 Configure Jenkins (Part 7) — the critical one

**Done when:** the `fraudloop` job exists, the `dockerhub` credential exists, and
**a build has gone green end to end**.

This is the biggest gap in the project. Every stage has been proven by hand but
the automated path has never run. Expect the first build to fail somewhere — the
likely candidates are the credential ID, the image name, or the `kubectl` context
inside the container.

Debugging a failed stage:

```bash
docker exec fraudloop-jenkins kubectl get nodes          # can Jenkins see the cluster?
docker exec fraudloop-jenkins docker ps                   # can Jenkins use Docker?
docker exec fraudloop-jenkins sh -c 'echo $PATH'          # are the CLIs on PATH?
```

## 15.4 Prove the deploy actually comes from the pipeline

**Done when:** you push a commit, the build runs, and the dashboard header shows
the new commit hash **without you running `kubectl` yourself**.

This is the difference between "the app is deployed" and "the pipeline deploys
the app". The 20-mark criterion is the second one.

## 15.5 Check Kibana visually (Part 8)

**Done when:** you have opened the dashboard in a browser and seen the three
panels render with data.

Nobody has looked at this yet. The saved objects exist and the API accepted them,
but a Lens panel can still render empty if the index pattern or field names are
wrong. Generate traffic first, then set the time range to *Last 15 minutes*.

## 15.6 Run the demo end to end, twice

**Done when:** you have run the Part 11 sequence start to finish without a
surprise, twice.

The second run matters — the first one always surfaces something.

## 15.7 Record the backup

Screen-record a full pipeline run: push → build → deploy → refresh → Kibana.
The course requires this in case the live demo misbehaves.

## 15.8 Write the report

4–6 pages, PDF. The course asks for:

- architecture diagram
- tool choices and rationale
- the cutting-edge extension
- challenges

`docs/02-proposal.md` covers the first three in one page and can be expanded.
The "challenges" section writes itself from this guide's troubleshooting table —
every bug listed there is a real one that was hit and fixed.

## 15.9 Contribution statement

Signed by both members. The course requires it.

## 15.10 Before the viva

- Both members can explain **their own** commits
- Both members can explain why each tool was chosen
- You can answer "why not Prometheus?", "why Vault in dev mode?", "why no
  database?" — all three are answered in Part 14 *Known limitations*
- The screen recording is on the machine you will demo from, not in the cloud

---

## Quick status board

Copy this into your notes and tick it off.

```
[ ] platform runs from ansible-playbook
[ ] docker hub push works
[ ] jenkins credential 'dockerhub' created
[ ] jenkins job 'fraudloop' created
[ ] jenkins job 'fraudloop-drift' created
[ ] FIRST GREEN BUILD                       <-- the big one
[ ] push triggers a build automatically
[ ] dashboard header changes after a deploy
[ ] kibana dashboard renders with data
[ ] zero-downtime demo passes
[ ] HPA scales under load
[ ] drift check triggers a retrain
[ ] full demo rehearsed twice
[ ] screen recording captured
[ ] report written (4-6 pages)
[ ] contribution statement signed
```

