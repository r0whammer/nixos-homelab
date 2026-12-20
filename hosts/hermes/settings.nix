# Public defaults. The installer supplies only non-secret machine overrides.
{
  hostname = "hermes";
  admin = "trent";
  github = "r0whammer";
  domain = "hermes.home.arpa";
  # Set in machine.json to move the primary login to its own subdomain.
  primaryLogin = null;
  timezone = "America/New_York";
  locale = "en_US.UTF-8";
  localHomeAssistant = false;
  localInference = false;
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
