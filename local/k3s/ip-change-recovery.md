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

Reset etcd membership to the current node name/IP (keeps all data). `/etc/rancher/k3s/config.yaml` sets `etcd-s3: true`, so pass `--etcd-s3=false` to skip S3 credential/snapshot lookup for this local reset:

```bash
sudo k3s server --cluster-reset --etcd-s3=false
# exits with: Managed etcd cluster membership has been reset...
```

Start normally:

```bash
sudo systemctl start k3s
```

## Agents (cube03, cube04)

On the current UniFi Express setup, fixed DHCP leases and UniFi local DNS resolve `cube01` (and the agents' search domain is `localdomain`); no extra netplan DNS file is needed. Confirm resolution and restart the agent:

```bash
getent hosts cube01
sudo systemctl restart k3s-agent
```

If UniFi DNS does not resolve `cube01`, add its current IP to `/etc/hosts` on both agents:

```bash
echo '<cube01-ip> cube01' | sudo tee -a /etc/hosts
```

### Fritz!Box-only workaround (not needed on current UniFi Express setup)

The Fritz!Box publishes names under `fritz.box`, but does not push the search domain. Persist it via netplan on a Fritz!Box network (cloud-init files are regenerated, so use a separate file):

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
```

If leaving a Fritz!Box network, remove this file (e.g. move it to `/root/60-k3s-dns.yaml.bak`) and reboot or reconfigure networking to clear the old search domain and IPv6 DNS state.

## Verify

```bash
sudo k3s kubectl get nodes -o wide
```

## Prevent it

Keep fixed DHCP leases for cube01 and the other nodes on the router (the current UniFi Express setup already has them). Embedded etcd requires a stable server IP.

If the subnet changes after moving routers, a stale DHCP lease can survive a simple renew; cleanly power off/reboot the nodes so they perform a fresh DHCP discover.
