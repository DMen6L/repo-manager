# Monitor the actual Kubernetes Pods

This is a preparation recipe, not an installed stack or a completed live check. The local
Compose stack watches its own app container. Use this separate stack to show the assessed
Argo CD → Pods → dashboard chain. It reuses the committed Grafana dashboard.

The app's published image currently supports Intel (`linux/amd64`). Use an Intel/Linux
cluster for this recipe. Your Mac can control that cluster with `kubectl`; Docker emulation
on the Mac alone does not add ARM64 support to the image Kubernetes pulls. The repository's
workflows, image pin, and Argo Application are unchanged by this documentation branch.

Prerequisites: a working kubeconfig for the chosen cluster, Argo CD with the `repo-manager`
Application `Synced` and `Healthy`, and the app in namespace `m4`. Choose the context
explicitly; do not run these commands against an unrelated cluster. Stop the local Compose
monitoring stack first if it owns ports 9090 or 3000.

## Prepare the files

From the repository root, make a temporary directory; nothing here belongs in `k8s/`:

```bash
DEFENSE_WORK=$(mktemp -d /tmp/repo-manager-defense.XXXXXX)
```

Save the following as `$DEFENSE_WORK/prometheus.yml`:

```yaml
# This configuration runs inside Kubernetes and scrapes the actual app Pods.
global:
  scrape_interval: 5s
  scrape_timeout: 4s

scrape_configs:
  - job_name: app
    kubernetes_sd_configs:
      - role: pod
        namespaces:
          names: [m4]
    relabel_configs:
      - source_labels: [__meta_kubernetes_pod_label_app]
        action: keep
        regex: repo-manager
      - source_labels: [__meta_kubernetes_pod_phase]
        action: keep
        regex: Running
      - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_scrape]
        action: keep
        regex: "true"
      - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_path]
        target_label: __metrics_path__
      - source_labels: [__address__, __meta_kubernetes_pod_annotation_prometheus_io_port]
        regex: '([^:]+)(:[0-9]+)?;([0-9]+)'
        replacement: '$1:$3'
        target_label: __address__
      - source_labels: [__meta_kubernetes_namespace]
        target_label: namespace
      - source_labels: [__meta_kubernetes_pod_name]
        target_label: pod

  # Unlike Pod discovery, this target stays present when replicas becomes zero.
  # Dashboard queries filter job="app", avoiding duplicate metric counts.
  - job_name: app-service
    metrics_path: /metrics
    static_configs:
      - targets: ["repo-manager.m4.svc.cluster.local:80"]
```

Pod discovery uses the Pod template's annotations and attaches namespace/Pod labels. A
second, fixed Service target stays present when the app has zero replicas; this makes the
failure observable as `up{job="app-service"} == 0`. The existing dashboard filters
`job="app"`, so this extra target does not double-count dashboard traffic.

Save the following as `$DEFENSE_WORK/monitoring.yaml`:

```yaml
# Rehearsal monitoring only. Kept outside k8s/ so the app's Argo Application
# still manages exactly its Deployment, Service, and ConfigMap.
apiVersion: v1
kind: Namespace
metadata:
  name: observability
  labels:
    app.kubernetes.io/part-of: repo-manager-defense
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: defense-prometheus
  namespace: observability
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: defense-prometheus-discovery
  namespace: m4
rules:
  - apiGroups: [""]
    resources: [pods]
    verbs: [get, list, watch]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: defense-prometheus-discovery
  namespace: m4
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: defense-prometheus-discovery
subjects:
  - kind: ServiceAccount
    name: defense-prometheus
    namespace: observability
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: defense-prometheus
  namespace: observability
spec:
  replicas: 1
  selector:
    matchLabels:
      app: defense-prometheus
  template:
    metadata:
      labels:
        app: defense-prometheus
    spec:
      serviceAccountName: defense-prometheus
      securityContext:
        runAsNonRoot: true
        runAsUser: 65534
        fsGroup: 65534
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: prometheus
          image: prom/prometheus:v3.13.3
          args:
            - --config.file=/etc/prometheus/prometheus.yml
            - --storage.tsdb.path=/prometheus
            - --storage.tsdb.retention.time=2d
          ports:
            - name: http
              containerPort: 9090
          readinessProbe:
            httpGet:
              path: /-/ready
              port: http
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: [ALL]
          resources:
            requests:
              cpu: 50m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
          volumeMounts:
            - name: config
              mountPath: /etc/prometheus
              readOnly: true
            - name: data
              mountPath: /prometheus
      volumes:
        - name: config
          configMap:
            name: defense-prometheus
        - name: data
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: prometheus
  namespace: observability
spec:
  selector:
    app: defense-prometheus
  ports:
    - name: http
      port: 9090
      targetPort: http
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: defense-grafana
  namespace: observability
spec:
  replicas: 1
  selector:
    matchLabels:
      app: defense-grafana
  template:
    metadata:
      labels:
        app: defense-grafana
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 472
        fsGroup: 472
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: grafana
          image: grafana/grafana:13.2.3
          env:
            - name: GF_AUTH_ANONYMOUS_ENABLED
              value: "true"
            - name: GF_AUTH_ANONYMOUS_ORG_ROLE
              value: Viewer
            - name: GF_AUTH_DISABLE_LOGIN_FORM
              value: "true"
          ports:
            - name: http
              containerPort: 3000
          readinessProbe:
            httpGet:
              path: /api/health
              port: http
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: [ALL]
          resources:
            requests:
              cpu: 50m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
          volumeMounts:
            - name: datasources
              mountPath: /etc/grafana/provisioning/datasources
              readOnly: true
            - name: providers
              mountPath: /etc/grafana/provisioning/dashboards
              readOnly: true
            - name: dashboards
              mountPath: /etc/grafana/dashboards
              readOnly: true
            - name: data
              mountPath: /var/lib/grafana
      volumes:
        - name: datasources
          configMap:
            name: defense-grafana-datasources
        - name: providers
          configMap:
            name: defense-grafana-providers
        - name: dashboards
          configMap:
            name: defense-dashboards
        - name: data
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: grafana
  namespace: observability
spec:
  selector:
    app: defense-grafana
  ports:
    - name: http
      port: 3000
      targetPort: http
```

