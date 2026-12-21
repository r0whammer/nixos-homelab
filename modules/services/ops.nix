{
  lib,
  pkgs,
  instances,
  inheritSettings,
  ...
}:
let
  people = builtins.filter (
    i: i.room == null && lib.elem i.name inheritSettings.serverOperators
  ) instances;
  primary = builtins.filter (i: i.name == inheritSettings.admin) people;
in
lib.mkIf (people != [ ]) {
  users.groups.hermes-ops.members = map (i: "hermes-${i.name}") people;
  systemd.tmpfiles.rules = lib.optional (
    primary != [ ]
  ) "d /var/lib/homelab/family-ha 0700 root root -";
  systemd.services = {
    "hermes-${inheritSettings.admin}" = lib.mkIf (primary != [ ]) {
      environment.HA_ENROLL_HOME = "/var/lib/hermes-${inheritSettings.admin}/.hermes";
    };
    # Deliberately no wantedBy: a fresh operator approval opens each window.
    hermes-enroll = lib.mkIf (primary != [ ]) {
      environment.ENROLL_UID = toString (builtins.head primary).agentUid;
      serviceConfig = {
        ExecStart = "${pkgs.python3}/bin/python3 -I -B ${./enroll.py}";
        Group = "hermes-${(builtins.head primary).name}";
        RuntimeDirectory = "hermes-enroll";
        RuntimeDirectoryMode = "0710";
        RuntimeMaxSec = "10min";
        Restart = "no";
        UMask = "0077";
        StandardOutput = "null";
        StandardError = "null";
        LimitCORE = 0;
        MemoryMax = "64M";
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        PrivateNetwork = true;
        RestrictAddressFamilies = [ "AF_UNIX" ];
        ProtectSystem = "strict";
        ReadWritePaths = [ "/var/lib/homelab/family-ha" ];
        InaccessiblePaths = [
          "-/etc/homelab"
          "-/var/lib/homelab/secrets"
          "-/etc/ssh"
        ];
        ProtectHome = true;
        PrivateTmp = true;
        PrivateDevices = true;
        ProtectProc = "invisible";
        RestrictNamespaces = true;
        RestrictSUIDSGID = true;
      };
    };
    hermes-ops = {
      wantedBy = [ "multi-user.target" ];
      environment = {
        OPS_USERS = builtins.toJSON (
          lib.listToAttrs (map (i: lib.nameValuePair (toString i.agentUid) i.name) people)
        );
      };
      serviceConfig = {
        Group = "hermes-ops";
        RuntimeDirectory = "hermes-ops";
        RuntimeDirectoryMode = "0750";
        ExecStart = "${pkgs.python3}/bin/python3 -I ${./ops.py}";
        UMask = "0077";
        Restart = "always";
        StandardOutput = "null";
        StandardError = "null";
        LimitCORE = 0;
        MemoryMax = "128M";
        RestrictAddressFamilies = [ "AF_UNIX" ];
        PrivateNetwork = true;
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateTmp = true;
      };
    };
  };
}
