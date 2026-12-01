# Capstone Project: End-to-End DevOps Automation Platform (`capstone-devops-platform`)

**Author:** Saksham Sehrawat  
**Roll Number:** `2301730235`  
**Email:** `sehrawatsaksham85@gmail.com`  
**Programme:** B.Tech CSE (AI & ML) — K.R. Mangalam University, Gurugram  
**Repository:** https://github.com/Saksham-24/capstone-devops-platform

---

## 1. Architecture Overview

This repository implements an end-to-end DevOps automation platform for **`taskapi`** (a Python/Flask + PostgreSQL 16 Task Manager REST API), integrating CI/CD quality and security gates, multi-stage containerization, Kubernetes orchestration (k3s), Infrastructure as Code (Terraform + Ansible), GitOps reconciliation, Prometheus/Grafana/Loki observability, OpenBao/Vault secret management, progressive Canary and Blue-Green deployments, and verified Disaster Recovery.

```text
Developer --git push--> GitHub (main) --> CI/CD Pipeline (ci-cd/.github/workflows/pipeline.yml)
   │  Gate 1: flake8 + 12 unit tests (>=85% coverage)
   │  Gate 2: secret_scan.py + Bandit + pip-audit + Checkov
   │  Gate 3: PostgreSQL integration tests + Docker build + Trivy scan -> Push to GHCR
   ▼
Infra & GitOps (infra/ansible/site.yml + infra/terraform/ + gitops/reconciler.py)
   │  OpenBao/Vault AppRole (10m token, least privilege) -> K8s Secret
   │  k8s/canary_rollout.py (10% -> 30% -> 60% -> Promote / Auto-Rollback)
   ▼
Kubernetes Cluster (namespace: taskapi & monitoring)
   ├── Traefik IngressRoute (weighted split: taskapi-stable vs taskapi-canary)
   ├── taskapi-stable (4 pods, HPA 3..8 @ 70% CPU, PDB minAvailable=2, UID 10001)
   ├── postgres-0 StatefulSet + PVC + db-backup CronJob (0 */6 * * *)
   ├── NetworkPolicy default-deny + explicit ingress/DB allow-lists
   └── Prometheus (recording + 4 alert rules) + Grafana + Promtail -> Loki
```

## 2. Repository Layout

