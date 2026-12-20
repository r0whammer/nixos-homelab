{
  lib,
  instances,
  inheritSettings,
  ...
}:
{
  services.caddy = {
    enable = true;
    enableReload = false;
    # Proxy error events can contain request URIs and query tokens.
    logFormat = ''
      level ERROR
      exclude http.log.error
    '';
    globalConfig = ''
      admin off
      auto_https disable_redirects
      skip_install_trust
      servers {
        protocols h1 h2
        strict_sni_host on
      }
    '';
    virtualHosts =
      # LAN services published under their own names, e.g. Home Assistant.
      lib.mapAttrs' (
        _: p:
        lib.nameValuePair p.domain {
          logFormat = null;
          extraConfig = ''
            tls internal
            reverse_proxy ${p.upstream}
          '';
        }
      ) inheritSettings.proxies
      # Static pages shipped in this repository, e.g. a placeholder for a future service.
      // lib.mapAttrs' (
        name: p:
        lib.nameValuePair p.domain {
          logFormat = null;
          extraConfig = ''
            tls internal
            root * ${./pages + "/${name}"}
            file_server
          '';
        }
      ) inheritSettings.pages
      // lib.listToAttrs (
        map (
          i:
          lib.nameValuePair i.domain {
            logFormat = null;
            extraConfig = ''
              tls internal
              @signup path_regexp signup (?i)/signup
              respond @signup 403
              @foreign {
                header Origin *
                not header Origin https://${i.domain}
              }
              respond @foreign 403
              reverse_proxy 127.0.0.1:${i.web} {
                flush_interval -1
                header_up -X-Hermes-*
              }
            '';
          }
        ) instances
      );
  };
}
