# Capstone Project Report: End-to-End DevOps Automation Platform

| Field | Details |
|---|---|
| **Student Name** | Saksham Sehrawat |
| **Roll Number** | `2301730235` |
| **Email** | `sehrawatsaksham85@gmail.com` |
| **Programme** | B.Tech CSE (AI & ML) — K.R. Mangalam University, Gurugram |
| **Project Title** | End-to-End DevOps Automation Platform for a Task Manager API |
| **Repository** | https://github.com/Saksham-24/capstone-devops-platform |

---

## 1. Problem Statement & Objectives
Manual build, configuration, deployment, and recovery processes create configuration drift, slow release cycles, security blind spots, and prolonged downtime during failures. The objective of this Capstone platform is to unify the complete software delivery lifecycle for a Python/Flask + PostgreSQL REST microservice (**`taskapi`**) so every commit moves through automated quality/security gates into a hardened Kubernetes cluster with progressive delivery, full-stack observability, Vault-backed secrets, and verified disaster recovery.

| Requirement | Platform Implementation | Repository Path |
|---|---|---|
| **Version Control** | Logical component commits by `Saksham Sehrawat` on `main` | `.gitignore`, `README.md` |
| **CI/CD Pipeline** | Multi-gate GitHub Actions workflow + identical local runner | `ci-cd/.github/workflows/pipeline.yml`, `ci-cd/run_pipeline.sh` |
| **Containerization** | Multi-stage `python:3.12-slim` image, non-root `UID 10001`, `/healthz` probe | `docker/Dockerfile`, `docker/docker-compose.yml` |
| **Kubernetes Orchestration** | Deployments (`stable`/`canary`), PostgreSQL StatefulSet + PVC, HPA, PDB, NetworkPolicies | `k8s/` |
| **Infrastructure Automation** | Terraform Docker IaC + Ansible host provisioning/hardening + Kustomize | `infra/terraform/`, `infra/ansible/` |
| **GitOps Delivery** | Argo CD `Application`, Kustomize overlay, and pull-based `reconciler.py` | `gitops/` |
| **Monitoring & Logging** | Prometheus recording/alert rules, Grafana dashboard/alerts, JSON logs -> Promtail/Loki | `observability/` |
| **DevSecOps & Vault** | `secret_scan.py`, Bandit, `pip-audit`, Checkov, Trivy, OpenBao/Vault AppRole | `security/` |
| **Advanced Deployments** | Automated Canary (`10% -> 30% -> 60%`) + Blue-Green smoke-gated switch | `k8s/canary_rollout.py`, `k8s/blue_green_switch.sh` |
| **Recoverability** | Checksummed `pg_dump`/SQLite backups, verified restore, and failover controller | `dr/` |

---

## 2. System Design & Architecture

```text
Developer ──git push──▶ GitHub (main) ──▶ CI/CD Gates (Lint, Unit >=85%, Security, Integration, Trivy)
                                                    │
                                                    ▼
                                      GHCR Image (tagged by commit SHA)
                                                    │
                                    ┌───────────────┴───────────────┐
                                    ▼                               ▼
                         Ansible / Terraform                  GitOps Reconciler
                      (Host Hardening & OpenBao)           (gitops/kustomization.yaml)
                                    │                               │
                                    └───────────────┬───────────────┘
                                                    ▼
                          Kubernetes Cluster (k3s / namespaces: taskapi, monitoring)
                          ├── Traefik IngressRoute (weighted: stable vs canary)
                          ├── taskapi-stable (4 pods, HPA 3–8, PDB minAvailable=2)
                          ├── taskapi-canary (0–1 pod during progressive rollout)
                          ├── postgres-0 StatefulSet + PVC + db-backup CronJob
                          ├── NetworkPolicies (default-deny + explicit allow-lists)
                          └── Prometheus + Alertmanager + Grafana + Promtail/Loki
```

### Application Design (`app/main.py` & `app/db.py`)
- **Endpoints:** CRUD `/api/tasks` (with `?priority=low|medium|high` filtering), `/health` & `/healthz` (liveness), `/ready` & `/readyz` (PostgreSQL/SQLite connectivity check), and `/metrics` (Prometheus exposition).
- **Resilience:** `TaskStore.wait_for_db()` applies exponential backoff startup retries so newly scheduled pods survive transient `NetworkPolicy` propagation delays.
- **Telemetry:** Every request emits a single-line JSON log (`ts`, `level`, `event`, `version`, `method`, `path`, `status`, `duration_ms`) and updates `http_requests_total` and `http_request_duration_seconds`.

---

## 3. Implementation Evidence & Verification Results

### 3.1 CI/CD Quality & Security Gates
- **v1.0.0 CVE Catch:** `pip-audit` blocked release `v1.0.0` upon detecting two real advisories in `Flask 3.1.0` (`PYSEC-2026-1377` and `PYSEC-2026-2151`).
- **v1.1.0 Pass:** Upgrading to `Flask 3.1.3` cleared all gates:
  - `flake8`: **PASSED**
  - Unit tests (`app/tests/test_unit.py`): **12 passed in 0.47s** (`95.74%` coverage, exceeding the `85%` gate)
  - `bandit` SAST & `pip-audit`: **0 vulnerabilities**
  - `checkov`: **174/174** application workload checks passed
  - Integration tests (`app/tests/test_integration.py`): **3 passed in 0.20s** against live DB

