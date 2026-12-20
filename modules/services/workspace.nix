{
  pkgs,
  i,
  lib,
  network,
  operator,
  ...
}:
let
  unit = "work-${i.name}";
  home = "/var/lib/${unit}";
  runner = pkgs.writeShellScript "run-workspace" ''
    set -u
    command=$(cat)
    bash --noprofile --norc -c "$command" </dev/null 2>&1
    printf '\nExit status %s\n' "$?"
  '';
in
{
  users.groups.${unit}.gid = i.agentUid + 2000;
  users.users.${unit} = {
    isSystemUser = true;
    uid = i.agentUid + 2000;
    group = unit;
    inherit home;
  };
  # Only the isolated worker sees actual project files.
  systemd = {
    tmpfiles.rules = [
      "d ${home} 0710 ${unit} ${unit} -"
      "d /var/lib/hermes-${i.name}/workspace 0700 hermes-${i.name} hermes-${i.name} -"
    ]
    ++ map (name: "d ${home}/${name} 0700 ${unit} ${unit} -") [
      "general"
      "projects"
      "documents"
      "downloads"
      "scratch"
    ];
    services."hermes-${i.name}" = {
      environment = {
        PERSONAL_WORKSPACE = "/workspace";
        SERVER_REQUESTS = if operator then "1" else "";
        WORK_NETWORK = if network then "1" else "";
      };
      serviceConfig = {
        # Mirror directory names only. A worker-created symlink must never expose gateway credentials.
        BindPaths = [ "/var/lib/hermes-${i.name}/workspace:/workspace" ];
      };
    };
    sockets.${unit} = {
      wantedBy = [ "sockets.target" ];
      socketConfig = {
        ListenStream = "/run/${unit}.sock";
        SocketMode = "0600";
        SocketUser = "hermes-${i.name}";
        Accept = true;
        MaxConnections = 2;
      };
    };
    services."${unit}@" = {
      path = with pkgs; [
        bash
        coreutils
        findutils
        gnugrep
        gnused
        gawk
        diffutils
        python3
        git
        curl
        openssh
        jq
        ripgrep
        gnutar
        gzip
        unzip
        nodejs
        which
      ];
      environment = {
        HOME = "/workspace";
        SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
        GIT_SSL_CAINFO = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
        CURL_CA_BUNDLE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
      };
      requires = lib.optional network "nftables.service";
      after = lib.optional network "nftables.service";
      serviceConfig = {
        User = unit;
        Group = unit;
        StateDirectory = unit;
        StateDirectoryMode = "0710";
        WorkingDirectory = "/workspace";
        StandardInput = "socket";
        StandardOutput = "socket";
        StandardError = "null";
        ExecStart = runner;
        TemporaryFileSystem = [
          "/:ro"
          "/tmp:size=64M"
        ];
        BindReadOnlyPaths = [
          "/nix/store"
          "${pkgs.bash}/bin/bash:/bin/sh"
          "${pkgs.coreutils}/bin/env:/usr/bin/env"
        ]
        ++ lib.optionals network [
          "/etc/resolv.conf"
          "/etc/hosts"
        ];
        BindPaths = [ "${home}:/workspace" ];
        PrivateDevices = true;
        PrivateNetwork = !network;
        ProtectProc = "invisible";
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        RestrictNamespaces = true;
        RestrictAddressFamilies =
          if network then
            [
              "AF_INET"
              "AF_UNIX"
            ]
          else
            "none";
        RestrictSUIDSGID = true;
        UMask = "0007";
        LimitCORE = 0;
        LimitFSIZE = "512M";
        RuntimeMaxSec = 300;
        TimeoutStopSec = 2;
        MemoryMax = "2G";
        TasksMax = 128;
        CPUQuota = "200%";
      };
    };
  };
}
