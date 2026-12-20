# Working on this server

- Keep the stable OS and the upstream Hermes flake independently locked. Check the exact pinned sources before changing package flags, credentials, auth or tool policy. Keep public defaults in hosts/hermes/settings.nix.
- Never activate this system on a workstation. Run destructive provisioning only inside a disposable VM with a dedicated image. Keep explicit stable disk selection, final identity confirmation, dry-run, mount verification and retry separation intact.
- The ISO may use Wi-Fi. The installed system prefers one permanent wired MAC. An optional Wi-Fi fallback reuses the ISO's WPA2/WPA3-personal profile with a worse route metric; its PSK stays outside the store in a root-owned file readable only by the wpa_supplicant group. A missing carrier is normal. Never derive trusted networks from an ISO route without operator confirmation.
- Root-only runtime credentials live outside the source and the Nix store. No real secrets in examples, tests, shell arguments or logs. Archive tracked files and add only the two public machine files for a build.
- Preserve separate users, persistent slots, directories, keys, frontend databases and network policy. No shared profile selector. Inspect upstream tool resolution and re-run the streaming fixture before changing tools.
- Work in Linux or WSL. Run `nix develop -c bash scripts/check.sh`, `nix flake check` and `nix build --no-link .#system .#provision`. Run the application and VM checks in docs/administration.md. Report exactly what ran. Update documentation alongside operator changes.
- Keep scripts LF, use Bash strict mode, and format Nix with nixfmt. Never publish, push, change a live host or send a message unless authorized.
