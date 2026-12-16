# FraudLoop — Viva Preparation

**Team:** ChaasBetterThanLassi — Kaushalraj Puwar (IMT2023063), Harsh Gupta (IMT2023121)
**Format:** ~5–6 questions, no live demo, either member may answer, report shared on screen.

---

## 0. Use the report as your map

Keep `docs/Report.pdf` open and jump to these pages when answering:

| If asked about | Go to page |
|---|---|
| What the project is, the pipeline at a glance | **1** |
| Architecture, layers, why Jenkins is outside the cluster | **2** |
| Tool choices and the alternatives we rejected | **3** |
| The ML extension: quality gate + drift loop | **4** |
| Threshold 0.9374, explainability, zero-downtime detail | **4–5** |
| Problems hit and how they were diagnosed | **5** |
| Rubric mapping | **6** |
| Limitations — use this proactively | **6** |

---

## 1. The answer that opens every viva (say this first, 45 seconds)

> "FraudLoop is a fraud-scoring API wrapped in a complete delivery pipeline. The app is deliberately about 450 lines because the course assesses DevOps engineering, not application complexity. 20 of the 30 marks depend on the pipeline actually working, so we deliberately kept the application small and put the effort into the pipeline.
>
> One git push runs nine automated stages: checkout, build a CI image, lint, unit tests, train the model behind a quality gate, build the container, push to Docker Hub, deploy to Kubernetes, and smoke test. If the model's PR-AUC drops below 0.60, the build stops before an image is ever built, so a worse model cannot reach production.
>
> Ansible provisions everything from one playbook: the cluster, the ELK logging stack, Vault for secrets, and Jenkins. And a scheduled job compares live feature distributions against the training baseline and triggers retraining when it drifts, which closes the loop with the quality gate."

That single answer covers: scope decision, pipeline, quality gate, IaC, and innovation. Most follow-ups are just drilling into one clause of it.

---

## 2. Architecture in one picture

```
GitHub ──poll every 2 min──▶ Jenkins (host, Docker Compose)
                                │ nine stages
                                ▼
                          Docker Hub ──▶ Kubernetes (k3d)
                                              │
                     ┌────────────────────────┼──────────────────────┐
                     ▼                        ▼                      ▼
              scorer Deployment          Vault                  Logstash
              2–6 replicas, HPA      (signing key)          → Elasticsearch
                     │                                          → Kibana
                     └── structured JSON logs over TCP ─────────────┘
```

**Three layers, no overlap — this sentence is worth memorising:**

> Ansible provisions the platform, Jenkins builds and publishes, Kubernetes runs the result. Nothing does two jobs, and no step is manual once the platform is up.

### Why Jenkins sits outside the cluster

Two reasons, both defensible:

1. **Resource:** keeps ~1 GB out of the Kubernetes node. We run on an 8 GB laptop, so that matters.
2. **Bootstrapping:** a cluster that needs Jenkins in order to deploy Jenkins cannot bootstrap itself. It is circular.

The cost, which shows you understand the trade-off: Jenkins in a container driving the host Docker daemon means `-v "$PWD"` refers to a path that exists only inside Jenkins, not on the Docker host. That actually broke one of our builds — see §6.

---

## 3. Technology explainers

For each: **what it is → what problem it solves → how we used it → why we chose it.**

### 3.1 Git and GitHub

- **What:** distributed version control; GitHub is the hosted remote.
- **Problem:** track every change, review it, and give one authority the pipeline can watch.
- **How used:** every pipeline run starts from a commit. Images are tagged with the commit SHA so a running container can be traced to a source revision. Jenkins polls the branch every two minutes.
- **Why:** course default, and the PDF names the GitHub hook trigger specifically.
- **Honest caveat:** we use **SCM polling**, not the webhook. GitHub cannot reach a Jenkins on localhost without a tunnel, so we poll as the reliable default and documented the `gh webhook forward` upgrade. Say this plainly — it is a deliberate engineering choice, not an oversight.

### 3.2 Jenkins (CI/CD)

