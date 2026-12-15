<header class="header-card">
<div class="header-card-top">
<div>
<h1 class="report-title">FraudLoop</h1>
<p class="report-subtitle">Final Report · Capstone Project</p>
</div>
<span class="doc-type-chip">CSE 816</span>
</div>
<div class="meta-grid">
<div class="meta-row"><span class="meta-label">Team</span><span class="meta-value"><strong>ChaasBetterThanLassi</strong></span></div>
<div class="meta-row"><span class="meta-label">Course</span><span class="meta-value">CSE 816 Software Production Engineering</span></div>
<div class="meta-row"><span class="meta-label">Authors</span><span class="meta-value">Kaushalraj Puwar <span class="meta-id">(IMT2023063)</span><br>Harsh Gupta <span class="meta-id">(IMT2023121)</span></span></div>
<div class="meta-row"><span class="meta-label">Repository</span><span class="meta-value"><a href="https://github.com/KaushalrajPuwar/fraudloop">https://github.com/KaushalrajPuwar/fraudloop</a></span></div>
</div>
</header>

## 1. What we built

FraudLoop is a real-time transaction fraud scoring service wrapped in a
complete automated delivery pipeline.

The application is deliberately small: a FastAPI service that accepts a card
transaction, returns a fraud probability and a BLOCK/ALLOW decision, and emits
a structured log line per request. Roughly 450 lines of Python, one container,
no database, no frontend framework, no model registry.

That was a design decision, not a shortcut. The course rubric states the project
is assessed on DevOps engineering rather than application complexity, and 20 of
the 30 marks depend on the pipeline actually working during the viva. Every hour
spent on application features would have been an hour not spent on the pipeline.

The finished system:

```
  git push
     |
     v
  Jenkins .... checkout -> lint -> test -> train + quality gate
               -> build -> push to Docker Hub -> deploy -> smoke test
     |
     v
  Kubernetes (k3d) .... 2-6 replicas behind an ingress
                        HPA on CPU
                        signing key from HashiCorp Vault
                        structured logs to ELK
     |
     v
  Kibana ............. volume, decision split, latency
```

![Jenkins pipeline stage view](images/jenkins-stages.png)

---

## 2. Architecture

### 2.1 Runtime topology

```
  GitHub (public repo, protected main)
     |  poll every 2 min / webhook
     v
  +------------------------------------------------------+
  |  Jenkins - host, Docker Compose, port 8090           |
  |  plugins baked in, jobs created from code            |
  +----------------------+-------------------------------+
                         | docker build / push / kubectl set image
                         v
  +------------------------------------------------------+
  |  Docker Hub   kaushalrajpuwar/fraudloop-scorer       |
  +----------------------+-------------------------------+
                         | image pull
                         v
  +=========== k3d cluster "fraudloop" (2 nodes) ==========+
  |                                                       |
  |  namespace fraudloop                                  |
  |    Deployment scorer x2 --- HPA 2->6 --- Ingress      |
  |         |  rolling update, maxUnavailable 0, PDB      |
  |         +-- startup: reads signing key from Vault     |
  |                                                       |
  |  namespace vault                                      |
  |    Vault (dev mode) --- read-only policy --- token    |
  |                                                       |
  |  namespace logging                                    |
  |    Logstash ---> Elasticsearch ---> Kibana            |
  |        ^                                              |
  |        +-- app writes JSON lines on :5000             |
  +=======================================================+
```

### 2.2 Why Jenkins runs outside the cluster

Two reasons. It keeps roughly 1 GB out of the Kubernetes node, which matters on
an 8 GB laptop. And it avoids a circular dependency: a cluster that needs
Jenkins in order to deploy Jenkins cannot bootstrap itself.

The trade-off is real and worth stating: Jenkins drives the host Docker daemon
from inside a container, which means a `-v "$PWD"` bind mount refers to a path
that exists only inside Jenkins. That cost us a build (see §6).

### 2.3 Three layers, no overlap

Ansible provisions the platform, Jenkins builds and publishes, Kubernetes runs
the result. Nothing in the design does two jobs, and no step is performed by
hand once the platform is up.

---

## 3. Tool choices

