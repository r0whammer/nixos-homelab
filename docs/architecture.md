# Architecture and compatibility

The [26.11 stable release](https://nixos.org/blog/announcements/2026/nixos-2611/) supplies the kernel, firmware, networkd, OpenSSH, Caddy, Open WebUI and operator tools. [Flake locking](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-flake-lock) records the complete dependency graph. The ISO bootstrap uses an explicit stable nixpkgs revision for Git, Python, ethtool and pciutils before it has the checkout. Keep that revision aligned with stable during updates. The [Disko provisioner](https://github.com/nix-community/disko/blob/de5708739256238fb912c62f03988815db89ec9a/lib/default.nix) comes from the lock and uses the same stable nixpkgs. Its partition paths use the selected disk ID, avoiding ambiguous GPT labels when adding drives.

The installer stores the Git checkout at `/etc/nixos` and builds a clean archive with exactly two non-secret machine files added under `local/`. The paths are evaluated as a `path:` flake so generated files survive Git filtering. Disko owns all filesystems. `nixos-generate-config --show-hardware-config --no-filesystems` supplies hardware discovery. This keeps [installation](https://nixos.org/manual/nixos/stable/#sec-installation) independent of the live ISO network. Editing `hosts/hermes/settings.nix` changes shared defaults. Explicit fields in `/etc/homelab/machine.json` take precedence, including names selected during setup. Add another host by composing modules in a second flake output, keeping its storage and settings separate.

## Family services

[Hermes at the locked revision](https://github.com/NousResearch/hermes-agent/tree/a2e7a2a638c0f1c1cbbe70c00b9ba98565b1ec8a/nix) brings its own pinned nixpkgs and Python environment. Its NixOS module manages a singleton, so systemd instantiates the official minimal package per member. The Anthropic extra supplies its SDK. The upstream sms group supplies aiohttp for the API server and activates no messaging account. `HERMES_MANAGED=nixos` disables self-management. An explicit API key [enables the gateway](https://github.com/NousResearch/hermes-agent/blob/a2e7a2a638c0f1c1cbbe70c00b9ba98565b1ec8a/gateway/config_env.py). [API code](https://github.com/NousResearch/hermes-agent/blob/a2e7a2a638c0f1c1cbbe70c00b9ba98565b1ec8a/gateway/platforms/api_server.py) handles authenticated OpenAI-compatible models and chat endpoints. Profiles on a shared listener can multiplex separate logical homes but run under the same operating-system authority. Here there is no shared profile router.

[Open WebUI 0.13.4](https://github.com/NixOS/nixpkgs/blob/458eea23fac6699754aa45b16e705cbb3ce75ef3/pkgs/by-name/op/open-webui/package.nix) requires a narrow license exception. Retain upstream branding and review its license before redistribution. The [native service](https://github.com/NixOS/nixpkgs/blob/458eea23fac6699754aa45b16e705cbb3ce75ef3/nixos/modules/services/misc/open-webui.nix) is also a singleton. Each process here receives one model connection. Its model access bypass exposes that one connection to its authenticated member. Never add another connection to a member instance. WebUI stores browser history and preferences. Hermes separately stores memories and workspace state. Long-term memory use depends on model tool support.

[Open WebUI settings](https://docs.openwebui.com/reference/env-configuration/) seed an owner and disable signup, external Ollama discovery, arbitrary code tools and model downloads. The [signup handler](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/routers/auths.py) treats a first signup specially. Caddy blocks signup before requests reach it. [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) handles WebSockets and immediate flushing for streamed responses. Caddy uses internal TLS, strict SNI and host matching, with no HTTP redirect listener or management API.

| Persistent path | Contents |
|---|---|
| `/etc/homelab` | machine.json and hardware-configuration.nix |
| `/etc/nixos` | root-managed checkout, initially detached |
| `/etc/ssh/ssh_host_ed25519_key` | host identity |
| `/var/lib/homelab/install` | initial resumable install snapshot, never deployed automatically |
| `/var/lib/homelab/secrets/ID` | root-only credentials and provider selection |
| `/var/lib/hermes-ID/.hermes` | agent state, memories, skills, logs and generated policy |
| `/var/lib/hermes-ID/workspace` | private working directory |
| `/var/lib/webui-ID/data` | WebUI database, accounts, conversations and uploads |
| `/var/lib/caddy` | internal CA and site certificates |
| `/var/lib/homelab/restic` | optional repository locator and password |

## Optional inference and expansion

The GTX 1080 is Pascal. [NVIDIA's support matrix](https://docs.nvidia.com/datacenter/tesla/drivers/latest/cuda-toolkit-driver-and-architecture-matrix.html) ends Pascal at R580 and CUDA 12.x. Hardware capability alone does not establish that a packaged inference engine contains sm_61 kernels. No proprietary NVIDIA stack or CUDA acceleration is selected. The remote setup needs neither.

For CPU inference set `localInference = true;` in settings, deploy and run `sudo ollama pull llama3.2:1b` explicitly. Choose custom, the pulled model ID, `http://127.0.0.1:11434/v1` and a blank key. This is a shared model service. Avoid embedding personal information in model definitions. For a dedicated LAN endpoint configure `inferenceServer = { address = "192.168.40.8"; port = 443; };` with its actual IPv4 and HTTPS port, then use a matching trusted HTTPS URL in provider setup. That exception applies to every agent. Install a private provider CA separately if necessary.

Use distinct units, private state, egress policy and explicit firewall review for future automation, voice, monitoring, Git hosting or VM services. For more storage create and format a separate data disk manually after checking its identity, declare `fileSystems."/srv/data"` by UUID in a host module, then add mount dependencies and backup coverage before relocating service data. Do not rerun the installer to add storage.