- **What:** a CI/CD server that runs a scripted pipeline. We use a **declarative Jenkinsfile** checked into the repo.
- **Problem:** replace "someone builds and deploys by hand" with a repeatable, auditable sequence.
- **How used:** nine stages. The pipeline is defined in code, so it is reviewed like any other source file.
- **Why Jenkins:** the course default and explicitly named in the guidelines.
- **Key concepts to have ready:**
  - **Declarative vs scripted pipeline** — declarative gives structure (`pipeline/stages/steps`) and is easier to read; scripted is free-form Groovy.
  - **Agent** — where the work runs. We use `agent any` on the Jenkins controller.
  - **Credentials binding** — `withCredentials` injects the Docker Hub token as environment variables for the push stage only, so the secret never appears in the Jenkinsfile.
  - **Post block** — runs regardless; we prune dangling images there.
  - **Quality gate as a build failure** — a non-zero exit from the training script fails the stage, so nothing downstream executes. That is the mechanism; the *policy* is PR-AUC ≥ 0.60.

### 3.3 Docker

- **What:** packaging an application plus its dependencies into an immutable image; containers are running instances.
- **Problem:** "works on my machine". Same artefact from laptop to cluster.
- **How used:** a **multi-stage** Dockerfile. A builder stage installs dependencies into a prefix; the runtime stage copies only that prefix. Test and lint tooling therefore never ship. Runs as non-root uid 1001, with a healthcheck.
- **Why multi-stage:** smaller image, smaller attack surface, and dev dependencies cannot leak into production.
- **Concepts to have ready:**
  - **Layer caching** — each instruction is a layer; unchanged layers reuse cache. That is why `COPY requirements.txt` comes *before* `COPY app/`, so dependency installs are not rebuilt on every code change.
  - **Registry vs image vs container** — Docker Hub stores images; the cluster pulls an image; containers are the running instances.
  - **Tags** — we push an immutable tag (commit SHA) plus a moving `latest`. Deployments use the immutable tag so a running version is always identifiable.

### 3.4 Ansible (configuration management / IaC)

- **What:** agentless configuration management over SSH or local execution. We run it locally with `ansible_connection=local`.
- **Problem:** stop hand-typing setup steps; make the platform reproducible from nothing.
- **How used:** **four roles** — `cluster`, `elk`, `vault`, `jenkins` — behind one `site.yml`. One command rebuilds the whole platform.
- **Key concept to name: idempotency.** Running the playbook twice must not duplicate anything. Our cluster role checks whether the cluster already exists before creating it. That is why the playbook is also the *repair* command: re-running it is the first thing to try when something looks wrong.
- **Roles vs playbooks** — a playbook is the ordered run list; a role is a reusable, self-contained bundle of tasks and files. The rubric explicitly rewards roles.
- **Why Ansible:** course default, agentless, and it fits a single-laptop topology better than Terraform would.
- **Honest caveat:** Ansible's Kubernetes module needs the `kubernetes` Python package. Missing it makes every cluster task fail with an import error — a real trap, documented in our setup guide.

### 3.5 Kubernetes (orchestration)

This is the biggest area, so expect the most questions here.

- **What:** a container orchestrator. You declare the *desired state*; controllers continuously reconcile actual state toward it.
- **Key concept to lead with:** **declarative reconciliation, not imperative commands.** You do not "start a container"; you submit a Deployment with `replicas: 2` and the controller makes it true and keeps it true.

**Objects we actually created — know each one's job:**

| Object | Job |
|---|---|
| **Namespace** ×3 | Isolation: `fraudloop` (app), `logging` (ELK), `vault` (secrets) |
| **Deployment** | Declares 2 replicas of the scorer; manages ReplicaSets and rolling updates |
| **ReplicaSet** | Created *by* the Deployment; keeps exactly N pods alive (worth naming — it is the layer between Deployment and Pod) |
| **Pod** | The smallest unit; one container in our case |
| **Service** | Stable ClusterIP + DNS name in front of changing pod IPs |
| **Ingress** | HTTP routing from outside to the Service, by hostname |
| **ConfigMap** | Non-secret configuration (log level, thresholds, Logstash host) |
| **Secret** | The Vault token, injected as an environment variable |
| **HPA** | Horizontal Pod Autoscaler: 2 → 6 replicas on CPU |
| **PDB** | PodDisruptionBudget: keeps at least 1 available during voluntary disruption |

**The three probes idea — very likely asked:**

