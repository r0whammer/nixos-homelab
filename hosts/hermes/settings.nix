# Public defaults. The installer supplies only non-secret machine overrides.
{
  hostname = "hermes";
  admin = "trent";
  github = "r0whammer";
  domain = "hermes.home.arpa";
  timezone = "America/New_York";
  locale = "en_US.UTF-8";
  localInference = false;
  static = null;
  # Installer overrides: Wi-Fi fallback { ssid, mac } and console password login.
  wifi = null;
  console = false;
  trusted6 = null;
  # Optional explicit exception for a dedicated private inference server.
  inferenceServer = null;
}
