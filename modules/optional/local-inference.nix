{
  config,
  lib,
  pkgs,
  inheritSettings,
  ...
}:
let
  gpu = inheritSettings.localInference && inheritSettings.pascalInference;
in
{
  # Keep the predicate defined even when GPU inference is off.
  nixpkgs.config.allowUnfreePredicate = pkg: gpu && lib.hasPrefix "nvidia" (lib.getName pkg);
  hardware.graphics.enable = lib.mkIf gpu true;
  services.xserver.videoDrivers = lib.mkIf gpu [ "nvidia" ];
  hardware.nvidia = lib.mkIf gpu {
    package = config.boot.kernelPackages.nvidiaPackages.legacy_580;
    open = false;
    nvidiaSettings = false;
    modesetting.enable = true;
  };
  environment.systemPackages = lib.mkIf gpu [ config.hardware.nvidia.package ];
  services.ollama = lib.mkIf inheritSettings.localInference {
    enable = true;
    package = if gpu then pkgs.ollama-vulkan else pkgs.ollama-cpu;
    loadModels = [ inheritSettings.roomModel ];
    environmentVariables = {
      OLLAMA_NO_CLOUD = "1";
      OLLAMA_CONTEXT_LENGTH = toString inheritSettings.roomContext;
      OLLAMA_NUM_PARALLEL = "1";
      OLLAMA_MAX_LOADED_MODELS = "1";
      OLLAMA_KEEP_ALIVE = "30m";
    }
    # Fit the 64K cache alongside the weights on an 8 GiB Pascal card.
    // lib.optionalAttrs gpu {
      OLLAMA_FLASH_ATTENTION = "1";
      OLLAMA_KV_CACHE_TYPE = "q4_0";
    };
    host = "127.0.0.1";
    openFirewall = false;
  };
}
