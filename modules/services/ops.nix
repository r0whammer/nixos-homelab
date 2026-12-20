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
in
lib.mkIf (people != [ ]) {
  users.groups.hermes-ops.members = map (i: "hermes-${i.name}") people;
  systemd = {
    services.hermes-ops = {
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