| Stage | Tool | Why this one |
|---|---|---|
| Source control | Git + GitHub | Course default |
| CI/CD | Jenkins, declarative pipeline | Course default, and the rubric names the "GitHub hook trigger for GITScm polling" mechanism |
| Build | Docker, multi-stage, non-root | Builder/runtime split keeps pytest and ruff out of the shipped image; 546 MB with a non-root uid |
| Registry | Docker Hub | Named explicitly in the guidelines |
| Configuration management | Ansible, four roles | The rubric awards marks for roles specifically |
| Orchestration | Kubernetes on k3d (K3s) | Local-only requirement; k3d was the lightest option that still gives a real API server, a real ingress, and a real HPA |
| Secrets | HashiCorp Vault | Scored advanced feature |
| Autoscaling | Horizontal Pod Autoscaler | Scored advanced feature |
| Logging | Elasticsearch + Logstash + Kibana | Named explicitly in the guidelines |

### 3.1 What we deliberately did not use

Equally important, because each of these would have cost marks or time for no
return:

- **Prometheus / Grafana.** The rubric mandates ELK for logging, and the HPA uses
  the metrics-server that ships with K3s. Adding a second metrics stack would
  have cost ~400 MB on an 8 GB laptop for no additional marks.
- **Argo CD.** GitOps is one option in the extension list; we took the MLOps
  closed-loop option instead, which fits the domain and needs no extra pods.
- **MLflow.** Model versioning is image versioning here. A registry would have
  added a service and a storage backend to solve a problem we did not have.
- **Filebeat.** The app writes JSON to Logstash directly. One fewer DaemonSet,
  and the log shipping is visible in application code rather than buried in a
  sidecar config.
- **Helm.** Seven plain manifests are easier to read in a report than a chart
  with values indirection.

---

## 4. The cutting-edge extension

Two mechanisms, chosen because together they make the MLOps claim real rather
than cosmetic.

### 4.1 A quality gate inside CI

The training stage is not a smoke test. `ml/train.py` trains the model, scores it
on a held-out split, and **fails the build** if PR-AUC drops below 0.60.

```
PR-AUC     0.7284
ROC-AUC    0.9899
gate       >= 0.60

quality gate passed
```

A model regression cannot reach production, because the pipeline stops before
the image is built. This is the difference between "we run tests in CI" and
"CI understands the artifact".

### 4.2 Drift-triggered retraining

A second pipeline, `jenkins/Jenkinsfile.drift`, runs on a cron every 30 minutes.
It pulls `/stats` from the running service, compares live feature means against
the training baseline, and computes a mean absolute z-score.

```
feature                     baseline        live        z
amount                      100.2175    410.7674    2.719
txn_count_24h                 2.9894      9.3321    3.670
distance_from_home_km        25.0222     74.0092    1.961

mean |z| = 1.4071   threshold = 0.50
DRIFT DETECTED - retraining recommended      (exit 2)
```

Above the threshold it triggers the delivery pipeline, which retrains, re-runs
the quality gate, and redeploys. Production telemetry drives the model, with no
human in the loop.

**The demo:** normal traffic gives `mean |z| = 0.14` and exit 0. A load generator
with `--drift` shifts amounts and distances, the score climbs past 0.50, and the
scheduled job fires a retrain.

### 4.3 Why these two together

The gate alone would be a checkpoint with nothing driving it. The drift loop
alone could deploy a worse model. Together they form a closed loop that cannot
silently degrade: drift triggers retraining, and the gate refuses the result if
it is worse.

---

## 5. Implementation notes worth defending

**The decision threshold is 0.9374, not 0.5.** The model is trained with
`class_weight="balanced"` to cope with a 2% positive rate, and that inflates the
predicted probabilities — a fixed 0.5 cut-off blocked about 15% of transactions.
Training now computes the threshold that reproduces the training base rate (the
98th percentile of predicted probabilities) and writes it into
`model_meta.json`. The model card on the dashboard shows it, and it is why a
score of 0.61 is allowed.

**Every decision is explainable.** The response includes each feature's exact
contribution (coefficient × scaled value, which is exact for a linear model), and
the dashboard renders the three that drove the decision — positives for a BLOCK,
negatives for an ALLOW. This is what makes the demo readable rather than a wall
of numbers.

**The signing key is load-bearing.** The app fetches it from Vault at startup and
HMAC-signs every score response with it. If Vault is unreachable the app falls
back and reports `source: generated` on the dashboard, so the dependency is
visible rather than assumed.