- **Readiness probe** (`/readyz`): is this pod able to serve traffic *now*? Failing it removes the pod from Service endpoints but does **not** restart it.
- **Liveness probe** (`/healthz`): is the process alive? Failing it **restarts the container**.
- **Startup probe:** we did not use one; the readiness probe's `initialDelaySeconds` covers slow model loading instead.

The distinction matters: readiness = "do not send me traffic", liveness = "kill and restart me". Confusing them causes either outage or restart loops.

**Why our readiness endpoint is meaningful:** `/readyz` returns 503 when the model has not loaded. So a pod that cannot actually score never receives traffic. That is a real readiness gate, not a hardcoded `return 200`.

**Zero-downtime deployment — chain the four mechanisms:**

1. `strategy: RollingUpdate` with `maxUnavailable: 0` and `maxSurge: 1` — a new pod must be Ready before an old one is removed.
2. **Readiness probe** — a new pod is not counted as available until it can serve.
3. **`preStop: sleep 5`** — gives the endpoint controller time to remove the pod from the Service *before* the process stops accepting connections.
4. **PodDisruptionBudget** — protects availability during node drains and voluntary eviction.

Measured result: **5,600 of 5,600 requests succeeded during a rolling restart.** The `preStop` hook is the piece we added *because* we measured failures first — that story is in the report on page 5, and it is the single best "we engineered, we did not just configure" example you have.

**HPA details:** targets CPU utilisation at 60%, min 2, max 6, with a 60 s scale-down stabilisation window so it does not flap. It gets metrics from the **metrics-server that ships with K3s** — which is why we did not need Prometheus.

**k3d / K3s:** K3s is a lightweight Kubernetes distribution; k3d runs it inside Docker containers. We chose it because it is the lightest option that still gives a real API server, a real ingress controller (Traefik), and a real HPA on an 8 GB laptop.

**Pod security context** — be ready to list it: `runAsNonRoot`, `runAsUser: 1001`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, all capabilities dropped, `seccompProfile: RuntimeDefault`, with an `emptyDir` mounted at `/tmp` because a read-only root needs somewhere writable.

### 3.6 HashiCorp Vault (secrets)

- **What:** a secrets manager with dynamic credentials, audit, and fine-grained policy.
- **Problem:** secrets in environment variables, config files, or the repository.
- **How used:** Vault holds the **HMAC signing key**. The Ansible `vault` role installs a **read-only policy scoped to one path**, issues a **short-lived token** carrying only that policy, and writes it into Kubernetes as a Secret. The app fetches the key at startup via the Vault HTTP API.
- **The distinction worth making:** the app never receives the **root token**. It gets a policy-scoped token that can read one path and nothing else. That is the difference between "we installed Vault" and "we used Vault properly".
- **The signing key is load-bearing, not decorative:** every `/score` response is HMAC-signed with it, and the dashboard displays the key's source and fingerprint. If Vault is unreachable the app falls back and reports `source: generated`, so the dependency is visible rather than assumed. That is also the demo beat we would have used — scale Vault to zero and watch the source flip.
- **Honest limitation:** Vault runs in **dev mode** — in-memory storage, fixed root token. The *application-facing contract* (policy-scoped token, KV v2 path) is real; the storage backend is not production-grade. Production would use Raft storage with auto-unseal. This is on report page 6; say it before they find it.

### 3.7 ELK stack (logging)

- **What:** Elasticsearch (searchable document store), Logstash (ingest/transform pipeline), Kibana (visualisation).
- **How used:** the app emits **one JSON line per request** and ships it over TCP to Logstash, which forwards to Elasticsearch, which Kibana queries.
- **Why not Filebeat:** Filebeat is the usual shipper, but it is another DaemonSet on an 8 GB laptop. Shipping directly from the app keeps the log path visible in application code and costs one fewer component. Say this as a deliberate trade-off.
- **Index template — a strong answer if asked about data modelling:** Elasticsearch's dynamic mapping made `decision` a `text` field, and terms aggregations fail on `text`. The dashboard panels therefore *saved successfully and rendered empty*. We fixed it with an index template pinning the queried fields to aggregatable types (`keyword`, `float`, `date`), applied automatically by the Ansible role.
- **Mention the retry cost:** after the mapping change we had to delete the old index, because a mapping cannot be changed in place on an existing index. That is normal Elasticsearch behaviour and worth saying.

