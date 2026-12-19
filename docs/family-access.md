# One private assistant per person

The Linux administrator signs in by SSH. Family members never receive operating-system accounts or the internal WebUI owner password. An operator runs these commands in an interactive SSH session.

```bash
sudo bash /etc/nixos/scripts/password.sh trent
sudo bash /etc/nixos/scripts/add-user.sh sam
```

The first command creates the primary chat account or resets its password. Add-user asks for the new person's provider, reserves a stable slot, applies the updated system, then creates an ordinary account through the local WebUI API. If setup stops midway check `sudo jq .members /etc/homelab/machine.json`. For a listed member rerun `sudo bash /etc/nixos/scripts/deploy.sh --local` and `sudo bash /etc/nixos/scripts/password.sh sam`.

The operator assigns an initial password privately. Use 14–72 bytes. Add the DNS record, trust the CA on each client and open the correct site.

| Member | Site | Login |
|---|---|---|
| trent | https://hermes.home.arpa | trent@example.com |
| sam | https://sam.hermes.home.arpa | sam@example.com |

The addresses are local login identifiers. No mail is sent. Sign in on any device to see the same history. Change the initial password in account settings. Never reuse family passwords. Use the same password command for a reset. If an old session may be compromised also rotate the signing key. The WebUI owner is reserved for provisioning. Changing it in the UI breaks automation.

```bash
sudo bash /etc/nixos/scripts/password.sh sam
sudo bash /etc/nixos/scripts/configure-secrets.sh sam signing
sudo bash /etc/nixos/scripts/backup.sh sam
sudo bash /etc/nixos/scripts/remove-user.sh sam
```

Removal disables the virtual host and both services after a successful deployment. Confirm from a second SSH session. Verify service removal and delete the DNS record. A failed or rolled-back deployment can still serve the old generation. Stop both units immediately if revocation is urgent and complete the deployment. To reinstate the same person use add-user and confirm reuse. Slots remain reserved so identities are never silently recycled.

To erase an **active** member instead, run `sudo bash /etc/nixos/scripts/remove-user.sh sam --delete` and type `DELETE sam` after deployment. The primary member is protected. This deletes live local data, without securely erasing disk blocks or removing encrypted snapshots. Reconcile backup retention separately.
