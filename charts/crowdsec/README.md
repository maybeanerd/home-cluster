# crowdsec

Runs the CrowdSec security engine (LAPI, log agent, and AppSec WAF) for the
Traefik ingress.

The Traefik bouncer key is configured in two places and must match:

- `env.lapi.BOUNCER_KEY_traefik` in `charts/crowdsec/values.yaml`
- `crowdsecLapiKey` in the `crowdsec-bouncer` middleware in `charts/traefik/values.yaml`

To verify the WAF after deploying, a request to `/.env` should return `403`:

```sh
curl -i https://<your-ingress-host>/.env
```
