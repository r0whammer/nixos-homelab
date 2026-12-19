{ lib, inheritSettings, ... }:
let
  s = inheritSettings;
  link = {
    matchConfig = {
      PermanentMACAddress = s.mac;
      Type = "ether";
    };
    linkConfig = {
      Name = "lan0";
      MACAddressPolicy = "none";
    };
  };
in
{
  networking = {
    hostName = s.hostname;
    useDHCP = lib.mkForce false;
    useNetworkd = true;
    wireless.enable = false;
    networkmanager.enable = false;
    nftables.enable = true;
    firewall = {
      enable = true;
      allowPing = false;
      extraInputRules = ''
        iifname "lan0" ip saddr ${s.trusted4} tcp dport { 22, 443 } accept
        ${lib.optionalString (
          s.trusted6 != null
        ) ''iifname "lan0" ip6 saddr ${s.trusted6} tcp dport { 22, 443 } accept''}
      '';
    };
  };
  services.resolved.enable = true;
  boot.initrd.systemd.network.links."10-home" = link;
  systemd.network = {
    enable = true;
    wait-online.enable = false;
    links."10-home" = link;
    networks."10-home" = {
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
      dhcpV4Config.ClientIdentifier = "mac";
    };
  };
}
