# Defense preparation

Prepare by **11 December**. The exact exam slot, freeze deadline, and freeze commit still
need to be confirmed with the instructor. This guide covers the eight live changes supplied
by the instructor and the 30-point rubric; it does not replace the freeze rules.

The service currently lists bundled Python examples, returns their source, and summarizes
file counts and module names. It has health and metrics endpoints. Explain those actual
features when introducing the project. See [README](../README.md) for normal operation and
[Operations](OPERATIONS.md) for detailed setup and milestone checkers.

## Environment preparation

On the Apple-silicon Mac, start Docker Desktop and check `docker version` for a `Server:`
section. The current published app image is Intel-only. Docker Desktop can emulate it:

```bash
docker run --rm --platform linux/amd64 --name repo-manager-practice \
  -e PORT=8080 -p 127.0.0.1:8080:8080 \
  ghcr.io/dmen6l/repo-manager:78857c8595d273a5c372697a4069dd49f573a008
```

In another terminal:

```bash
curl -fsS http://localhost:8080/healthz
curl -fsS http://localhost:8080/cases/basic_project/summary
curl -fsS http://localhost:8080/metrics
```

Stop that container with Ctrl-C before starting the local Compose stack on port 8080.
Compose builds the app locally for the Mac's architecture; it is useful for dashboard and
traffic practice. Terraform already specifies `linux/amd64` for both image and container,
so its apply exercise uses emulation too. This uses Docker Desktop's
[built-in emulation support](https://docs.docker.com/build/building/multi-platform/#qemu).
No CI architecture change is included here.

Docker emulation by itself does **not** complete commit → CI → image → Argo CD → Pods.
A native ARM64 kind node still cannot pull the current Intel-only app as an ARM64 image.
For the full chain, use an Intel/Linux Kubernetes cluster with Argo CD, controlled from
your own screen, or agree another environment with the instructor. An existing course
Linux environment is an option. Kubernetes and Argo CD must be running during the exam;
their past CI test clusters have already been deleted.

### Monitor the actual Kubernetes Pods

Follow the separate [Kubernetes monitoring recipe](MONITORING_DEMO.md) on the chosen
Intel cluster. It discovers the actual `m4` Pods and provisions the committed dashboard.
The regular local Compose dashboard watches a different container and cannot establish
this part of the chain. The recipe is documented for rehearsal and has not yet been
verified on your exam cluster.

Use an explicit context for every live exercise. Set its actual name from
`kubectl config get-contexts`, then define this function in each terminal:

```bash
DEFENSE_CONTEXT=your-intel-cluster-context
kc() { kubectl --context "$DEFENSE_CONTEXT" "$@"; }
kc get nodes -o wide
kc -n argocd get application repo-manager
kc -n m4 get deployment,service,pods
```

If Argo CD is not installed, use the pinned, fingerprint-checked Argo CD 3.5.3 install
instructions from Week 10. Create namespace `m4` and the external `app-secret` as documented
in the README. Apply `argocd/application.yaml` once; Argo CD then applies `k8s/` from
GitHub's `main`. Do not substitute local manifest applies for the GitOps demonstration.

## Readiness at the freeze commit: 5 points

Record the instructor's exact freeze SHA and slot. Inspect that commit, not just whichever
branch happens to be checked out. Preserve its SHA and Actions/image links for the exam.

| Evidence | What to verify |
| --- | --- |
| Git | Freeze SHA is on the required default branch and meets the instructor's cutoff. |
| CI | The `CI` run for that SHA is green: tests, build, smoke test, scan, publication. |
| Image | GHCR contains a public image with that complete 40-character SHA tag. |
| Files | `k8s/`, `argocd/`, `infra/`, `dashboards/`, and run/deploy/rollback instructions exist at that commit. |
| Live environment | Correct context; nodes Ready; Argo `Synced`/`Healthy`; two app Pods Ready; actual Pod targets UP; four dashboard panels. |

Example inspection commands, after assigning `FREEZE_SHA` to the confirmed SHA:

```bash
git show --no-patch --format=fuller "$FREEZE_SHA"
git ls-tree --name-only "$FREEZE_SHA" k8s argocd infra dashboards README.md
git show "${FREEZE_SHA}:k8s/deployment.yaml"
docker buildx imagetools inspect "ghcr.io/dmen6l/repo-manager:$FREEZE_SHA"
```

The last verified main revision before this preparation branch was
`69c12c8c6c17303e6a76bbadcc2d4f4dfe56067e`, with successful
[CI](https://github.com/DMen6L/repo-manager/actions/runs/47639953649) and
[M6](https://github.com/DMen6L/repo-manager/actions/runs/47639953734). It is historical
evidence, not a declaration of the instructor's freeze commit or current cluster uptime.

## The 90-second chain

Open these tabs and terminals before the timer starts. Practise the explanation aloud.

| Time | Show | Say |
| --- | --- | --- |
| 0–15 s | Build commit B in GitHub and its code | “This commit is the source of this image.” |
| 15–30 s | B's successful CI test and publish jobs | “Tests gate publication; the job smoke-tests and scans the image.” |
| 30–40 s | GHCR's full-SHA tag B | “This tag identifies the build commit; Kubernetes does not use latest.” |
| 40–55 s | Argo Application: source `main/k8s`, revision D, Synced/Healthy | “Deployment commit D selects image B. Argo reconciles that desired state.” |
| 55–70 s | Ready Pods and their actual container image | “These Pods run B, matching Git.” |
| 70–90 s | Prometheus Pod targets and Grafana, with traffic | “Prometheus scrapes these Pod IPs; Grafana queries those samples.” |

Build commit B and deployment commit D usually differ. The deployment change must name an
image that already exists, so it points back to B. Argo's source revision can be a later
merge/documentation commit as long as its `k8s/deployment.yaml` still selects B.

The current manifest selects build `78857c8595d273a5c372697a4069dd49f573a008`;
commit `ba77a3e8563f857cec221b14e0224adaf25cf997` selected that image, and main
`69c12c8…` merged it. Recheck the values at the confirmed freeze; do not memorize stale SHAs.

Evidence commands:

```bash
kc -n argocd get application repo-manager \
  -o jsonpath='{.status.sync.revision}{"\n"}{.status.sync.status}{" "}{.status.health.status}{"\n"}'
kc -n m4 get deployment repo-manager -o jsonpath='{..image}{"\n"}'
kc -n m4 get pods -l app=repo-manager -o wide
kc -n m4 get pods -l app=repo-manager \
  -o 'custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image,READY:.status.containerStatuses[0].ready'
```

With the recipe's port-forward running, send traffic to `http://localhost:18080/healthz`.
Match Prometheus's target IPs to `get pods -o wide`, then show the dashboard. Restart the
app port-forward if its chosen Pod was replaced.

## Routine for every live change

1. Say the prediction **before editing**: what changes, when, what users observe, and why.
2. Start from the agreed baseline with a clean worktree. Make a focused branch/commit.
3. Push and merge through the permitted Git workflow. Argo reads GitHub `main`, not a local branch.
4. Show Git, Argo, and the relevant runtime evidence. A green commit alone is insufficient.
5. Revert only the exercise's commit, push/merge, and prove recovery. Keep the audit trail.

For changes 2 and 5, the instructor explicitly asks for a manual Kubernetes action as part
of the experiment. That manual action tests self-heal; the desired state still lives in Git.
Do not practise disruptive changes on a shared cluster or change a frozen submission unless
the instructor's rules allow it. A separate practice repository requires its own Argo repoURL.

After merging a Git change, request an immediate refresh rather than waiting for polling:

```bash
kc -n argocd annotate application repo-manager \
  argocd.argoproj.io/refresh=normal --overwrite
kc -n argocd get application repo-manager
```

### 1. Make readiness fail permanently through Git

**Prediction:** the new Pod runs but never becomes Ready. A failed readiness probe removes
that Pod from Service endpoints; it does not restart the container. The existing two healthy
Pods can keep serving because the default rolling strategy allows one extra Pod and zero
unavailable replicas for a desired count of two. Expect a stalled rollout, not necessarily
a total outage.

Change only `readinessProbe.httpGet.path` in `k8s/deployment.yaml` from `/healthz` to
`/defense-readiness-fails`, then commit/push/merge. Leave liveness intact.

```bash
kc -n m4 get pods -l app=repo-manager -w
kc -n m4 describe deployment repo-manager
kc -n m4 get endpointslices -l kubernetes.io/service-name=repo-manager -o yaml
```

Describe the new Pod: readiness HTTP 404, `Ready=False`, and no readiness-caused restart.
The endpoint's ready condition is false or the Pod is excluded from usable endpoints.
Argo can be `Synced` while health remains `Progressing` and eventually `Degraded`.
Prometheus can still scrape an unready Pod; `up=1` does not establish application readiness.

**Put back:** revert that Git commit. Refresh, wait for rollout completion, and show two
Ready Pods and successful Service traffic.

### 2. Add one copy through Git, then scale by hand

**Prediction:** replicas `2 → 3` in Git adds one Pod without replacing the original two.
Manual scaling to five is drift; self-heal returns the Deployment to three.

Change `spec.replicas` to `3` in `k8s/deployment.yaml`, commit/push/merge, then:

```bash
kc -n m4 rollout status deployment/repo-manager --timeout=180s
kc -n m4 get deployment repo-manager
kc -n m4 scale deployment/repo-manager --replicas=5
kc -n m4 get deployment repo-manager -w
```

Show the count returning to three and Git still declaring three. Reconciliation timing is
not an exact stopwatch guarantee. **Put back:** revert the replicas commit and verify two
Ready Pods. Explain: Git owns replicas; this project has no HPA competing for that field.

### 3. Roll back the last deploy

**Prediction:** reverting the image-selection commit makes Argo roll out the previous image.
The revert is a new commit, so both the deployment and its undo remain visible.

Find the actual image-changing commit, rather than blindly reverting the latest merge:

```bash
git log --oneline -- k8s/deployment.yaml
git show DEPLOY_COMMIT_SHA -- k8s/deployment.yaml
```

Replace `DEPLOY_COMMIT_SHA` with the chosen full SHA. Revert a normal/squash commit with
`git revert DEPLOY_COMMIT_SHA`; revert its merge commit with `git revert -m 1 MERGE_SHA`.
Push/merge the revert. Show the previous image, a completed rollout, Argo `Synced`/`Healthy`,
and a working health endpoint. Do not use `kubectl rollout undo`: Git would still select the
newer image, so self-heal would restore it.

**Repository-specific trap:** reverting the original `ba77a3e…` image bump restores
`63d6c2b…`, which predates `/metrics`. Health may work while monitoring fails. For a rehearsal
that preserves monitoring, first agree two available metrics-capable images, verify both
tags, and prepare a new focused image bump between them. Both `78857c8…` and `ba77a3e…`
contain metrics code; verify registry availability before choosing them. Reverting that new
bump returns to the metrics-capable baseline. Do not alter the freeze just to stage this.

**Put back:** if the instructor requires the original newer version restored, revert the
exercise's revert in Git. Otherwise keep the requested rollback and prove its health.

### 4. Change a ConfigMap setting and show the app using it

**Prediction:** ConfigMap-backed environment variables are read when the container starts.
Editing the ConfigMap alone does not change the environment of existing containers.

A visible exercise is `PORT=8080 → 8090`. In one Git change, update:

- `k8s/configmap.yaml`: quoted `PORT: "8090"`.
- `k8s/deployment.yaml`: `containerPort: 8090` and quoted `prometheus.io/port: "8090"`.

The Pod-template change triggers the rollout. Probes and Service target the named port
`http`, so they follow the new container port; the Service still exposes port 80.

```bash
kc -n m4 rollout status deployment/repo-manager --timeout=180s
kc -n m4 get configmap repo-manager-config -o jsonpath='{.data.PORT}{"\n"}'
kc -n m4 exec deployment/repo-manager -- printenv PORT
kc -n m4 logs deployment/repo-manager --tail=20
```

Show `PORT=8090`, the Uvicorn listening address, successful Service traffic, and Prometheus
targets on 8090. Restart a disconnected port-forward after the rollout. This proves the
app consumed the value, rather than just proving a ConfigMap was edited.

**Put back:** revert the complete change, restoring all three values to 8080, then verify.
If using `UVICORN_LOG_LEVEL` instead, explain that it controls Uvicorn logging; the custom
JSON request logger prints independently and will not disappear merely because it is `warning`.

### 5. Delete the Service by hand and watch

**Prediction:** self-heal recreates the missing Service from Git. Its name, selector, and
ports return; its UID changes and its allocated ClusterIP may change. No app image is built
and the app Pods need not restart. This demonstrates self-heal, rather than pruning.

```bash
kc -n m4 get service repo-manager -o jsonpath='{.metadata.uid}{" "}{.spec.clusterIP}{"\n"}'
kc -n m4 delete service repo-manager
kc -n m4 get service -w
```

Watch the list because a named `get service repo-manager -w` can exit while the Service is
absent. Show the recreated UID, selector, endpoints, and successful traffic.
A running Service port-forward can continue talking directly to its chosen Pod even during
Service deletion; that alone is not proof the Service survived or was recreated.

**Put back:** self-heal is the restoration; confirm Git still contains the Service and Argo
is `Synced`/`Healthy`. Do not manually create it as the evidence step.

### 6. Add a failing test and prove no image is published

**Prediction:** the test job is red and the publish job is skipped because of `needs: test`.
The cluster continues running the previously selected image.

Add `backend/tests/test_defense_failure.py` with an intentionally failing test:

```python
def test_defense_blocks_publication():
    assert False, "Intentional defense exercise"
```

Run `./scripts/test.sh`; expect a nonzero exit and a failed test count. Commit and push to
the instructor-approved test environment. Show the failing test job, the skipped publish
job, and the absence of an image under this new commit SHA.

**Important scope of the proof:** this CI publishes only on pushes to `main` and the
existing `m6-finisher` branch. PR jobs never publish, even when tests pass. A red PR alone
does not prove that test failure blocked an otherwise eligible publication. Use an agreed
eligible push in a rehearsal environment and show the `needs` dependency. Do not break the
required green freeze commit for practice.

**Put back:** revert the failing-test commit and push/merge. Show tests green and the new
successful commit's image; do not skip the test, weaken the gate, or overwrite the bad SHA tag.

### 7. Stop the app: what does Prometheus show, and how fast?

**Prediction:** a scrape target that remains configured but stops answering reports `up=0`
after its next failed scrape. This stack scrapes every 5 s with a 4 s timeout; allow scrape
scheduling, network timeout, and Grafana refresh time. It is not an instant push notification.

For a sustained GitOps outage, agree a temporary Git change to `spec.replicas: 0`.
Manual `kubectl scale --replicas=0` may be healed before Prometheus observes the outage.
Watch the Pods disappear, then query:

```promql
up{job="app"}
up{job="app-service"}
```

With the Kubernetes monitoring recipe, Pod-discovered `app` targets disappear when there
are no Pods: `up{job="app"}` eventually has **no series**, rather than necessarily zero.
The fixed `app-service` target remains and reports zero. Historical graph samples remain;
the application's counters are not rewritten to zero. Desired replicas zero can even be
`Synced`/`Healthy` in Argo while users cannot reach the service.

For local monitoring practice, `docker compose -f monitoring/compose.yaml stop app` keeps
its fixed `app:8080` scrape target configured, so `up{job="app"}` becomes zero. This local
exercise is separate from the Kubernetes/Argo chain.

**Put back:** revert the replicas-zero commit and show two Ready Pods and both jobs UP.
For the local variant, run `docker compose -f monitoring/compose.yaml start app` instead.

### 8. Change one infra value and read the plan

**Prediction with existing applied state:** changing `host_port` from 8080 to 9090 replaces
the container because Docker cannot edit published ports in place. Changing `restart_policy`
from `no` to `unless-stopped` updates the container in place.

Choose a default in `infra/variables.tf`, change it through Git, then run:

```bash
terraform -chdir=infra init -lockfile=readonly
terraform -chdir=infra fmt -check
terraform -chdir=infra validate
terraform -chdir=infra plan
```

Read the resource address, `~` or `-/+`, reason, and totals aloud. With existing state,
host-port replacement is `1 to add, 0 to change, 1 to destroy`; restart-policy update is
`0 to add, 1 to change, 0 to destroy`. **With fresh/no state**, the default plan creates
three resources, so do not claim it demonstrates replacement. A plan does not apply changes.

The applied-state variant needs a successful baseline `terraform apply` first, using a free
host port and the correct Docker socket. On macOS:

```bash
export DOCKER_HOST="$(docker context inspect --format '{{.Endpoints.docker.Host}}')"
```

Do not apply the exercise's change unless requested. **Put back:** revert the default edit
and show the baseline plan. Destroy practice resources when finished. Commit the lock file;
never stage state, `.terraform/`, saved plans, or variable-value files.

## A real red Actions run

Use the [failed Docker build](https://github.com/DMen6L/repo-manager/actions/runs/40090020719).
At commit `81bd1e3afb21f162a8813fb8abed135274d990a6`, tests passed but the image build failed.
The public check annotation says:

```text
failed to read dockerfile: open Dockerfile: no such file or directory
```

The workflow used build context `.` at the repository root, while the Dockerfile lived under
`backend/`. The final fix, `b3d45af8c5b7d7670da64fcb8e7b51de276d13a9`, moved the Dockerfile
to the root and aligned its COPY paths with root context. Show the actual history:

```bash
git show 81bd1e3:.github/workflows/ci.yml
git ls-tree -r --name-only 81bd1e3 -- Dockerfile backend/Dockerfile
git show b3d45af -- Dockerfile backend/Dockerfile .github/workflows/ci.yml
```

Answer: “The test stage was green, but the build stage could not find its Dockerfile. I fixed
the Dockerfile location and COPY paths to match the build context. Publication did not run
after the failed build.” **Why?** Build context determines available files and the default
Dockerfile location; passing unit tests cannot establish that the container can be built.

Backup: [intentional broken health test](https://github.com/DMen6L/repo-manager/actions/runs/37437939983).
Commit `aae9a016ae2ad669a6e42852c39a6838a851e356` changed the expected health status from
200 to 201 while the API still returned 200. Commit `466df4b474c54968337c66b1e9c4965ed67f3f77`
restored the correct expectation. Explain why fixing an incorrect test expectation was
appropriate there; do not describe it as an application outage or invent an unavailable log.

## Questions to practise aloud

For each answer, give the behavior, explain **why**, then point to your file or command.

| Question | Answer and evidence |
| --- | --- |
| What does the service actually do? | Read-only exploration of bundled Python examples; inspect `backend/src/backend/server.py` and `/docs`. No dependency graph has been implemented. |
| Why does a failed test stop publication? | The test script exits nonzero; `publish` declares `needs: test`. Show `scripts/test.sh` and `ci.yml`. |
| Why is a green PR not proof of a published image? | Publication requires a push event on an eligible branch. Inspect the job's `if` and the registry SHA tag. |
| What does the full image SHA identify? | The source commit used to build it. The later deployment commit selects that image. |
| What does COPY read from? | The Docker build context, not the Dockerfile's directory. Connect this to the actual red run. |
| Why `0.0.0.0`, PORT, and non-root? | The container must accept external traffic, honor configuration, and run with fewer privileges. See Dockerfile and `scripts/run.sh`. |
| Does EXPOSE publish a host port? | No. `docker -p`, Compose ports, or a Kubernetes Service establishes access. |
| What are requests versus limits? | Requests guide scheduling; limits constrain runtime usage. CPU can be throttled; memory overflow can cause OOM termination. |
| Why two probe types? | Readiness controls receiving Service traffic; liveness can restart a stuck container. A readiness failure alone does not restart it. |
| What do the Service's 80 and 8080 mean? | Clients use Service port 80; named target `http` resolves to container port 8080. Labels select Pods. |
| Why does a ConfigMap edit not update a running env var? | The container received an environment snapshot at start. A rollout is needed. |
| Where is app-secret? | Created separately in `m4`; the Deployment references its key. No Secret values are stored in Git or deployed by Argo. |
| Synced versus Healthy? | Synced means objects match Git; Healthy assesses resource health. Matching Git can still describe a broken app. |
| selfHeal versus prune? | selfHeal repairs cluster drift; prune removes previously managed objects removed from Git. Deleting a live Service tests selfHeal. |
| Why Git revert rather than rollout undo? | Argo reconciles to Git; revert changes desired state and preserves history. |
| Why a Terraform reference instead of a copied image ID? | `docker_image.app.image_id` both supplies the value and creates a dependency edge. |
| What does `~> 4.6` allow? | Versions at least 4.6 and below 5.0; `~> 4.6.0` would stop before 4.7. |
| Why commit the lock but not state? | The lock pins provider versions/checksums. State records real resource bindings and can contain sensitive values; cache is reproducible. |
| Does Terraform watch drift continuously? | No. Refresh during plan/apply compares actual resources with state and configuration. |
| What makes the Ansible playbook idempotent? | File/copy modules compare state; the handler runs only after notification. The second recap must have matched hosts and `changed=0`. |
| Why rate of a counter? | A raw counter accumulates since process start; rate estimates events per second and accounts for resets. |
| Why a histogram and the `le` label? | Buckets support percentile estimates across Pods. `histogram_quantile` needs bucket boundaries retained by `le`. An average hides the tail. |
| Why label by route? | Templates bound label cardinality; raw IDs/random URLs create many series. Unknown paths share `unmatched` in `metrics.py`. |
| Why scrape annotations on the Pod template? | Prometheus discovers Pods; they inherit template metadata. Annotation values must be strings. |
| Does up=1 prove the user service is healthy? | It proves one metrics scrape succeeded. Readiness, application behavior, and availability are separate evidence. |
| Why JSON request logs? | Stable fields allow filtering and correlation. The app prints method, route, status, and duration without needing to parse prose. |

## Rehearsal order

First prove the Docker-emulated app and local monitoring on the Mac. Then arrange the
compatible cluster, install Argo CD and monitoring, and time the complete chain. Rehearse
changes 2, 5, and 8 first, then the probe, ConfigMap, rollback, failing-test, and outage cases.
Predict each result aloud before touching anything. Finish every exercise with the baseline
recovered and the relevant evidence visible.

Bring the freeze SHA, green CI link, matching GHCR tag, working cluster context, dashboard,
and real red-run link to the exam. A documented recipe is preparation; a successful live
rehearsal is the remaining proof.