**Scaling cannot take the app down.** `maxUnavailable: 0` with `maxSurge: 1`,
readiness probes, a PodDisruptionBudget, and a `preStop` drain. Measured: 5,600
of 5,600 requests succeeded during a rolling restart.

---

## 6. Challenges

Every item here was hit during development and is documented with its symptom in
the setup guide.

### 6.1 The pipeline had never run

Every stage had been proven by hand: images built manually, pushed manually,
manifests applied manually. When the automated path finally executed, it failed
five times before succeeding, and three of those were genuine defects:

| Failure | Cause |
|---|---|
| Lint: *No such file or directory* | `docker run -v "$PWD"` — a path that exists only inside Jenkins, not on the Docker host. Fixed by mounting the workspace's named volume |
| Deploy: timeout at 240s | The HPA had scaled to six replicas and `maxSurge: 1` replaces them one at a time. Raised to 600s |
| Smoke test: connection refused | It exec'd into `items[0]`, which during a rollout can be a terminating pod. Now filters for a Ready pod and retries |

**The lesson:** a pipeline that has never executed is untested, however carefully
its stages were assembled. The first run is part of the work.

### 6.2 Undocumented schemas

Two of the longest debugging sessions came from formats that were accepted but
not rendered.

**Elasticsearch field mapping.** Logstash's dynamic mapping made `decision` a
`text` field, so terms aggregations failed with *"Fielddata is disabled"*. The
dashboard panels saved fine and rendered empty. Fixed with an index template
pinning the queried fields to aggregatable types, applied by the ELK role.

**Kibana Lens format.** Lens stores configuration in an undocumented,
version-specific state object. Hand-written panels were accepted by the API and
then failed at render with *"Provided column name or index is invalid"*.
Repeated field-shape tweaks were guesses at an internal schema and none worked.
The fix was to stop guessing and use the classic visualization format
(`visState` plus `aggs`), which is a public documented API. It worked first time.

**The lesson:** when a format is undocumented, trial and error is not a debugging
strategy. Find the documented alternative.

### 6.3 Resource constraints

Everything ran on an 8 GB laptop. That constraint shaped the architecture:

- Jenkins on the host, not the cluster (~1 GB saved)
- Elasticsearch heap pinned to 384 MB, Logstash to 256 MB
- Kibana crashed at a 256 MB heap; 640 MB is its floor
- Logstash was OOM-killed nine times at a 512 MB limit — the heap plus JVM
  overhead measured 503 MB. Raised to 1 GB and its default monitoring pipeline
  disabled

### 6.4 A configuration state that locked Jenkins out

An attempt to automate the setup wizard set `runSetupWizard=false` while
referencing init scripts that were never written. Jenkins came up with security
enabled, signup disabled, no users, and no plugins — unusable and unreachable.
The fix was to write the scripts properly: admin account, Docker Hub credential
and both jobs created from environment variables on first boot, with plugins
baked into the image.

---

## 7. Evaluation against the rubric

| Criterion | Marks | Evidence |
|---|---|---|
| Working project | 20 | Nine-stage pipeline green end to end (builds #7, #8, #9); image pushed to Docker Hub and pulled back by the cluster; dashboard reports the deployed commit |
| Vault, Ansible roles, HPA | 3 | Vault with a policy-scoped token; four Ansible roles; HPA scaling 2→6 measured |
| Innovation | 2 | Quality gate in CI plus drift-triggered retraining, both demonstrated |
| Domain-specific | 5 | MLOps × Finance |

---

## 8. Limitations

Stated plainly because they are choices, not oversights.

- **Vault runs in dev mode.** In-memory storage, fixed root token. The
  application-facing contract — policy-scoped token, KV v2 path — is real, but a
  restart loses the secret until the playbook re-seeds it. Production would use
  Raft storage with auto-unseal.
- **Elasticsearch has security disabled.** Single-node local cluster, reachable
  only through a port-forward.
- **Single-node cluster.** One server, one agent. The zero-downtime guarantee is
  about pods, not nodes.
- **Dashboard counters are per-process.** They reset on restart and are summed
  client-side; the durable record is in Elasticsearch.
- **No authentication on the scoring API.** Out of scope for the rubric; the
  Vault integration demonstrates secret handling without building an auth system.

---

## 9. Reproduction

`ansible-playbook ansible/site.yml` brings the platform up from nothing. The
full procedure, including the Windows/WSL2 path and a list of every known
failure with its fix, is in `docs/SETUP-GUIDE.md`.
