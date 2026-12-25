# crowdsec

Runs the CrowdSec security engine (LAPI, log agent, and AppSec WAF) for the
Traefik ingress.

The Traefik bouncer key is configured in two places and must match:

- `env.lapi.BOUNCER_KEY_traefik` in `charts/crowdsec/values.yaml`
- `crowdsecBouncerKey` in `charts/traefik/values.yaml`

The Traefik key is rendered into the `crowdsec-bouncer-key` Secret and read by
the plugin via `crowdsecLapiKeyFile`. Set `crowdsecBouncerKey` to `""` to skip
creating that Secret and provide it yourself.

To verify the WAF after deploying, a request to `/.env` should return `403`:

```sh
curl -i https://<your-ingress-host>/.env
```

## Metrics

The LAPI, agent and AppSec components expose Prometheus metrics on port 6060.
Their `ServiceMonitor`s are enabled here and picked up by the Prometheus
instance in `charts/monitoring`. Metrics listen on `0.0.0.0` via the
`config.yaml.local` overrides in `values.yaml`.

`files/crowdsec_metrics_exporter.py` also exposes per-IP alerts, requests,
decisions, target hosts, geo/ASN and user-agent metrics by reading the LAPI
SQLite database read-only from the `crowdsec-db-pvc` volume. The exporter pod
is scheduled onto the LAPI pod's node so it can share the ReadWriteOnce volume.

## CrowdSec Console

The CrowdSec Console (`https://app.crowdsec.net`) is the hosted web UI for
alerts, decisions and AppSec blocks.

1. Create a free account and copy the enrollment key.
2. Set `env.lapi.ENROLL_KEY` (in values or an Argo CD override).
3. Sync the chart, then accept the engine in the Console.
4. Restart the LAPI so it syncs its metadata:
   `kubectl -n crowdsec rollout restart deploy/crowdsec-lapi`
5. Verify the link:
   `kubectl -n crowdsec exec deploy/crowdsec-lapi -- cscli console status`
