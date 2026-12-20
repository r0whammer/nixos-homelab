{
  lib,
  pkgs,
  inheritSettings,
  ...
}:
let
  # console enables a console-only password. SSH below still accepts public keys only.
  inherit (inheritSettings) keys console;
  admin =
    if inheritSettings.sshAdmin == null then inheritSettings.admin else inheritSettings.sshAdmin;
in
{
  users = {
    mutableUsers = false;
    users = {
      root.hashedPassword = "!";
      ${admin} = {
        isNormalUser = true;
        extraGroups = [ "wheel" ];
        openssh.authorizedKeys.keys = keys;
      }
      // (
        if console then
          { hashedPasswordFile = "/var/lib/homelab/console-password"; }
        else
          { hashedPassword = "!"; }
      );
    };
  };
  environment.systemPackages = [
    pkgs.mkpasswd
    (pkgs.writeShellApplication {
      name = "netcheck";
      runtimeInputs = with pkgs; [
        coreutils
        gnugrep
        ethtool
        iproute2
        jq
        openssh
        systemd
      ];
      text = builtins.readFile ../../scripts/netcheck.sh;
    })
  ];
  assertions = [
    {
      assertion = lib.isBool console;
      message = "console must be true or false.";
    }
  ];
  security.sudo = {
    enable = true;
    execWheelOnly = true;
    extraRules = [
      {
        users = [ admin ];
        commands = [
          {
            command = "ALL";
            options = [ "NOPASSWD" ];
          }
        ];
      }
    ];
  };
  services.openssh = {
    enable = true;
    openFirewall = false;
    authorizedKeysInHomedir = false;
    hostKeys = [
      {
        type = "ed25519";
        path = "/etc/ssh/ssh_host_ed25519_key";
      }
    ];
    settings = {
      AllowUsers = [ admin ];
      PermitRootLogin = "no";
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
      PermitEmptyPasswords = false;
      AuthenticationMethods = "publickey";
      AllowTcpForwarding = "local";
      GatewayPorts = "no";
    };
  };
}