The Role permits only Pod discovery in `m4`. The app's GitOps directory continues to contain
exactly its ConfigMap, Deployment, and Service. Monitoring uses disposable `emptyDir` data;
recreating its Pods loses history, while the dashboard remains in Git. Grafana is anonymous
Viewer for this local rehearsal, accessed through a loopback port-forward.

## Install and check

Set `DEFENSE_CONTEXT` to the actual name from `kubectl config get-contexts`:

```bash
DEFENSE_CONTEXT=your-intel-cluster-context
kc() { kubectl --context "$DEFENSE_CONTEXT" "$@"; }
kc get nodes -o custom-columns=NAME:.metadata.name,ARCH:.status.nodeInfo.architecture
kc -n argocd get application repo-manager
kc -n m4 rollout status deployment/repo-manager --timeout=180s
kc -n m4 get service repo-manager

kc apply -f "$DEFENSE_WORK/monitoring.yaml"
kc -n observability create configmap defense-prometheus \
  --from-file=prometheus.yml="$DEFENSE_WORK/prometheus.yml" --dry-run=client -o yaml | kc apply -f -
kc -n observability create configmap defense-grafana-datasources \
  --from-file=datasources.yml=monitoring/grafana/provisioning/datasources/datasources.yml \
  --dry-run=client -o yaml | kc apply -f -
kc -n observability create configmap defense-grafana-providers \
  --from-file=dashboards.yml=monitoring/grafana/provisioning/dashboards/dashboards.yml \
  --dry-run=client -o yaml | kc apply -f -
kc -n observability create configmap defense-dashboards \
  --from-file=repo-manager.json=dashboards/repo-manager.json --dry-run=client -o yaml | kc apply -f -
kc -n observability rollout status deployment/defense-prometheus --timeout=300s
kc -n observability rollout status deployment/defense-grafana --timeout=300s
```

An initial `FailedMount` before the ConfigMaps exist should resolve once they are created.
Run each port-forward in its own terminal, with the same explicit context:

```bash
kubectl --context "$DEFENSE_CONTEXT" -n observability port-forward service/prometheus 9090:9090
kubectl --context "$DEFENSE_CONTEXT" -n observability port-forward service/grafana 3000:3000
kubectl --context "$DEFENSE_CONTEXT" -n m4 port-forward service/repo-manager 18080:80
```

Open <http://localhost:9090/targets>. The `app` targets must use actual Pod IPs on port 8080;
match them against `kc -n m4 get pods -l app=repo-manager -o wide`. Query
`up{job="app"}`; expect one healthy target per running app Pod.

Generate traffic through the Kubernetes Service, then open
<http://localhost:3000/d/repo-manager-red>:

```bash
for i in $(seq 1 100); do curl -fsS http://localhost:18080/healthz > /dev/null; done
curl -fsS http://localhost:9090/api/v1/targets
```

Use a recent dashboard time range. Allow at least two five-second scrapes for rate queries.
The 5xx panel can correctly stay at zero. `kubectl port-forward service/...` chooses one
backing Pod for that session; do not claim this traffic loop load-balances across all Pods.
If the chosen Pod is replaced during an exercise, restart that port-forward.

These instructions still need a live rehearsal on the chosen cluster. YAML parsing alone
does not prove image pulls, discovery permissions, or a working dashboard.

## Clean up

After the rehearsal, stop port-forwards with Ctrl-C and remove only the monitoring objects
created by this recipe:

```bash
kc delete -f "$DEFENSE_WORK/monitoring.yaml"
```

Use the dedicated `observability` namespace only for this recipe: the command deletes that
namespace and its monitoring ConfigMaps/data. It also removes the recipe's discovery Role
and RoleBinding in `m4`; it does not delete the app or its Secret. Keep the temporary files
until cleanup is complete. Never delete a shared namespace to clean up this exercise.
