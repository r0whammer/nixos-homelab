{
  pkgs,
  lib,
  instances,
  inheritSettings,
  ...
}:
let
  local = inheritSettings.localHomeAssistant;
  access = builtins.toJSON (
    lib.listToAttrs (
      map (
        i:
        lib.nameValuePair i.name {
          inherit (i) login domain;
          room = i.room != null;
          approve = i.room == null && lib.elem i.name inheritSettings.approvers;
        }
      ) instances
    )
  );
in
{
  environment.systemPackages = [
    (pkgs.writeShellScriptBin "household" ''
      set -euo pipefail
      exec ${pkgs.python3}/bin/python3 -I ${../../scripts/household.py} "$@"
    '')
  ];
  users.groups.household = { };
  users.users.household = {
    isSystemUser = true;
    group = "household";
  };
  systemd = {
    sockets.household-review = {
      wantedBy = [ "sockets.target" ];
      socketConfig = {
        ListenStream = "/run/household-review.sock";
        SocketUser = "caddy";
        SocketMode = "0600";
      };
    };
    services.household-review = {
      requires = [ "household.service" ];
      after = [ "household.service" ];
      environment.ACCESS = access;
      serviceConfig = {
        User = "household";
        Group = "household";
        ExecStart = "${pkgs.python3}/bin/python3 -B ${
          pkgs.runCommand "review" { } ''
            mkdir "$out"
            cp ${./ledger.py} "$out/ledger.py"
            cp ${./review.py} "$out/review.py"
          ''
        }/review.py";
        StateDirectory = "household";
        StateDirectoryMode = "0700";
        PrivateNetwork = true;
        RestrictAddressFamilies = [ "AF_UNIX" ];
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateTmp = true;
        NoNewPrivileges = true;
        UMask = "0077";
        MemoryMax = "128M";
        LimitCORE = 0;
      };
    };
    services.household = {
      wantedBy = [ "multi-user.target" ];
      environment.ACCESS = access;
      environment.MEMBERS = builtins.toJSON (
        lib.listToAttrs (map (i: lib.nameValuePair (toString i.agentUid) i.name) instances)
      );
      serviceConfig = {
        User = "household";
        Group = "household";
        ExecStart = "${pkgs.python3}/bin/python3 -I ${./ledger.py}";
        Restart = "always";
        RestartSec = 2;
        RuntimeDirectory = "household";
        RuntimeDirectoryMode = "0750";
        StateDirectory = "household";
        StateDirectoryMode = "0700";
        UMask = "0077";
        RestrictAddressFamilies = [ "AF_UNIX" ] ++ lib.optional local "AF_INET";
        PrivateNetwork = !local;
        LoadCredential = lib.optional local "ha-token:/var/lib/homelab/ha-token";
        IPAddressDeny = "any";
        IPAddressAllow = lib.optional local "127.0.0.1/32";
        PrivateDevices = true;
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateTmp = true;
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        MemoryMax = "128M";
        LimitCORE = 0;
      };
    };
  };
}
