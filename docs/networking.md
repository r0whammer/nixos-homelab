# Wired LAN and HTTPS

The selected PCI Ethernet device matches its permanent MAC, gets the name `lan0` and uses networkd with DHCPv4 by default. It can come up after boot. IPv6 router advertisements are enabled. No generic match for virtual interfaces is configured.

If you chose the Wi-Fi fallback during install, the Wi-Fi adapter is matched by its permanent MAC, renamed `wifi0` and joins the ISO's saved network with wpa_supplicant. Both links stay up, and Ethernet uses route metric 100 against 600 for Wi-Fi, so traffic moves to Wi-Fi only when the wired link has no route. The SSID and adapter MAC are in `/etc/homelab/machine.json`. The password is in `/var/lib/homelab-wifi/psk.conf`, owned by root and readable only by the `wpa_supplicant` group (0640 in a 0750 directory, reapplied by homelab-wifi-secret.service before each Wi-Fi start) as `psk_fallback=...`. Only WPA2/WPA3 personal networks are supported. To change it, edit that file and run `sudo systemctl restart wpa_supplicant-wifi0`. Reserve a UniFi address for the Wi-Fi MAC as well if you want a stable fallback address.

The console login screen shows the current `lan0` and `wifi0` addresses and refreshes when they change. No network-online wait is required. A replaced NIC needs an updated MAC. No port forwards, UPnP, cloud tunnel or mDNS are needed.

| Direction | Port | Policy |
|---|---|---|
| Inbound TCP | 22 | Admin SSH on lan0, and wifi0 when configured, from entered LAN CIDRs |
| Inbound TCP | 443 | Caddy HTTPS, same restriction |
| Loopback TCP | 18001–18099 | Hermes API with per-instance bearer key |
| Loopback TCP | 19001–19099 | Authenticated Hermes Webapp |
| Loopback TCP | 11434 | Optional CPU Ollama, disabled by default |
| Outbound | DNS, DHCP, time, HTTPS | Host operation, updates and provider traffic |

The NixOS firewall also handles established connections and necessary control traffic such as ICMPv6. New application connections over IPv6 require an explicit trusted prefix. Do not include guest networks or enable NAT between guests and the trusted subnet. Devices on a shared subnet cannot be distinguished by VLAN after routing or source NAT. Use UniFi inter-VLAN rules as a second boundary. For a future routed UniFi VPN, add a separately reviewed source CIDR on the actual receiving interface and test from both VPN and guest Wi-Fi.

## Additional routed VLANs

Keep `trusted4` for the primary management subnet. In `/etc/homelab/machine.json` add a top-level field such as `"additionalLans": [{"cidr":"192.168.50.0/24","ssh":false}]`. Each entry allows HTTPS on both configured interfaces. Set `ssh` to true only for an administrative network. Use non-overlapping RFC1918 networks. Omit the list or set it to an empty array to remove additional access.

Run `sudo bash /etc/nixos/scripts/deploy.sh --local` from the primary network. Verify a new SSH connection before confirming. UniFi must route the source network to the server, permit TCP 443 and optionally TCP 22, and provide local DNS on each VLAN. Check with `nslookup hermes.home.arpa` and `curl -I https://hermes.home.arpa/login`. Ping is disabled by design. Check Android Private DNS, VPNs and browser secure DNS if a phone reports ERR_NAME_NOT_RESOLVED while the gateway answers correctly.

## UniFi

1. In Network → Clients find the recorded wired MAC. Open its settings, enable Fixed IP, select an unused address in the intended network, save, then renew with `sudo networkctl renew lan0` or reboot. Skip the reservation if using a conflict-free static address.
2. In Network settings find DNS Records (Policy Engine → DNS on some versions). Create a Host (A) record for `hermes.home.arpa` pointing at that address. Repeat for each member hostname. See [Ubiquiti local DNS](https://help.ui.com/hc/en-us/articles/15179064940439-UniFi-DNS-Records-and-Local-Hostnames).
3. Distribute the local resolver through DHCP. Verify `nslookup hermes.home.arpa`. Check private DNS or browser DNS-over-HTTPS overrides if the result differs between clients.

## Before DNS

Temporarily map `SERVER_IP hermes.home.arpa` in the client hosts file. Use HTTPS after trusting the CA. Remove the entry when DNS works.

## Trust only the public root

From a POSIX terminal with verified SSH, export the certificate and compare the remote and local SHA256 fingerprints. On Windows use WSL or Git Bash to avoid output encoding changes.

```bash
ssh admin@SERVER_IP 'sudo cat /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt' > hermes-root.crt
ssh admin@SERVER_IP 'sudo openssl x509 -in /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt -noout -fingerprint -sha256'
openssl x509 -in hermes-root.crt -noout -fingerprint -sha256
curl --cacert hermes-root.crt --resolve hermes.home.arpa:443:SERVER_IP https://hermes.home.arpa/health
```

Transfer **only** `hermes-root.crt` over a trusted channel. Installing a CA grants trust for certificates it issues across sites. Remove it if the server is compromised. Never send `root.key`, the Caddy directory or a backup to client devices.

- Windows current user, in PowerShell run `certutil.exe -user -addstore Root .\hermes-root.crt` ([Microsoft](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil)).
- [Android](https://support.google.com/pixelphone/answer/2844832) → Security & privacy → More security settings → Encryption & credentials → Install a certificate → CA certificate. Select the verified file. Some apps ignore user roots.
- [iOS/iPadOS](https://support.apple.com/102390) → open the file, install the downloaded profile under Settings → General → VPN & Device Management. Then enable full trust in General → About → Certificate Trust Settings.
- Debian/Ubuntu Linux run `sudo install -m644 hermes-root.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates`. On NixOS set `security.pki.certificateFiles = [ ./hermes-root.crt ];` and rebuild the client. Browser-specific trust stores may need a separate import under Authorities.

Restart browsers and verify the exact member URL and its certificate.

## More sites on this server

Each service gets its own name, and every name points at the server. In UniFi create one Host (A) record such as `server.home.arpa` for the server's reserved address and a CNAME per service pointing at it (or more A records if CNAME is unavailable).

To serve a static page from this repository, put it at `modules/services/pages/NAME/index.html` and add `"pages": { "NAME": { "domain": "NAME.home.arpa" } }` to `/etc/homelab/machine.json`, then deploy. `ha.home.arpa` uses this for a placeholder until Home Assistant moves to this server.

To publish a LAN service through Caddy, add it to `/etc/homelab/machine.json` and deploy with `sudo bash /etc/nixos/scripts/deploy.sh`:

```json
"proxies": { "ha": { "domain": "ha.home.arpa", "upstream": "http://192.168.3.76:8123" } }
```

The name must be unused and under `home.arpa`. The upstream must be a private IPv4 address and port. Caddy terminates HTTPS with the same internal CA, so devices that already trust it need nothing new. Home Assistant also rejects proxied requests until its `configuration.yaml` trusts this server:

```yaml
http:
  use_x_forwarded_for: true
  trusted_proxies:
    - 192.168.3.184
```