### 3.8 What we deliberately did not use

Volunteering this makes you look decisive rather than incomplete.

| Not used | Why |
|---|---|
| **Prometheus / Grafana** | ELK is mandated for logging, and HPA uses the bundled metrics-server. A second metrics stack would cost ~400 MB for no extra marks. |
| **Argo CD** | GitOps is one option in the extension list; the ML closed-loop fitted our domain better and needs no extra pods. |
| **MLflow** | Image tag *is* the model version. A registry would solve a problem we did not have. |
| **Filebeat** | The app ships its own logs. |
| **Helm** | Plain manifests are easier to defend line by line in a viva. |

---

## 4. The system design decisions worth explaining

Frame these as **constraints → decisions → consequences**. Examiners reward reasoning over configuration.

1. **Constraint: 8 GB laptop.** Consequence: Jenkins on the host, ELK heaps pinned low, Prometheus dropped, k3d instead of Minikube, one server and one agent.
2. **Constraint: 20 of 30 marks ride on the pipeline running.** Consequence: application deliberately minimal; reliability prioritised over features.
3. **Decision: three layers, no overlap.** Ansible provisions, Jenkins builds and publishes, Kubernetes runs. Each is replaceable without rewriting the others.
4. **Decision: images are immutable and traceable.** Commit SHA tag, commit identity baked into the image and displayed on the dashboard, so "what is running" is answerable.
5. **Decision: the pipeline fails on model regression.** A quality gate, not just tests — that is what makes it an *MLOps* pipeline rather than a generic one.
6. **Decision: secrets never enter the repository.** `.env` and kubeconfigs are gitignored; Vault holds the runtime secret.

---

## 5. The machine-learning part

Keep it short but precise — do not overclaim.

- **Data:** 50,000 synthetic transactions, eight features, ~2% fraud, generated in-repo with a fixed seed. No external download, so the demo works offline and results are reproducible.
- **Model:** logistic regression on the eight features. PR-AUC **0.728**, ROC-AUC **0.990**.
- **Why logistic regression:** the pipeline is the subject. A linear model trains in seconds, has exact feature attribution, and needs no GPU — which matters on this hardware.
- **Threshold is 0.9374, not 0.5.** This will be asked; have it ready:
  > "We train with balanced class weights to cope with the 2% positive rate, and that inflates the predicted probabilities. A fixed 0.5 cut-off blocked about 15% of traffic. So training computes the threshold that reproduces the training base rate — the 98th percentile of predicted probabilities — stores it in the model metadata, and the service reads it from there. That is why a score of 0.61 is allowed."
- **Explainability:** each response includes per-feature contributions, which are *exact* for a linear model (coefficient × scaled value), not an approximation like SHAP. The dashboard shows the three that drove the decision.
- **Quality gate:** build fails below PR-AUC 0.60.
- **Drift:** mean absolute z-score of live feature means against the training baseline. Clean traffic ≈ 0.14, drifted ≈ 1.0+, threshold 0.50.

**Be honest about the drift limitation** — it is on report page 6 and in the README:
> "The drift checker itself is exercised and its exit codes are correct. The scheduled Jenkins job that would chain it to a retrain still needs workspace and baseline-artifact plumbing fixed. And retraining uses regenerated synthetic data, not newly labelled production data — so it is a demonstration of the loop, not a true production retraining system."

Saying this unprompted is far better than being caught by it.

---

## 6. Likely questions and how to answer

**Q: Walk me through what happens when you push code.**
Commit → Jenkins polls and detects it → checkout → build the CI image → lint (ruff) → unit tests (pytest, 14 tests) → train and evaluate the model, failing below PR-AUC 0.60 → build the application image tagged with the commit SHA → push to Docker Hub using a bound credential → `kubectl set image` to the new tag → `kubectl rollout status` with a 600 s timeout → smoke test that execs into a Ready pod and hits `/readyz`. If any stage fails, nothing is deployed.

**Q: Why Jenkins and not GitHub Actions?**
The guidelines name Jenkins, the GitHub hook trigger and Jenkins pipelines specifically. Jenkins also demonstrates controlling an agent, credentials and a credential-bound secret, which is closer to enterprise practice than a hosted runner.

