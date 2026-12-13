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
