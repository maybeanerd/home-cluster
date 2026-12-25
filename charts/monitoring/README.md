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
- Client ID: `DAMnG4brPu79tWiLkZIkkLYq7UH8A34PJuKMp8su`
- Client secret: copy it into `grafanaOAuth.clientSecret` in
  `values.yaml`; it is rendered as a native Kubernetes Secret named
  `grafana-oauth` in the release namespace.
- Redirect URI: `https://grafana.cluster.diluz.io/login/generic_oauth`
- Scopes: `openid profile email` (keep the `groups` claim enabled)
- Signing key: any certificate

Accounts are created in Grafana on first login. `authentik@diluz.io` becomes
Grafana admin; everyone else gets Viewer access. Local Grafana accounts and
password login are disabled, so SSO via Authentik is the only way to sign in.

## Dashboards

`defaultDashboardsEnabled` provides the node overview dashboards, including
`Node Exporter / Nodes`, `Node Exporter / USE Method / Node` and
`Kubernetes / Compute Resources / Nodes Overview` (CPU, memory, disk, network
and load per node). Additional dashboards can be added as ConfigMaps labelled
`grafana_dashboard: "1"` in any namespace.

Two CrowdSec dashboards are provisioned by
`templates/grafana-dashboard-crowdsec.yaml`:

- `CrowdSec Monitoring (Community)` (`dashboards/crowdsec-monitoring-24049.json`)
  is adapted from [grafana.com dashboard 24049](https://grafana.com/grafana/dashboards/24049/)
  with the Loki log panels removed.
- `CrowdSec / LAPI` (`dashboards/crowdsec-lapi.json`) is the custom dashboard
  from [7crmbs2/home-cluster](https://github.com/7crmbs2/home-cluster), showing
  per-IP alerts, targeted hosts, geo/ASN and user agents from the exporter in
  `charts/crowdsec`.
