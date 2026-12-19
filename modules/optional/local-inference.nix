{
  lib,
  pkgs,
  inheritSettings,
  ...
}:
{
  services.ollama = lib.mkIf inheritSettings.localInference {
    enable = true;
    package = pkgs.ollama;
    host = "127.0.0.1";
    openFirewall = false;
  };
}
