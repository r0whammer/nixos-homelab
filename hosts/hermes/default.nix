{ lib, inheritSettings, ... }:
let
  inherit (import ./machine.nix) installed local;
  settings = inheritSettings;
  slots = builtins.attrValues settings.members;
in
{
  imports = [
    ./disko.nix
    ../../modules/core
    ../../modules/services
    ../../modules/optional/local-inference.nix
  ]
  ++ lib.optional installed (local + "/hardware-configuration.nix");
  assertions = [
    {
      assertion = settings.keys != [ ] && builtins.hasAttr settings.admin settings.members;
      message = "Admin SSH keys and primary instance are required.";
    }
    {
      assertion =
        lib.all (s: builtins.isInt s && s >= 1 && s <= 99) slots
        && lib.length slots == lib.length (lib.unique slots);
      message = "Use unique, stable family slots 1..99.";
    }
    {
      assertion = lib.all (name: builtins.match "[a-z][a-z0-9]{0,19}" name != null) (
        builtins.attrNames settings.members
      );
      message = "Invalid member ID.";
    }
  ];
  nixpkgs.config.allowUnfreePredicate = pkg: lib.getName pkg == "open-webui";
  system.stateVersion = "26.11";
}