**Q: How do you handle secrets?**
Two places. Build-time: the Docker Hub token is a Jenkins credential bound only to the push stage. Runtime: the signing key lives in Vault behind a read-only policy and a scoped token. Nothing is committed; `.env` and kubeconfigs are gitignored.

**Q: How do you get zero downtime?**
Chain of four: `maxUnavailable: 0` with `maxSurge: 1`, a readiness probe that only passes when the model is loaded, a `preStop` sleep so the pod leaves the Service before it stops accepting connections, and a PodDisruptionBudget. Measured 5,600 of 5,600 requests during a restart.

**Q: How does autoscaling work?**
HPA reads CPU utilisation from metrics-server, targets 60%, scales between 2 and 6, with a 60-second scale-down window to prevent flapping.

**Q: What happens if a pod crashes?**
The ReplicaSet notices the replica count fell below desired and creates a replacement. If the process is alive but unhealthy, the liveness probe fails and the kubelet restarts the container in place.

**Q: Where do logs go?**
Structured JSON from the app → Logstash over TCP → Elasticsearch → Kibana. An index template pins field types so aggregations work.

**Q: How would you make this production-ready?**
Prioritised, concrete: real Vault storage with auto-unseal instead of dev mode; TLS and authentication on Elasticsearch; branch protection and required reviews; a managed cluster with multiple nodes for real HA; reproducible pinned base images with digest pinning; a proper model registry if model count grows; alerts rather than dashboards only; and a git-crypt or sealed-secrets pattern for bootstrap secrets.

**Q: What was the hardest bug?**
Pick one and tell it as a diagnosis story — the pattern matters more than the bug:
> "The pipeline had never actually run. When it first executed it failed five times. Three were real defects: `docker run -v "$PWD"` points at a path that exists only inside Jenkins; the rollout timed out because the HPA had six replicas and they replace one at a time; and the smoke test exec'd into a pod that was already terminating. Each one was found by reading the build log, not by guessing."

**Q: What would you do differently?**
Answer with a design lesson, not regret: "We would run the pipeline earlier. Every stage had been proven by hand, but a pipeline that has never executed is untested — and that is where the real bugs were. Also, we hand-wrote Kibana's Lens format, which is undocumented and version-specific; the classic visualisation format is public API. When a format is undocumented, trial and error is not a debugging strategy."

---

## 7. Known weaknesses — own them first

| Weakness | Your line |
|---|---|
| Vault dev mode | "In-memory, fixed root token. The application-facing contract is real; storage is not production-grade." |
| Elasticsearch security off | "Single-node local cluster, reachable only by port-forward." |
| Single-node-ish cluster | "The zero-downtime guarantee is about pods, not nodes." |
| SCM polling, not webhook | "GitHub cannot reach localhost without a tunnel; polling is the reliable default, webhook documented as the upgrade." |
| Drift job not fully chained | "The checker works; the scheduled job needs workspace and baseline plumbing." |
| Pod restarts under sustained load | "Observed during heavy load testing, likely liveness timing under CPU pressure. Documented as a tuning item." |
| Synthetic data | "Deliberate: reproducible, offline, and the model is not the point." |

Closing line if the discussion gets deep:
> "The deliberate limitation of this project is that the application is small on purpose. What we are demonstrating is the delivery and operations system around it."

---

## 8. Ten-minute revision card

If you have almost no time, memorise these:

- **Three layers:** Ansible provisions, Jenkins builds and publishes, Kubernetes runs.
- **Nine stages:** checkout, CI image, lint, test, train + gate, build, push, deploy, smoke.
- **Gate:** PR-AUC ≥ 0.60, enforced as a build failure.
- **Threshold:** 0.9374 because class weighting inflates probabilities; chosen to match the 2% base rate.
- **Four k8s objects that matter:** Deployment (replicas + rollout), Service (stable address), Ingress (external routing), HPA (2→6 at 60% CPU).
- **Readiness vs liveness:** readiness removes traffic, liveness restarts the container.
- **Zero downtime:** maxUnavailable 0 + readiness probe + preStop drain + PDB. 5,600/5,600.
- **Vault:** read-only policy, scoped token, never the root token.
- **ELK:** app JSON → Logstash → Elasticsearch → Kibana; index template makes aggregations work.
- **Two honest limits:** Vault dev mode, drift job not fully chained.
