# Recover k3s after server IP change

Embedded etcd stores each member's peer URL, so a new server IP breaks startup with:

```
Failed to test data store connection: this server is a not a member of the etcd cluster.
Found  [cube01-xxxx=https://OLD_IP:2380],
expect: cube01-xxxx=https://NEW_IP:2380
```

`force-new-cluster=true` must **not** be a permanent systemd arg — it is a one-shot recovery flag.

## Server (cube01)

```bash
ip -4 -br addr   # confirm the current IP

# remove --etcd-arg force-new-cluster=true and any hardcoded --node-ip
# (--node-ip takes IPs, not hostnames; omit it to auto-detect)
sudo env TERM=xterm-256color nano /etc/systemd/system/k3s.service
sudo systemctl daemon-reload
```

Stop k3s and back up the datastore:

```bash
sudo systemctl stop k3s
sudo cp -a /var/lib/rancher/k3s/server/db /root/k3s-db-backup-$(date +%F-%H%M)
```

Reset etcd membership to the current node name/IP (keeps all data):

```bash
sudo k3s server --cluster-reset
# exits with: Managed etcd cluster membership has been reset...
```

Start normally:

```bash
sudo systemctl start k3s
```

## Agents (cube03, cube04)

The Fritz!Box publishes names under `fritz.box`, but does not push the search domain.
Persist it via netplan (cloud-init files are regenerated, so use a separate file):

```bash
sudo tee /etc/netplan/60-k3s-dns.yaml >/dev/null <<'EOF'
network:
  version: 2
  ethernets:
    zz-all-eth:
      dhcp4: true
      match:
        name: eth*
      optional: true
      nameservers:
        search: [fritz.box]
EOF
sudo chmod 600 /etc/netplan/60-k3s-dns.yaml
sudo netplan apply
getent hosts cube01
```

Router-independent alternative:

```bash
echo '192.168.178.30 cube01' | sudo tee -a /etc/hosts
```

Restart the agent:

```bash
sudo systemctl restart k3s-agent
```

## Verify

```bash
sudo k3s kubectl get nodes -o wide
```

## Prevent it

Reserve a static IP for cube01 (and the other nodes) on the router. Embedded etcd requires a stable server IP.
