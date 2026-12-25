# monitoring

Runs [kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack):
Prometheus, Grafana, node-exporter, kube-state-metrics and the Prometheus Operator.

## URLs

- Grafana: https://grafana.cluster.diluz.io

Prometheus is only reachable inside the cluster; Grafana queries it directly.
For debugging scrape targets or PromQL, port-forward it:

```sh
kubectl port-forward svc/monitoring-kube-prometheus-prometheus 9090:9090
```

## Authentik SSO

Grafana uses Authentik as a generic OAuth/OIDC provider. Create an application
and OIDC provider in Authentik:

- Application name: `Grafana`, slug: `grafana`
- Provider: OAuth2/OpenID Connect
- Client ID: `grafana`
- Client secret: store it in the `external-secrets` namespace as
  `client-secret` in the `grafana-oauth-credentials` Secret, which the chart
  syncs into a `grafana-oauth` Secret via the `atcr` ClusterSecretStore:

  ```sh
  kubectl create secret generic grafana-oauth-credentials \
    -n external-secrets --from-literal=client-secret=<value>
  ```
- Redirect URI: `https://grafana.cluster.diluz.io/login/generic_oauth`
- Scopes: `openid profile email` (keep the `groups` claim enabled)
- Signing key: any certificate

Accounts are created in Grafana on first login. Members of the Authentik
`authentik Admins` group become Grafana admins; everyone else gets Viewer
access. Local Grafana accounts and password login are disabled, so SSO via
Authentik is the only way to sign in.

## Dashboards

`defaultDashboardsEnabled` provides the node overview dashboards, including
`Node Exporter / Nodes`, `Node Exporter / USE Method / Node` and
`Kubernetes / Compute Resources / Nodes Overview` (CPU, memory, disk, network
and load per node). Additional dashboards can be added as ConfigMaps labelled
`grafana_dashboard: "1"` in any namespace.
