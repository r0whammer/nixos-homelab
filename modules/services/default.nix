{
  lib,
  pkgs,
  inheritSettings,
  agent,
  ...
}:
let
  s = inheritSettings;
  instances = lib.mapAttrsToList (name: slot: {
    inherit name;
    domain = if name == s.admin then s.domain else "${name}.${s.domain}";
    api = toString (18000 + slot);
    web = toString (19000 + slot);
    agentUid = 21000 + slot;
    webUid = 22000 + slot;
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
      w = "webui-${i.name}";
      secrets = "/var/lib/homelab/secrets/${i.name}";
      key = "api:${secrets}/api";
      launcher = "${pkgs.python3}/bin/python3 ${./launch.py}";
    in
    lib.mkMerge [
      (identity a i.agentUid)
      (identity w i.webUid)
      {
        systemd.services.${a} =
          lib.recursiveUpdate
            (service a [
              key
              "provider:${secrets}/provider"
            ])
            {
              environment = {
                HERMES_HOME = "/var/lib/${a}/.hermes";
                HERMES_MANAGED = "nixos";
                API_SERVER_HOST = "127.0.0.1";
                API_SERVER_PORT = i.api;
              };
              serviceConfig.ExecStart = "${launcher} agent ${agent}/bin/hermes gateway run";
            };
        systemd.services.${w} =
          lib.recursiveUpdate
            (service w [
              key
              "signing:${secrets}/signing"
              "owner:${secrets}/owner"
            ])
            {
              environment = import ./open-webui.nix i;
              serviceConfig.ExecStart = "${launcher} web ${lib.getExe pkgs.open-webui} serve --host 127.0.0.1 --port ${i.web}";
            };
      }
    ];
in
{
  imports = [
    ./caddy.nix
    ./egress.nix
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
