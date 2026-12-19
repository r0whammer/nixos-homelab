i:
let
  home = "/var/lib/webui-${i.name}";
in
{
  DATA_DIR = "${home}/data";
  STATIC_DIR = "${home}/static";
  HF_HOME = "${home}/hf";
  WEBUI_URL = "https://${i.domain}";
  WEBUI_AUTH = "True";
  WEBUI_ADMIN_EMAIL = "owner@example.com";
  WEBUI_SESSION_COOKIE_SECURE = "True";
  WEBUI_SESSION_COOKIE_SAME_SITE = "strict";
  ENABLE_SIGNUP = "False";
  ENABLE_INITIAL_ADMIN_SIGNUP = "False";
  ENABLE_PERSISTENT_CONFIG = "False";
  ENABLE_OLLAMA_API = "False";
  ENABLE_OPENAI_API = "True";
  OPENAI_API_BASE_URLS = "http://127.0.0.1:${i.api}/v1";
  # Each process has just one connection, one member and a dedicated database.
  BYPASS_MODEL_ACCESS_CONTROL = "True";
  ENABLE_OPENAI_API_PASSTHROUGH = "False";
  ENABLE_CODE_EXECUTION = "False";
  ENABLE_CODE_INTERPRETER = "False";
  ENABLE_WEB_SEARCH = "False";
  ENABLE_COMMUNITY_SHARING = "False";
  USER_PERMISSIONS_CHAT_SHARE = "False";
  OFFLINE_MODE = "True";
  DO_NOT_TRACK = "True";
  ANONYMIZED_TELEMETRY = "False";
  SCARF_NO_ANALYTICS = "True";
}
