{
  lib,
  pkgs,
  inheritSettings,
  ...
}:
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
    ${lib.concatMapStringsSep "\n" (lan: ''
      iifname "${iface}" ip saddr ${lan.cidr} tcp dport ${if lan.ssh then "{ 22, 443 }" else "443"} accept
    '') s.additionalLans}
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
          secretsFile = "/var/lib/homelab-wifi/psk.conf";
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
  # wpa_supplicant runs as its own user and the installer cannot know that group's id.
  # Its sandbox bind-mounts the PSK read-only, so fix ownership from a separate unit
  # that runs before every start: readable by root and wpa_supplicant only.
  systemd.services.homelab-wifi-secret = lib.mkIf (wifi != null) {
    description = "Make the Wi-Fi fallback PSK readable by wpa_supplicant only";
    before = [ "wpa_supplicant-wifi0.service" ];
    requiredBy = [ "wpa_supplicant-wifi0.service" ];
    serviceConfig.Type = "oneshot";
    path = [ pkgs.coreutils ];
    script = ''
      chown root:wpa_supplicant /var/lib/homelab-wifi /var/lib/homelab-wifi/psk.conf
      chmod 0750 /var/lib/homelab-wifi
      chmod 0640 /var/lib/homelab-wifi/psk.conf
    '';
  };
  # The console shows current addresses and refreshes when they change.
  services.getty.helpLine = lib.mkAfter ''

    Ethernet lan0: \4{lan0}${lib.optionalString (wifi != null) "   Wi-Fi fallback wifi0: \\4{wifi0}"}
    SSH: ssh ${
      if s.sshAdmin == null then s.admin else s.sshAdmin
    }@ADDRESS-ABOVE   Network report: log in, then run sudo netcheck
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
