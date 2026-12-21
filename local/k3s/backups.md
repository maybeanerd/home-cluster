# etcd snapshots to S3

Use the same S3 provider as Longhorn backups (`https://s3.crmbs.net`, path-style).
Get the bucket and region from Longhorn Settings → Backup Target (or
`kubectl -n longhorn-system get setting backup-target -o jsonpath='{.value}'`)
and reuse the credentials from `longhorn-system/crmbs-s3-backup-secret`.

k3s wants the endpoint without a scheme and path-style lookup to match Longhorn
(`VIRTUAL_HOSTED_STYLE: "false"`).

## Create/update Secret

```bash
kubectl -n kube-system create secret generic k3s-etcd-s3-config \
  --from-literal=etcd-s3-endpoint="s3.crmbs.net" \
  --from-literal=etcd-s3-access-key="<CRMBS_ACCESS_KEY>" \
  --from-literal=etcd-s3-secret-key="<CRMBS_SECRET_KEY>" \
  --from-literal=etcd-s3-bucket="<LONGHORN_BUCKET>" \
  --from-literal=etcd-s3-region="<LONGHORN_REGION>" \
  --from-literal=etcd-s3-folder="k3s-etcd-backups" \
  --from-literal=etcd-s3-bucket-lookup-type="path" \
  --dry-run=client -o yaml | kubectl apply -f -
```

## Configure k3s

`/etc/rancher/k3s/config.yaml`:

```yaml
etcd-s3: true
etcd-s3-config-secret: "k3s-etcd-s3-config"
etcd-snapshot-schedule-cron: "0 */12 * * *"
```

`etcd-s3: true` and `etcd-s3-config-secret` are the only `etcd-s3` options allowed
there (or in systemd flags); any other `etcd-s3-*` key makes k3s ignore the Secret.
If recovery left `etcd-s3: false` or `--etcd-s3=false`, change/remove it.

Restart k3s on every server node (`sudo systemctl restart k3s`) and verify:

```bash
sudo k3s etcd-snapshot save
kubectl -n kube-system get etcdsnapshotfile
```

The snapshot location should be `s3://...`. Snapshots land under `k3s-etcd-backups/`
in the Longhorn bucket.

Restoring from S3 cannot use the Secret (the API server is unavailable); pass
`--etcd-s3` and the endpoint/bucket/region/folder/credentials on the restore command.
For a local snapshot keep using `--etcd-s3=false` as in [k3s-init.md](k3s-init.md).
