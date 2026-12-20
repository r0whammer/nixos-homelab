{ pkgs, i, ... }:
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
  # Both services see the same directory. Only the isolated worker can write it.
  systemd = {
    tmpfiles.rules = [ "d ${home} 0710 ${unit} ${unit} -" ];
    services."hermes-${i.name}" = {
      environment.PERSONAL_WORKSPACE = "/workspace";
      serviceConfig = {
        BindReadOnlyPaths = [ "${home}:/workspace" ];
        SupplementaryGroups = [ unit ];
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
        gitMinimal
      ];
      environment.HOME = "/workspace";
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
        BindReadOnlyPaths = [ "/nix/store" ];
        BindPaths = [ "${home}:/workspace" ];
        PrivateDevices = true;
        PrivateNetwork = true;
        ProtectProc = "invisible";
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        RestrictNamespaces = true;
        RestrictAddressFamilies = "none";
        RestrictSUIDSGID = true;
        UMask = "0077";
        LimitCORE = 0;
        LimitFSIZE = "64M";
        RuntimeMaxSec = 20;
        TimeoutStopSec = 2;
        MemoryMax = "512M";
        TasksMax = 48;
        CPUQuota = "100%";
      };
    };
  };
}
