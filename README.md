# Repository Manager

A read-only FastAPI service for exploring bundled Python repository examples, with a tested delivery chain from Git to a container image, Argo CD, Kubernetes, and Prometheus/Grafana. The current example contains three Python files.

The API lists examples, returns source files, and reports file counts and module names. It does not yet parse dependencies or provide a project browser, database, user accounts, or arbitrary repository imports. Interactive API documentation is at `/docs`.

## Run and test

Requires Python 3.12+, `uv`, and Bash. From the repository root:

```bash
uv sync --directory backend --locked
./scripts/test.sh
./scripts/run.sh
```

The tests currently report `TESTS: 10/10`. In another terminal:

```bash
curl -fsS http://localhost:8080/healthz
curl -fsS http://localhost:8080/cases
curl -fsS http://localhost:8080/cases/basic_project/summary
curl -fsS http://localhost:8080/metrics
```

Use `PORT=8081 ./scripts/run.sh` for another port.

| Endpoint | Response |
| --- | --- |
| `GET /` | `{"status":"ready"}` |
| `GET /healthz` | `{"status":"ok"}` |
| `GET /cases` | Available bundled examples |
| `GET /cases/basic_project` | Three Python files and their contents |
| `GET /cases/basic_project/summary` | File count and module names |
| `GET /metrics` | Prometheus request counter and latency histogram |

## Build and publish

```bash
docker build -t repo-manager:local .
docker run --rm -e PORT=8080 -p 127.0.0.1:8080:8080 repo-manager:local
```

