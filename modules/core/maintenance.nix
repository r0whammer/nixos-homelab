{
  nix = {
    gc = {
      automatic = true;
      dates = "weekly";
      options = "--delete-older-than 30d";
    };
    optimise.automatic = true;
  };
  services = {
    timesyncd.enable = true;
    smartd.enable = true;
    journald.settings.Journal = {
      SystemMaxUse = "512M";
      RuntimeMaxUse = "128M";
    };
  };
  system.autoUpgrade.enable = false;
}
