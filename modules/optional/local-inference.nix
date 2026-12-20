{
  lib,
  pkgs,
  inheritSettings,
  ...
}:
{
  services.ollama = lib.mkIf inheritSettings.localInference {
    enable = true;
    package = pkgs.ollama-cpu;
    loadModels = [ inheritSettings.roomModel ];
    environmentVariables = {
      OLLAMA_NO_CLOUD = "1";
      OLLAMA_CONTEXT_LENGTH = toString inheritSettings.roomContext;
      OLLAMA_NUM_PARALLEL = "1";
      OLLAMA_MAX_LOADED_MODELS = "1";
      OLLAMA_KEEP_ALIVE = "30m";
    };
    host = "127.0.0.1";
    openFirewall = false;
  };
}
