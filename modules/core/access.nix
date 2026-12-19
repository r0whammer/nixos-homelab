{ inheritSettings, ... }:
let
  inherit (inheritSettings) admin keys;
in
{
  users = {
    mutableUsers = false;
    users = {
      root.hashedPassword = "!";
      ${admin} = {
        isNormalUser = true;
        hashedPassword = "!";
        extraGroups = [ "wheel" ];
        openssh.authorizedKeys.keys = keys;
      };
    };
  };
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
