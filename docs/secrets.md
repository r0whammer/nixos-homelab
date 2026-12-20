# Credentials and providers

Use SSH and run `sudo bash /etc/nixos/scripts/configure-secrets.sh trent`. Choose `openrouter` with a provider/model slug, `openai` or `anthropic` with that provider's model ID, or `custom` with an HTTPS OpenAI-compatible base including `/v1`. Supply the key only at the hidden prompt. Choose `defer` to clear the active provider and keep the API and UI available. No paid account or model download is required to boot. A working backend is needed to answer messages.

## ChatGPT subscription (no API billing)

Choose **ChatGPT subscription** in configure-secrets.sh. It runs the pinned Hermes `auth add openai-codex --type oauth --no-browser` device sign-in as that member's `hermes-ID` user with the unit's `HERMES_HOME` and `HERMES_MANAGED=nixos`. Open `https://auth.openai.com/codex/device` on any device, sign in to ChatGPT and enter the code. Hermes stores and refreshes the tokens in `/var/lib/hermes-ID/.hermes/auth.json`, owned by that member's service user. The script then lists the models Hermes reports for the plan as a numbered menu. Usage counts against that ChatGPT plan's limits, shared with Codex and other tools on the same account. ChatGPT plans are individual: each member signs in with their own account. The installer and add-user.sh cannot sign in yet because the service user does not exist; they defer and you run configure-secrets.sh afterwards. To sign out, stop `hermes-ID`, remove that `auth.json` and choose another provider.


The [upstream resolver](https://github.com/NousResearch/hermes-agent/blob/a2e7a2a638c0f1c1cbbe70c00b9ba98565b1ec8a/hermes_cli/runtime_provider_backends.py) uses provider-specific environment keys or a custom model key_env. The root-only file contains the model and credential. A short launcher reads systemd LoadCredential copies, sets only that application's environment and execs the immutable package. The API and UI share one bearer credential per member. The UI never gets a provider key. No keys are passed as CLI arguments. Do not run with shell tracing, dump process environments or paste real credentials into examples. Never put tokens, query parameters or passwords into provider URLs or model names.

Paths below starting with `ID/` are relative to `/var/lib/homelab/secrets`. Directories are root-only and files mode 0600. Persistent credentials are created once.

| Credential | Location and owner | Rotation |
|---|---|---|
| Provider key | `ID/provider`, root | configure-secrets.sh ID, test, revoke old upstream |
| Internal API bearer | `ID/api`, root | configure-secrets.sh ID api, restarts both units |
| WebUI session signing and encryption | `ID/signing`, root | back up, configure-secrets.sh ID signing, log in again. Encrypted integrations may need reconfiguration |
| Reserved WebUI owner | `ID/owner`, root | Used to seed the database once. Update both the account and stored password as described below |
| Member password hash | WebUI database, webui-ID | password.sh ID, then rotate signing key for forced logout |
| Admin SSH private keys | operator devices only | add and test replacement public key, remove old key, redeploy |
| Host private key | `/etc/ssh/ssh_host_ed25519_key`, root | from trusted recovery console replace pair with ssh-keygen, verify new fingerprint independently |
| CA and leaf keys | `/var/lib/caddy/.local/share/caddy`, caddy | stop Caddy, quarantine its state, restart, remove old trust and enroll the new public root |
| Console password hash | `/var/lib/homelab/console-password`, root | `mkpasswd -m yescrypt \| sudo tee /var/lib/homelab/console-password >/dev/null`, then `sudo /run/current-system/bin/switch-to-configuration switch` |
| Wi-Fi fallback PSK | `/var/lib/homelab-wifi/psk.conf`, root:wpa_supplicant 0640 | edit `psk_fallback=` with sudoedit, then `sudo systemctl restart wpa_supplicant-wifi0` |
| Restic password | `/var/lib/homelab/restic/password`, root | restic key add, test the replacement and remove the old key. Keep a separate offline copy |

The owner is reserved for recovery, not family login. To change its password use the verified administrator tunnel and a trusted private workstation, retrieve the existing credential only through a secure password manager or the root terminal, sign in as `owner@example.com`, and change the password in account settings. Replace the root file with the same new value using a hidden prompt. Replacing the file by itself does not change an existing database. On suspected compromise revoke other keys and sessions too.

```bash
sudo bash -c 'umask 077; read -rsp "New owner password: " p; echo; test -n "$p" && printf "%s\n" "$p" > /var/lib/homelab/secrets/trent/owner'
sudo systemctl restart webui-trent
```

Back up credentials with corresponding databases. Keep the restic password and remote storage credentials independent of that backup. For a later move to sops-nix or agenix, provision a separate decryption identity out of band, encrypt only the desired source secrets, direct LoadCredential at root-only runtime outputs, rotate after migration and test cold boot. Without disk encryption the machine must be physically protected.
