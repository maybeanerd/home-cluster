https://www.home-assistant.io/integrations/http/#reverse-proxies

to get it to run, adjust the configuration.yaml in the config PVC to include

http:
  use_x_forwarded_for: true
  trusted_proxies:
    - 10.42.0.0/16 # The IP address of the proxy server
    - 192.168.0.0/16 # IP address of local network

## Matter

Settings > Devices & Services > Add Integration > Matter, deselect the add-on
checkbox, then use `ws://127.0.0.1:5580/ws`. The dashboard is reachable from
the node only, port 5580.

Home Assistant documents Home Assistant OS with the Matter app as the only
supported setup, a container-based Matter server is at your own risk:
https://www.home-assistant.io/integrations/matter/#supported-installation-types

The WebSocket API has no authentication, so it listens on localhost: the Matter
pod is pinned to the node Home Assistant runs on, and Home Assistant prefers
the node the Matter pod is on.

The server runs with host networking (mDNS, IPv6 multicast) and needs an
IPv6-enabled node. Matter runs as an `app-template` subchart, see `matter:` in
values.yaml.

## USB dongles

On cube04, disable ModemManager so it does not probe/reset the dongles:

```bash
sudo systemctl disable --now ModemManager
sudo systemctl mask ModemManager
```

Also confirm `/dev/net/tun` exists (else `sudo modprobe tun` and persist in
`/etc/modules-load.d/tun.conf`).

## Thread

OTBR owns the MG24 RCP; the Matter server and HA's Thread integration use OTBR's
border routing rather than talking to the dongle directly.

The node also needs IPv6 forwarding and router advertisements on `eth0`:

```bash
sudo tee /etc/sysctl.d/60-otbr.conf >/dev/null <<'EOF'
net.ipv6.conf.all.forwarding=1
net.ipv6.conf.default.forwarding=1
net.ipv6.conf.eth0.accept_ra=2
net.ipv6.conf.eth0.accept_ra_rt_info_max_plen=64
EOF
sudo sysctl --system
```

OTBR's REST API listens on localhost:8081 for Home Assistant on the same node.
If auto-discovery does not add the integration, choose Settings > Devices &
Services > Add Integration > OpenThread Border Router and use
`http://localhost:8081`. OTBR runs as an `app-template` subchart, see `otbr:`
in values.yaml.

Verify OTBR from cube04:

```bash
curl -s http://127.0.0.1:8081/node/state
ip -br link show wpan0
```