### 3.2 Canary Deployment vs Blue-Green Analysis
1. **Faulty Canary (`v1.1.0-faulty`, `15%` error injection):** At the `10%` weight step (`350` canary requests vs `3,080` stable requests), Prometheus recorded `11.99%` 5xx error ratio (`> 2.0%` threshold and `+12.0 pp` vs stable). `TaskApiHighErrorRate` fired to Alertmanager, and `canary_rollout.py` automatically shifted weight back to `0%` and scaled `taskapi-canary` to `0`.
2. **Healthy Canary (`v1.1.0`):** Passed `10%` (`463` reqs, `0.00%` err, `48.5 ms` p95), `30%` (`1,373` reqs, `0.00%` err, `64.9 ms` p95), and `60%` (`2,544` reqs, `0.00%` err, `82.0 ms` p95), then promoted via rolling update (`maxUnavailable: 0`) with **`99.86%`** end-to-end availability across `2,790` probe requests.
3. **Strategy Trade-off:** Blue-Green (`k8s/blue_green_switch.sh`) offers instant atomic switching (`~15 ms`) and simplicity, but exposes 100% of traffic on cut-over and requires `2x` steady-state capacity. Progressive Canary bounds blast radius to `10%` of traffic for one analysis window using real SLO telemetry.

### 3.3 Observability (Prometheus, Grafana & Loki)
- **Prometheus:** Scrapes pods dynamically (`prometheus.io/scrape: "true"`), computes `taskapi:error_ratio:rate1m` and `taskapi:latency_p95:rate1m`, and raises `TaskApiHighErrorRate` during canary faults.
- **Centralized Logging (Promtail -> Loki):** LogQL query `{namespace="taskapi", app="taskapi"} | json | status >= 500` pinpointed all `51` HTTP `500` responses directly to `version="1.1.0-faulty"` (`track="canary"`).

### 3.4 Security & Secret Management
- **OpenBao / Vault (`security/`):** Initialized with Shamir `3-of-5` unsealing and file audit logging. Database passwords are generated in memory (`32` chars) and fetched at deploy time via single-use AppRole credentials (`10m` token TTL, read-only `deployer-policy.hcl`), then immediately revoked.
- **Cluster Isolation:** `default-deny-ingress` NetworkPolicy blocks unauthorized pod traffic; intruder probe (`app=intruder`) to `postgres:5432` timed out (`BLOCKED`), while `app=taskapi` pods connected cleanly.

### 3.5 Disaster Recovery & Self-Healing
- **Autoscaling & Self-Healing:** HPA scaled `taskapi-stable` from `3` to `8` pods under canary load and back to `4`; manually deleting 2 live pods maintained **`99.85%`** availability.
- **Backup & Restore (`dr/`):** After dropping the `tasks` table in PostgreSQL, `dr/restore.sh` verified the SHA-256 digest of `tasks_20261123_141912.sql.gz` and restored all **`25`** rows in **`6.3 s`** (RPO `<= 6 h` via CronJob). Health-check failover (`dr/failover.py`) promoted standby in **`1.00 s`**.

---

## 4. Defects Discovered & Fixed During Testing

| Defect Observed | Root Cause | Remediation Implemented |
|---|---|---|
| Pipeline blocked by `pip-audit` | Flask `3.1.0` CVEs (`PYSEC-2026-1377/2151`) | Upgraded to `Flask==3.1.3` |
| New pods briefly crash-looped on startup | `NetworkPolicy` briefly delayed pod-to-DB packets; app exited on first DB error | Added `TaskStore.wait_for_db()` exponential backoff + `startupProbe` |
| Initial backup created empty 20-byte `.gz` while job succeeded | `pg_dump \| gzip` masked `pg_dump` failure exit code | Removed pipe, enabled `set -euo pipefail`, waited for `pg_isready`, asserted `CREATE TABLE` |
| Cluster reverted to `1.0.0` after later `kubectl apply` | Promotion patched cluster directly without updating Git | GitOps `kustomization.yaml` + `reconciler.py` keep Git as single source of truth |
| Traefik returned `404` when canary had `0` pods | Traefik drops weighted backends with zero endpoints | Enabled `allowEmptyServices` / weighted `TraefikService` routing |

---

## 5. Conclusions
The Capstone platform demonstrates an integrated, production-patterned DevOps delivery system: automated quality and security gates prevent defective or vulnerable artifacts from shipping; IaC and GitOps eliminate configuration drift; Prometheus, Grafana, and Loki provide actionable SLO telemetry; Vault AppRole and NetworkPolicies enforce least privilege; and verified backups, self-healing, and Canary rollbacks protect end-user availability.
