{ lib, instances, ... }:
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
    virtualHosts = lib.listToAttrs (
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
