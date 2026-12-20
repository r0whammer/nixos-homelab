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
    sockets.hermes-ops = {
      wantedBy = [ "sockets.target" ];
      socketConfig = {
        ListenStream = "/run/hermes-ops-review.sock";
        SocketUser = "caddy";
        SocketMode = "0600";
      };
    };
    services.hermes-ops = {
      requires = [ "hermes-ops.socket" ];
      after = [ "hermes-ops.socket" ];
      wantedBy = [ "multi-user.target" ];
      environment = {
        OPS_USERS = builtins.toJSON (
          lib.listToAttrs (map (i: lib.nameValuePair (toString i.agentUid) i.name) people)
        );
        OPS_APPROVERS = builtins.toJSON (
          lib.listToAttrs (map (i: lib.nameValuePair i.name i.domain) people)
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
