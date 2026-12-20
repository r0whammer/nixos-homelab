{ lib, inheritSettings, ... }:
let
  s = inheritSettings;
  inherit (s) wifi;
  # Ethernet always wins. Wi-Fi stays associated with a worse metric so it carries
  # traffic only when the wired link has no route.
  wiredMetric = 100;
  wifiMetric = 600;
  rename = name: mac: type: {
    matchConfig = {
      PermanentMACAddress = mac;
      Type = type;
    };
    linkConfig = {
      Name = name;
      MACAddressPolicy = "none";
    };
  };
  link = rename "lan0" s.mac "ether";
  admitted = iface: ''
    iifname "${iface}" ip saddr ${s.trusted4} tcp dport { 22, 443 } accept
    ${lib.optionalString (
      s.trusted6 != null
    ) ''iifname "${iface}" ip6 saddr ${s.trusted6} tcp dport { 22, 443 } accept''}
  '';
in
{
  networking = {
    hostName = s.hostname;
    useDHCP = lib.mkForce false;
    useNetworkd = true;
    networkmanager.enable = false;
    nftables.enable = true;
    firewall = {
      enable = true;
      allowPing = false;
      extraInputRules = admitted "lan0" + lib.optionalString (wifi != null) (admitted "wifi0");
    };
    wireless =
      if wifi == null then
        { enable = false; }
      else
        {
          enable = true;
          interfaces = [ "wifi0" ];
          # Root-only runtime file written by the installer, never in the Nix store.
          secretsFile = "/var/lib/homelab/wifi.conf";
          networks.fallback = {
            inherit (wifi) ssid;
            pskRaw = "ext:psk_fallback";
            authProtocols = [
              "WPA-PSK"
              "SAE"
            ];
          };
        };
  };
  services.resolved.enable = true;
  # The console shows current addresses and refreshes when they change.
  services.getty.helpLine = lib.mkAfter ''

    Ethernet lan0: \4{lan0}${lib.optionalString (wifi != null) "   Wi-Fi fallback wifi0: \\4{wifi0}"}
    SSH: ssh ${s.admin}@ADDRESS-ABOVE   Network report: log in, then run sudo netcheck
  '';
  boot.initrd.systemd.network.links."10-home" = link;
  systemd.network = {
    enable = true;
    wait-online.enable = false;
    links = {
      "10-home" = link;
    }
    // lib.optionalAttrs (wifi != null) { "11-wifi" = rename "wifi0" wifi.mac "wlan"; };
    networks = {
      "10-home" = {
        matchConfig = {
          Name = "lan0";
          PermanentMACAddress = s.mac;
        };
        linkConfig.RequiredForOnline = false;
        networkConfig = {
          IPv6AcceptRA = true;
        }
        // (
          if s.static == null then
            {
              DHCP = "ipv4";
            }
          else
            {
              Address = s.static.address;
              Gateway = s.static.gateway;
              DNS = s.static.dns;
            }
        );
        dhcpV4Config = {
          ClientIdentifier = "mac";
          RouteMetric = wiredMetric;
        };
        ipv6AcceptRAConfig.RouteMetric = wiredMetric;
      };
    }
    // lib.optionalAttrs (wifi != null) {
      "11-wifi" = {
        matchConfig = {
          Name = "wifi0";
          PermanentMACAddress = wifi.mac;
        };
        linkConfig.RequiredForOnline = false;
        networkConfig = {
          DHCP = "ipv4";
          IPv6AcceptRA = true;
        };
        dhcpV4Config = {
          ClientIdentifier = "mac";
          RouteMetric = wifiMetric;
        };
        ipv6AcceptRAConfig.RouteMetric = wifiMetric;
      };
    };
  };
}
