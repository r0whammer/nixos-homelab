{
  lib,
  pkgs,
  instances,
  ...
}:
let
  approved = [
    "trent"
    "jt"
    "jenny"
    "basement"
    "kitchen"
    "masterbedroom"
  ];
  members = lib.filter (i: lib.elem i.name approved) instances;
  ids = lib.listToAttrs (map (i: lib.nameValuePair (toString i.agentUid) i.name) members);
in
lib.mkIf (members != [ ]) {
  systemd.sockets.family-ha = {
    wantedBy = [ "sockets.target" ];
    socketConfig = {
      ListenStream = "/run/family-ha.sock";
      SocketGroup = "household";
      SocketMode = "0660";
      Accept = true;
      MaxConnections = 8;
      RemoveOnStop = true;
    };
  };
  systemd.services =
    lib.listToAttrs (
      map (
        i:
        lib.nameValuePair "hermes-${i.name}" {
          environment.FAMILY_DEVICES = "1";
        }
      ) members
    )
    // {
      "family-ha@" = {
        environment.MEMBERS = builtins.toJSON ids;
        serviceConfig = {
          ExecStart = "${pkgs.python3}/bin/python3 -I -B ${./bridge.py}";
          StandardInput = "socket";
          StandardOutput = "null";
          StandardError = "null";
          DynamicUser = true;
          User = "family-ha";
          LoadCredential = [
            "ha-access:/var/lib/homelab/family-ha/access"
            "devices:/etc/homelab/family-ha-devices.json"
            "ca.crt:/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt"
          ];
          IPAddressDeny = "any";
          IPAddressAllow = [ "127.0.0.1/32" ];
          RestrictAddressFamilies = [
            "AF_UNIX"
            "AF_INET"
          ];
          ProtectSystem = "strict";
          PrivateDevices = true;
          ProtectHome = true;
          PrivateTmp = true;
          NoNewPrivileges = true;
          CapabilityBoundingSet = "";
          RuntimeMaxSec = 16;
          MemoryMax = "96M";
          LimitCORE = 0;
          UMask = "0077";
        };
      };
    };
}
