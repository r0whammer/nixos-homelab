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
lib.mkIf (primary != [ ]) {
  systemd.tmpfiles.rules = [ "d /var/lib/homelab/family-ha 0700 root root -" ];
  systemd.services = {
    "hermes-${inheritSettings.admin}" = {
      environment.HA_ENROLL_HOME = "/var/lib/hermes-${inheritSettings.admin}/.hermes";
    };
    # Deliberately no wantedBy: a fresh operator approval opens each window.
    hermes-enroll = {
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
  };
}
