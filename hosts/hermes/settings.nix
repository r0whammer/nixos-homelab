# Public defaults. The installer supplies only non-secret machine overrides.
{
  hostname = "hermes";
  admin = "trent";
  sshAdmin = null;
  github = "r0whammer";
  domain = "hermes.home.arpa";
  # Set in machine.json to move the primary login to its own subdomain.
  primaryLogin = null;
  timezone = "America/New_York";
  locale = "en_US.UTF-8";
  localHomeAssistant = false;
  localInference = false;
  pascalInference = false;
  rooms = { };
  # Only explicitly selected home LANs, never the VPN client exception.
  roomLans = [ ];
  roomWebPorts = [
    80
    443
    8123
  ];
  approvers = [ ];
  # Native chat modes and primary HA enrollment only; no host command access.
  serverOperators = [ ];
  defaultRoomFolders = [
    "recipes"
    "manuals"
    "home-automation"
  ];
  roomSharedFolders = { };
  developmentNetwork = false;
  roomModel = "qwen3:4b-instruct-2507-q4_K_M";
  roomContext = 65536; # Pinned Hermes requires at least 64,000 tokens.
  static = null;
  # Installer overrides: Wi-Fi fallback { ssid, mac } and console password login.
  wifi = null;
  console = false;
  # Extra HTTPS sites proxied to LAN services, e.g. { ha = { domain = "ha.home.arpa"; upstream = "http://192.168.3.76:8123"; }; }
  proxies = { };
  # Static pages from modules/services/pages/NAME, e.g. { ha = { domain = "ha.home.arpa"; }; }
  pages = { };
  additionalLans = [ ];
  trusted6 = null;
  # Optional explicit exception for a dedicated private inference server.
  inferenceServer = null;
}
