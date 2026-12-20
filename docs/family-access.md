# One private assistant per person

## Personal addresses

By default the primary account uses the base hostname. Setting `primaryLogin` in
`/etc/homelab/machine.json` gives it a personal address and turns the base site
into a username-only page. The browser opens the matching subdomain locally.
Only the personal site asks for a password. No roster is published.

For example, with SSH administrator `admin` and `primaryLogin` set to `trent`,
open **https://trent.hermes.home.arpa** and sign in as **trent** using the
primary account’s existing Hermes password. On mobile add that URL as a new
gateway and verify your chats before removing the old connection. Use the
same trusted home CA. Sign in again on each device after a login change.

On this server use **admin** for SSH and **trent** for Hermes password resets,
provider configuration, permissions and backups. See [projects and shared files](projects.md)
for the personal directory layout and room access.

Before enabling this option, create the personal DNS record, check for name
collisions and preserve the previous machine file. An active member cannot
share the primary login. A retired member of the same name keeps its slot and
files in the disabled roster. Its password and data do not transfer, and it
cannot be reactivated while the primary login uses that name. Deploy the change with the
normal health checks. To reverse it, restore the previous machine settings
and redeploy. A NixOS generation rollback alone does not restore machine.json.

## Creating family accounts

The Linux administrator signs in by SSH. Family members never receive operating-system accounts. An operator runs these commands in an interactive SSH session.

```bash
sudo bash /etc/nixos/scripts/password.sh trent
sudo bash /etc/nixos/scripts/add-user.sh sam
```

The first command creates the primary chat account or resets its password. Add-user asks for the new person's provider, reserves a stable slot, applies the updated system, then sets the native Hermes password. If setup stops midway check `sudo jq .members /etc/homelab/machine.json`. For a listed member rerun `sudo bash /etc/nixos/scripts/deploy.sh --local` and `sudo bash /etc/nixos/scripts/password.sh sam`.

The operator assigns an initial password privately. Use 14–72 bytes. Add the DNS record, trust the CA on each client and open the correct site.

| Member | Site | Login |
|---|---|---|
| trent | https://trent.hermes.home.arpa | trent |
| sam | https://sam.hermes.home.arpa | sam |

Sign in using just the member ID. The operator resets passwords over SSH. Resetting invalidates previous sessions. After upgrading from Open WebUI run password.sh for each member. The old database remains offline under /var/lib/webui-ID and its chats are not imported. If the previous app was installed as a PWA, clear site data once and reopen the HTTPS address. Each member can approve their own ChatGPT device sign-in when the operator runs configure-secrets.sh for them.

```bash
sudo bash /etc/nixos/scripts/password.sh sam
sudo bash /etc/nixos/scripts/configure-secrets.sh sam signing
sudo bash /etc/nixos/scripts/backup.sh sam
sudo bash /etc/nixos/scripts/remove-user.sh sam
```

Removal disables the virtual host and the gateway after a successful deployment. Confirm from a second SSH session. Verify service removal and delete the DNS record. A failed or rolled-back deployment can still serve the old generation. Stop the gateway immediately if revocation is urgent and complete the deployment. To reinstate the same person use add-user and confirm reuse. Slots remain reserved so identities are never silently recycled.

To erase an **active** member instead, run `sudo bash /etc/nixos/scripts/remove-user.sh sam --delete` and type `DELETE sam` after deployment. The primary member is protected. This deletes live local data, without securely erasing disk blocks or removing encrypted snapshots. Reconcile backup retention separately.

A personal account can create extra agents on its own Hermes site. Those agents stay inside that person's Unix account, workspace and tool lock. Room accounts cannot create agents. See [room accounts and household access](household.md) for wall-mounted tablets, shared lists and permissions.

### Chat attachments

Use the attachment button to choose images, documents (including PDFs), other files, audio or video. The web upload limits are 25 MiB for images, 16 MiB for general files and 64 MiB for audio or video. Native clients may impose smaller limits. Choose a model that supports the content. Uploading a binary file does not guarantee the model can interpret it. A connected cloud provider may receive the contents. Anyone using a room iPad can see its chat.

Hermes accepts file bytes or its own staged upload receipts. It ignores device paths when bytes are provided. Arbitrary server file attachments remain disabled.