On an Apple-silicon Mac, Docker Desktop can run the existing published Intel image
using [emulation](https://docs.docker.com/build/building/multi-platform/#qemu):

```bash
docker run --rm --platform linux/amd64 -e PORT=8080 -p 127.0.0.1:8080:8080 \
  ghcr.io/dmen6l/repo-manager:78857c8595d273a5c372697a4069dd49f573a008
```

The `CI` workflow tests pull requests. Pushes to `main` also build the image, smoke-test `/healthz` on port 9123, scan it, and publish `ghcr.io/dmen6l/repo-manager:` followed by the full 40-character commit SHA. Only `main` updates `latest`; Kubernetes uses a full SHA tag.

The existing `m6-finisher` branch can also publish SHA-tagged images. An arbitrary rehearsal branch does not publish on push. The test job must pass before publishing starts (`needs: test`). CI holds no credentials for the application cluster.

## Deploy through Git

The Application `repo-manager` in namespace `argocd` follows `main` in this repository and deploys `k8s/` into namespace `m4`. Automated sync, `prune`, and `selfHeal` are enabled. The Deployment declares two replicas.

Use a running cluster with Argo CD 3.5.3 and an existing `m4` namespace. Published app images currently support `linux/amd64`; use an Intel/Linux cluster for the GitOps demonstration. A successful local Compose build on an Apple-silicon Mac does not prove that Kubernetes can pull the published image. See [environment preparation](docs/DEFENSE.md#environment-preparation).

Create `app-secret` separately if it does not exist. The required key, `FORWARDED_ALLOW_IPS`, is Uvicorn's trusted-proxy allowlist. Argo CD never manages this Secret:

```bash
kubectl -n m4 create secret generic app-secret \
  --from-literal=FORWARDED_ALLOW_IPS=127.0.0.1,::1
kubectl apply -f argocd/application.yaml
kubectl -n argocd get application repo-manager -w
```

This is the one-time handover. Subsequent app changes are commits to `main`, rather than manual `kubectl apply -f k8s/` or `kubectl set image` commands.

For a release, wait for build commit B to publish its image. Then make deployment commit D that changes the tag in `k8s/deployment.yaml` to B's full SHA. Merge D and check:

```bash
kubectl -n argocd annotate application repo-manager \
  argocd.argoproj.io/refresh=normal --overwrite
kubectl -n argocd get application repo-manager
kubectl -n m4 rollout status deployment/repo-manager --timeout=180s
kubectl -n m4 get pods -l app=repo-manager -o wide
kubectl -n m4 get deployment repo-manager -o jsonpath='{..image}'
```

The Application should become `Synced` and `Healthy`. Git revision D and image tag B intentionally name different commits: one selects the version, the other built it. [The chain rehearsal](docs/DEFENSE.md#the-90-second-chain) shows how to match that evidence.

## Rollback

Argo CD deploys the `main` branch from the `k8s` folder. Undo the deployment commit with a new Git commit:

```bash
git switch main
git pull --ff-only
git log --oneline -- k8s/deployment.yaml
git revert DEPLOY_COMMIT_SHA
git push origin main
```

Replace `DEPLOY_COMMIT_SHA` with the actual deployment commit from the log. If `main` requires pull requests, create a rollback branch, push it, and merge that PR instead. Revert a merge with `git revert -m 1 MERGE_SHA`; normal and squash commits use `git revert COMMIT_SHA` without `-m`.

Refresh Argo CD and repeat the deployment checks. The Deployment must show the previous image and recover to `Synced`/`Healthy`. Do not use `kubectl rollout undo`: self-heal would restore the image still named in Git. The defense guide explains a repository-specific trap: the image before the first metrics deployment does not expose `/metrics`.

## Monitor the service

For local development, start Docker and run:

```bash
docker compose -f monitoring/compose.yaml up -d --build
python3 scripts/check_monitoring.py
```

Open <http://localhost:9090/targets> and <http://localhost:3000/d/repo-manager-red>. Prometheus 3.13.3 scrapes every five seconds. Grafana 13.2.3 loads `dashboards/repo-manager.json`: request rate by route, the 5xx fraction, p95 latency, and `up`. Metrics use route templates; unknown paths share `unmatched`. Each request produces a JSON log line.

This Compose stack monitors its own app container. For the assessed Argo CD → Pods → dashboard chain, use the separate [Kubernetes monitoring preparation](docs/DEFENSE.md#monitor-the-actual-kubernetes-pods). It scrapes the actual `m4` Pods and reuses the same dashboard JSON. A Compose dashboard alone is not evidence of traffic reaching the Argo CD deployment.

## Infrastructure as code

`infra/` manages a Docker image, network, and container. Every input has a description and a default. The provider constraint is `~> 4.6`, with Docker provider 4.7.0 and its checksums recorded in `infra/.terraform.lock.hcl`.

```bash
terraform -chdir=infra init -lockfile=readonly
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
terraform -chdir=infra plan
```

A fresh plan creates three resources. Use `terraform -chdir=infra destroy` after an apply exercise. Commit the lock file; never commit state, provider cache, plans, or variable-value files. The separate Ansible exercise must report `changed=0` on its second run.

## Defense: 30 points

| Part | Points | Preparation and evidence |
| --- | --- | --- |
| Ready | 5 | Confirm the instructor's freeze SHA; successful `main` CI; a public GHCR image under that SHA; `k8s/`, `argocd/`, `infra/`, `dashboards/`; run/deploy/rollback instructions above. |
| The chain | 5 | Rehearse 90 seconds: a build commit, its CI/image, Argo's Git revision, the Pods' image, and metrics from those Pods. |
| One live change | 10 | Predict first; perform the drawn change; show evidence; explain why; undo it and prove recovery. |
| Questions | 10 | Answer repository-specific questions and “why?”, including a verified red Actions run. |

The [defense guide](docs/DEFENSE.md) covers all eight official live-change scenarios, predictions, evidence, undo steps, real failed CI examples, and practice questions. This is an oral/live assessment: passing M6 does not automatically award these 30 points.

Get the freeze SHA and slot from the instructor. A preparation branch does not update a frozen submission. Preserve evidence for the confirmed freeze commit and make live changes only in the permitted rehearsal/defense environment.

## Repository map

| Path | Purpose |
| --- | --- |
| `backend/src/backend/server.py` | API and metrics endpoint |
| `backend/src/backend/metrics.py` | Request instrumentation and JSON logs |
| `backend/tests/` | API and metrics tests |
| `Dockerfile`, `.dockerignore`, `backend/uv.lock` | Container build and locked dependencies |
| `.github/workflows/` | Tests, image publication, course checks |
| `k8s/`, `argocd/` | App's GitOps desired state |
| `infra/`, `ansible/` | Terraform and Ansible exercises |
| `monitoring/`, `dashboards/` | Local monitoring and dashboard source |
| `docs/MONITORING_DEMO.md` | Recipe for monitoring the actual Kubernetes Pods |
| `docs/OPERATIONS.md` | Detailed setup and checker commands |
| `docs/DEFENSE.md` | Assessed demonstration and question practice |

The last verified `main` revision before this branch was `69c12c8c6c17303e6a76bbadcc2d4f4dfe56067e`: its [CI](https://github.com/DMen6L/repo-manager/actions/runs/47639953649) and [full M6](https://github.com/DMen6L/repo-manager/actions/runs/47639953734) runs passed. These are historical evidence links, not a claim about the instructor's freeze SHA or current cluster uptime.
