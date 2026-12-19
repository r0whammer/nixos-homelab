{ inheritSettings, pkgs, ... }:
{
  imports = [
    ./boot.nix
    ./networking.nix
    ./access.nix
    ./maintenance.nix
  ];
  time.timeZone = inheritSettings.timezone;
  i18n.defaultLocale = inheritSettings.locale;
  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
  programs.fish.enable = true;
  environment.systemPackages = with pkgs; [
    git
    curl
    wget
    vim
    zellij
    btop
    jq
    ripgrep
    fd
    tree
    tmux
    pciutils
    usbutils
    smartmontools
    lm_sensors
    ethtool
    iproute2
    dnsutils
    lsof
    restic
    python3
    openssl
  ];
}
