{
  lib,
  pkgs,
  inheritSettings,
  agent,
  ...
}:
let
  s = inheritSettings;
  # The gateway starts policy.py in isolated mode, so its classification file must sit beside it.
  policy = pkgs.runCommand "hermes-chat-policy" { } ''
    mkdir -p "$out"
    cp ${./policy.py} "$out/policy.py"
    cp ${./gateway_policy.py} "$out/gateway_policy.py"
    cp ${./profile_lock.py} "$out/profile_lock.py"
  '';
  launcherFiles = pkgs.runCommand "hermes-launcher" { } ''
    mkdir -p "$out"
    cp ${./launch.py} "$out/launch.py"
    cp ${./profile_lock.py} "$out/profile_lock.py"
  '';
  instances = lib.mapAttrsToList (name: slot: {
    inherit name;
    room = s.rooms.${name} or null;
    login = if name == s.admin && s.primaryLogin != null then s.primaryLogin else name;
    domain =
      if name != s.admin then
        "${name}.${s.domain}"
      else if s.primaryLogin == null then
        s.domain
      else
        "${s.primaryLogin}.${s.domain}";
    api = toString (18000 + slot);
    web = toString (19000 + slot);
    agentUid = 21000 + slot;
  }) s.members;
  service = unit: credentials: {
    wantedBy = [ "multi-user.target" ];
    after = [
      "network.target"
      "nftables.service"
    ];
    requires = [ "nftables.service" ];
    startLimitIntervalSec = 0;
    environment.HOME = "/var/lib/${unit}";
    serviceConfig = {
      User = unit;
      Group = unit;
      StateDirectory = unit;
      StateDirectoryMode = "0700";
      WorkingDirectory = "/var/lib/${unit}";
      LoadCredential = credentials;
      Restart = "always";
      RestartSec = 10;
      UMask = "0077";
      PrivateTmp = true;
      PrivateDevices = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectKernelLogs = true;
      ProtectControlGroups = true;
      ProtectProc = "invisible";
      NoNewPrivileges = true;
      CapabilityBoundingSet = "";
      RestrictNamespaces = true;
      RestrictSUIDSGID = true;
      RestrictAddressFamilies = [
        "AF_INET"
        "AF_UNIX"
      ];
      InaccessiblePaths = [
        "-/etc/homelab"
        "-/var/lib/homelab"
        "-/etc/ssh"
        "-/run/dbus"
        "-/run/nix"
      ];
      MemoryMax = "4G";
      CPUQuota = "200%";
      TasksMax = 384;
      LimitCORE = 0;
      # Third-party tracebacks can contain request headers. Keep lifecycle logs only.
      StandardOutput = "null";
      StandardError = "null";
    };
  };
  identity = unit: uid: {
    users.users.${unit} = {
      isSystemUser = true;
      group = unit;
      inherit uid;
      home = "/var/lib/${unit}";
    };
    users.groups.${unit}.gid = uid;
  };
  member =
    i:
    let
      a = "hermes-${i.name}";
      secrets = "/var/lib/homelab/secrets/${i.name}";
      key = "api:${secrets}/api";
      launcher = "${
        pkgs.python3.withPackages (ps: [ ps.pyyaml ])
      }/bin/python3 ${launcherFiles}/launch.py";
    in
    lib.mkMerge [
      (identity a i.agentUid)
      (lib.mkIf (i.room == null) (
        import ./workspace.nix {
          inherit pkgs i lib;
          network = s.developmentNetwork;
          operator = lib.elem i.name s.serverOperators;
        }
      ))
      { users.users.${a}.extraGroups = [ "household" ]; }
      {
        systemd.services.${a} =
          lib.recursiveUpdate
            (service a [
              key
              "owner:${secrets}/owner"
              "signing:${secrets}/signing"
              "provider:${secrets}/provider"
            ])
            {
              environment = {
                HERMES_HOME = "/var/lib/${a}/.hermes";
                # Personal accounts save model, provider, skill, plugin and MCP settings.
                # Room accounts stay package-managed so a shared iPad cannot change them.
                HERMES_MANAGED = if i.room == null then "false" else "nixos";
                MEMBER = i.login;
                HOUSE_ZONE = s.timezone;
                HOUSE_ROOMS = lib.concatStringsSep ", " (lib.attrValues s.rooms);
                HOUSE_GPU = if s.pascalInference && s.localInference then "1" else "";
                WORK_SOCKET = if i.room == null then "/run/work-${i.name}.sock" else "";
                ROOM = if i.room == null then "" else i.room;
                ROOM_MODEL = if s.localInference then s.roomModel else "";
                ROOM_CONTEXT = toString s.roomContext;
                WEB_DOMAIN = i.domain;
                WEB_PORT = i.web;
                HERMES_POLICY = "${policy}/policy.py";
                HOUSEHOLD_PLUGIN = "${./household}";
                API_SERVER_HOST = "127.0.0.1";
                API_SERVER_PORT = i.api;
              };
              serviceConfig.ExecStart = "${launcher} agent ${agent}/bin/hermes gateway run";
            };
      }
    ];
in
{
  imports = [
    ./caddy.nix
    ./egress.nix
    ./household.nix
    ./family-ha.nix
    ./ops.nix
    (import ./shared.nix { inherit lib instances inheritSettings; })
  ];

  config = lib.mkMerge (
    [
      {
        _module.args = { inherit instances; };
        # The pinned CLI for operator sign-in (configure-secrets.sh runs it as a member's user).
        environment.etc."hermes-agent-bin".source = "${agent}/bin/hermes";
      }
    ]
    ++ map member instances
  );
}
