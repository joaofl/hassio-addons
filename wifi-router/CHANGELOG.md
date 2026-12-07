# Changelog

## [1.0.0] First release

Replaces the Hassio Hotspot and Linux Router apps, with an engine of its own
(hostapd, dnsmasq and iptables, driven by a Python service).

- A page in Home Assistant listing the connected and known devices: address,
  signal, connection time, traffic. Rename a device, reserve its address, set its
  internet access, disconnect, block or forget it (#9).
- Home Assistant entities through MQTT: connected devices, access point state,
  and optional device trackers (#9).
- Bridge mode: the devices join the LAN, with no double NAT (#41).
- Home Assistant and its apps (e.g. the MQTT broker) are always reachable from
  the devices, whatever the internet and LAN settings (#31, #39, #40).
- Internet access works next to Docker's firewall rules, and the app's rules are
  removed when it stops (#13).
- Starts when Wi-Fi is blocked by rfkill (#32).
- Refuses a network that overlaps the LAN, which made the host unreachable (#22).
- Addresses are validated, with clear messages (#29).
