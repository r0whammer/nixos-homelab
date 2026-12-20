{
  pkgs,
  lib,
  instances,
  inheritSettings,
  ...
}:
let
  local = inheritSettings.localHomeAssistant;
in
{
  users.groups.household = { };
  users.users.household = {
    isSystemUser = true;
    group = "household";
  };
  systemd.services.household = {
    wantedBy = [ "multi-user.target" ];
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
}
