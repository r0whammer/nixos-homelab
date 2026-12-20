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
      // lib.optionalAttrs (inheritSettings.primaryLogin != null) {
        "${inheritSettings.domain}" = {
          logFormat = null;
          extraConfig = ''
            tls internal
            header {
              Content-Security-Policy "default-src 'none'; script-src 'self'; style-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
              Referrer-Policy no-referrer
              Cache-Control no-store
              X-Content-Type-Options nosniff
            }
            root * ${./landing}
            file_server
          '';
        };
      }
      // lib.listToAttrs (
        map (
          i:
          lib.nameValuePair i.domain {
            logFormat = null;
            extraConfig = ''
              tls internal
              @blocked {
                not path ${
                  lib.optionalString (
                    i.room == null && lib.elem i.name inheritSettings.serverOperators
                  ) "/server /server/ /server/*"
                } /household/* / /login /auth/password-login /auth/logout /assets/* /ds-assets/* /emojibase/* /licenses/* /hermes*.png /apple-touch-icon.png /hermes-build.json /manifest.webmanifest /favicon.ico /sw.js /api/status /api/config /api/config/issues /api/config/defaults /api/health /api/auth/me /api/auth/providers /api/auth/ws-ticket /api/chat/image-upload /api/webapp/socket-ticket /api/webapp/experiments/evaluate /api/ws /api/ui-preferences /api/model/info /api/model/options /api/memory /api/profiles /api/profiles/active /api/profiles/sessions /api/profiles/sessions/sidebar /api/profiles/projects/tree /api/cron/jobs /api/analytics/usage /api/sessions /api/sessions/* ${
                  lib.optionalString (i.room == null)
                    "/api/config/schema /api/model/* /api/providers /api/providers/* /api/skills /api/skills/* /api/mcp /api/mcp/* /api/plugins /api/plugins/* /api/dashboard/plugins /api/dashboard/plugins/* /api/dashboard/agent-plugins /api/dashboard/agent-plugins/* /api/dashboard/plugin-providers /dashboard-plugins/* /api/env /api/env/* /api/tools/toolsets /api/tools/toolsets/* /api/profiles/* /api/profiles/*/* /api/profiles/*/*/*"
                }
              }
              respond @blocked 403
              @readOnly {
                path /api/profiles /api/profiles/active /api/profiles/projects/tree /api/cron/jobs /api/memory /api/sessions/import ${
                  lib.optionalString (i.room != null) "/api/config /api/config/* /api/model/*"
                }
                not method GET HEAD
              }
              respond @readOnly 403
              ${lib.optionalString (i.room == null) ''
                @lockedProfiles {
                  path /api/profiles/import /api/profiles/*/open-terminal /api/profiles/*/export /api/profiles/*/export/download /api/profiles/*/describe-auto /api/profiles/*/setup-command
                }
                respond @lockedProfiles 403
                @lockedTools {
                  path /api/tools/toolsets/terminal /api/tools/toolsets/terminal/* /api/tools/toolsets/file /api/tools/toolsets/file/* /api/tools/toolsets/browser /api/tools/toolsets/browser/* /api/tools/toolsets/web /api/tools/toolsets/web/* /api/tools/toolsets/code_execution /api/tools/toolsets/code_execution/* /api/tools/toolsets/delegation /api/tools/toolsets/delegation/* /api/tools/toolsets/cronjob /api/tools/toolsets/cronjob/* /api/tools/toolsets/session_search /api/tools/toolsets/session_search/*
                  not method GET HEAD
                }
                respond @lockedTools 403
              ''}
              @foreign {
                header Origin *
                not header Origin https://${i.domain}
              }
              respond @foreign 403
              ${lib.optionalString (i.room == null && lib.elem i.name inheritSettings.serverOperators) ''
                @review {
                  path /server /server/ /server/*
                }
                route @review {
                  forward_auth 127.0.0.1:${i.web} {
                    uri /api/profiles
                    header_up -Authorization
                    header_up -X-Hermes-*
                    @login status 401
                    handle_response @login {
                      redir * /login?next={http.request.uri} 302
                    }
                  }
                  reverse_proxy unix//run/hermes-ops-review.sock {
                    header_up -Cookie
                    header_up -Authorization
                    header_up X-Server-Member ${i.name}
                  }
                }
              ''}
              route /household/* {
                forward_auth 127.0.0.1:${i.web} {
                  uri /api/profiles
                  header_up -Authorization
                  header_up -X-Hermes-*
                }
                reverse_proxy unix//run/household-review.sock {
                  header_up -Cookie
                  header_up -Authorization
                  header_up X-Household-Member ${i.name}
                }
              }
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
