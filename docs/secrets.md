# Credentials and providers

Use SSH and run `sudo bash /etc/nixos/scripts/configure-secrets.sh trent`. Choose `openrouter` with a provider/model slug, `openai` or `anthropic` with that provider's model ID, or `custom` with an HTTPS OpenAI-compatible base including `/v1`. Supply the key only at the hidden prompt. Choose `defer` to clear the configured provider. When local inference is enabled this selects the shared local model. No paid account or model download is required to boot. A working backend is needed to answer messages.

## ChatGPT subscription (no API billing)

Choose **ChatGPT subscription** in configure-secrets.sh. It runs the pinned Hermes `auth add openai-codex --type oauth --no-browser` device sign-in as that member's `hermes-ID` user with the unit's `HERMES_HOME` and `HERMES_MANAGED=nixos`. Open `https://auth.openai.com/codex/device` on any device, sign in to ChatGPT and enter the code. Hermes stores and refreshes the tokens in `/var/lib/hermes-ID/.hermes/auth.json`, owned by that member's service user. The script then lists the models Hermes reports for the plan as a numbered menu. That operator write replaces the account model on the next gateway start. A later change saved from the personal settings screen stays until configure-secrets.sh writes the provider file again. Usage counts against that ChatGPT plan's limits, shared with Codex and other tools on the same account. ChatGPT plans are individual: each member signs in with their own account. The installer and add-user.sh cannot sign in yet because the service user does not exist; they defer and you run configure-secrets.sh afterwards. To sign out, stop `hermes-ID`, remove that `auth.json` and choose another provider.


The [upstream resolver](https://github.com/NousResearch/hermes-agent/blob/a2e7a2a638c0f1c1cbbe70c00b9ba98565b1ec8a/hermes_cli/runtime_provider_backends.py) uses provider-specific environment keys or a custom model key_env. The root-only file contains the model and credential. A short launcher reads systemd LoadCredential copies, sets only that application's environment and execs the immutable package. The browser uses native session cookies. The API bearer stays on the host. No keys are passed as CLI arguments. Do not run with shell tracing, dump process environments or paste real credentials into examples. Never put tokens, query parameters or passwords into provider URLs or model names.

Paths below starting with `ID/` are relative to `/var/lib/homelab/secrets`. Directories are root-only and files mode 0600. Persistent credentials are created once.

| Credential | Location and owner | Rotation |
|---|---|---|
| Provider key | `ID/provider`, root | configure-secrets.sh ID, test, revoke old upstream |
| Internal API bearer | `ID/api`, root | configure-secrets.sh ID api, restarts Hermes |
| Session signing | `ID/signing`, root | configure-secrets.sh ID signing |
| Native password hash | `ID/owner`, root | password.sh ID invalidates prior sessions |
| Admin SSH private keys | operator devices only | add and test replacement public key, remove old key, redeploy |
| Host private key | `/etc/ssh/ssh_host_ed25519_key`, root | from trusted recovery console replace pair with ssh-keygen, verify new fingerprint independently |
| CA and leaf keys | `/var/lib/caddy/.local/share/caddy`, caddy | stop Caddy, quarantine its state, restart, remove old trust and enroll the new public root |
| Console password hash | `/var/lib/homelab/console-password`, root | `mkpasswd -m yescrypt \| sudo tee /var/lib/homelab/console-password >/dev/null`, then `sudo /run/current-system/bin/switch-to-configuration switch` |
| Wi-Fi fallback PSK | `/var/lib/homelab-wifi/psk.conf`, root:wpa_supplicant 0640 | edit `psk_fallback=` with sudoedit, then `sudo systemctl restart wpa_supplicant-wifi0` |
| Restic password | `/var/lib/homelab/restic/password`, root | restic key add, test the replacement and remove the old key. Keep a separate offline copy |

Back up credentials with corresponding databases. Keep the restic password and remote storage credentials independent of that backup. For a later move to sops-nix or agenix, provision a separate decryption identity out of band, encrypt only the desired source secrets, direct LoadCredential at root-only runtime outputs, rotate after migration and test cold boot. Without disk encryption the machine must be physically protected.

## Choosing local inference for a conversation

When a personal account has a remote primary provider and local inference is enabled,
open the model picker beside the message box and choose the configured Qwen model under
`home-local`. Select the original provider again to switch back. This changes the session
only. New sessions can also select the local model before the first message. The default
and automatic fallback remain configured separately. Accounts already using the local
model do not need a duplicate picker entry. Room accounts stay local.

Start a fresh chat for material you want to keep local. Switching a conversation back to
a remote model can send earlier turns to that provider. Changing models cannot recall
anything a remote provider already received.
