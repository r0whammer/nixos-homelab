{
  lib,
  instances,
  inheritSettings,
  ...
}:
let
  s = inheritSettings;
  rules = i: ''
    ${lib.optionalString (i.room != null && s.roomLans != [ ] && s.roomWebPorts != [ ])
      "meta skuid ${toString i.agentUid} fib daddr type != local ip daddr { ${lib.concatStringsSep ", " s.roomLans} } tcp dport { ${
        lib.concatMapStringsSep ", " toString s.roomWebPorts
      } } accept"
    }
    ${lib.optionalString (
      i.room == null && s.developmentNetwork
    ) "meta skuid ${toString (i.agentUid + 2000)} jump development"}
    meta skuid ${toString i.agentUid} jump provider
  '';
in
{
  networking.nftables.tables.family = {
    family = "inet";
    content = ''
      chain development {
        ip daddr 127.0.0.53 meta l4proto { udp, tcp } th dport 53 accept
        fib daddr type local reject
        ip daddr { 0.0.0.0/8, 127.0.0.0/8, 169.254.0.0/16, 224.0.0.0/3 } reject
        meta nfproto ipv4 meta l4proto { tcp, udp } accept
        reject
      }
      chain provider {
        ip daddr 127.0.0.53 meta l4proto { udp, tcp } th dport 53 accept
        ${lib.optionalString s.localInference "ip daddr 127.0.0.1 tcp dport 11434 accept"}
        ${lib.optionalString (
          s.inferenceServer != null
        ) "ip daddr ${s.inferenceServer.address} tcp dport ${toString s.inferenceServer.port} accept"}
        fib daddr type local reject
        ip daddr ${s.trusted4} reject
        ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/3 } reject
        meta nfproto ipv4 tcp dport 443 accept
        reject
      }
      chain output {
        type filter hook output priority filter; policy accept;
        ct direction reply accept
        ${lib.concatMapStringsSep "\n" rules instances}
      }
    '';
  };
}