| Directory | Responsibility |
|---|---|
| [`app/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/app) | Flask Task Manager REST API (`main.py`, `db.py`), pinned `requirements.txt`, and unit/integration tests |
| [`docker/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/docker) | Multi-stage non-root `Dockerfile` (`UID 10001`), `.dockerignore`, and local Compose stack |
| [`k8s/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/k8s) | Kubernetes Deployments, Services, ConfigMap, PostgreSQL StatefulSet/CronJob, HPA/PDB, NetworkPolicies, Traefik split, `canary_rollout.py`, and `blue_green_switch.sh` |
| [`infra/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/infra) | Terraform Docker IaC (`infra/terraform/`) and Ansible host provisioning & hardening (`infra/ansible/`) |
| [`gitops/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/gitops) | Kustomize overlay, Argo CD `Application` manifest, and pull-based `reconciler.py` |
| [`ci-cd/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/ci-cd) | GitHub Actions `pipeline.yml` and identical local runner `run_pipeline.sh` |
| [`security/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/security) | OpenBao/Vault config, least-privilege HCL policy, `bootstrap.sh`, `fetch_secrets.py`, Checkov config, and `secret_scan.py` |
| [`observability/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/observability) | Prometheus scrape/alert rules, Grafana dashboard & alerts, JSON logging + Promtail/Loki config, and sample logs/metrics |
| [`dr/`](https://github.com/Saksham-24/capstone-devops-platform/tree/main/dr) | Verified backup (`backup.sh`), restore (`restore.sh`), failover (`failover.py`), and RPO/RTO SLA documentation |
| [`docs/CAPSTONE_REPORT.md`](https://github.com/Saksham-24/capstone-devops-platform/blob/main/docs/CAPSTONE_REPORT.md) | Complete 120-mark technical report with architecture, evidence, and defect analysis |

## 3. End-to-End Lifecycle Flow

1. **Code & Local Verification:** Run unit/integration tests (`pytest`), `flake8`, and `security/secret_scan.py`.
2. **CI/CD Gates (`ci-cd/run_pipeline.sh`):** Blocks faulty builds on lint errors, `<85%` coverage, Bandit SAST findings, CVEs (`pip-audit` caught Flask 3.1.0 `PYSEC-2026-1377` / `2151`, fixed by upgrading to `3.1.3`), or Checkov/Trivy violations.
3. **Provisioning (`infra/`):** Terraform provisions reproducible local/container infrastructure; Ansible hardens SSH/UFW, bootstraps secrets from OpenBao, and applies `gitops/`.
4. **Progressive Delivery (`k8s/canary_rollout.py` & `gitops/`):** Shifts traffic `10% -> 30% -> 60%` while querying Prometheus SLO rules (`taskapi:error_ratio:rate1m`, `taskapi:latency_p95:rate1m`), auto-rolling back faulty releases or promoting and committing the release tag to Git.
5. **Operate & Recover (`observability/` & `dr/`):** Prometheus alerts fire to Alertmanager, Promtail ships JSON logs to Loki, HPA scales `3 -> 8` pods under load, and `dr/restore.sh` recovers dropped tables in `6.3 s`.

## 4. Prerequisites & Quick Start

- **Prerequisites:** Python 3.11+, Docker & Docker Compose v2, `kubectl` + Kubernetes (k3s / Minikube), Terraform `>= 1.5`, Ansible, and OpenBao (`bao`) / Vault (optional for secret demo).

### Run Application & Tests Locally

```bash
pip install -r app/requirements-dev.txt
./ci-cd/run_pipeline.sh
```

### Run Local Multi-Container Stack

```bash
read -rsp "Postgres password: " POSTGRES_PASSWORD && export POSTGRES_PASSWORD && echo
read -rsp "Grafana password: " GRAFANA_ADMIN_PASSWORD && export GRAFANA_ADMIN_PASSWORD && echo
docker compose -f docker/docker-compose.yml up -d --build
curl -s http://localhost:8000/readyz
curl -s http://localhost:8000/metrics | head -n 20
```

### Provision with Terraform / Ansible / Kubernetes

```bash
# Terraform local scaling
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform apply -var="replicas=2" -auto-approve

# Kubernetes / GitOps deployment
kubectl apply -k gitops/
python3 k8s/canary_rollout.py --image ghcr.io/saksham-24/taskapi:1.1.0 --version 1.1.0
```

## 5. Sample Outputs & Verification Summary

- **CI/CD Pipeline:** `12` unit tests (`95.74%` coverage) + `3` integration tests passed; `0` CVEs (`pip-audit`); `174/174` Checkov app workload checks passed.
- **Canary Rollout:** Faulty `1.1.0-faulty` (`15%` error injection) rolled back automatically at the `10%` step (`11.99%` error ratio > `2%`); healthy `1.1.0` promoted through `10% -> 30% -> 60%` with `0.00%` errors and `99.86%` ingress availability.
- **Autoscaling & Self-Healing:** HPA scaled `3 -> 8` pods under load; deleting 2 live pods recovered automatically with `99.85%` availability.
- **Disaster Recovery:** Dropped `tasks` table restored from verified `tasks_20261123_141912.sql.gz` (`25` rows) in **`6.3 s`**; failover controller promoted standby in **`1.00 s`**.

## 6. Security & Recoverability Notes
- **Zero Secrets in Git:** Database credentials are generated in runtime memory by `security/bootstrap.sh`, stored in OpenBao KV v2, and fetched via short-lived (`10m`) single-use AppRole tokens.
- **Container & Pod Hardening:** Non-root `UID 10001`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `RuntimeDefault` seccomp, and `default-deny-ingress` NetworkPolicies.
- **Backup Integrity:** `dr/backup.sh` avoids pipe error masking, asserts `CREATE TABLE` exists in SQL dumps, and validates SHA-256 checksums before `dr/restore.sh` touches the target database.
