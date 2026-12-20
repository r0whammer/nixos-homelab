# Encrypted backups and disaster recovery

Use a separate destination. On one disk you cannot recover from disk failure. Mount a USB disk or NAS share at a known location first. Verify the mount and free space each time. The example assumes a separately prepared and mounted external filesystem.

```bash
sudo -i
mountpoint /mnt/backup
install -d -m700 /var/lib/homelab/restic
cd /var/lib/homelab/restic
umask 077
printf '%s\n' /mnt/backup/hermes-restic > repository
read -rsp 'New long restic password: ' p
echo
printf '%s\n' "$p" > password
unset p
export RESTIC_REPOSITORY_FILE=$PWD/repository RESTIC_PASSWORD_FILE=$PWD/password
restic init
bash /etc/nixos/scripts/backup.sh
restic snapshots
restic check
exit
```

Save the password separately before proceeding. Use `restic init` only for a new repository. For a NAS supply its mounted path. SFTP uses a locator such as `sftp:backup@nas:/backups/hermes` and a dedicated root SSH key with a verified known_hosts entry. For object storage use a supported locator such as `s3:https://endpoint/bucket/prefix` and the provider's protected credential file. Keep credentials out of locators and arguments. See [restic destinations](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html).

```bash
sudo bash /etc/nixos/scripts/backup.sh
sudo bash /etc/nixos/scripts/backup.sh sam
sudo bash /etc/nixos/scripts/restore.sh sam SNAPSHOT_ID
sudo bash /etc/nixos/scripts/restore.sh all SNAPSHOT_ID
```

Backup briefly interrupts service for the duration of the transfer. It stops the appropriate writers so SQLite databases, WALs, skills, conversations, credentials and files are captured together. Personal command workspaces under `/var/lib/work-MEMBER` are included when present. A full backup also includes the five family folders under `/var/lib/homelab-shared-files`, the shared household ledger, disabled data still present, Caddy's CA, the host SSH pair and machine-specific configuration. Snapshots are tagged with the scope and source commit. An individual backup excludes shared machine and CA material. Review retention with `restic snapshots` and periodically run `restic check --read-data` with the same environment. Deleting a member leaves old snapshots intact.

Restore first stages and verifies plaintext below a private `/var/lib/homelab/restore.*` directory. Allow space for that copy. Confirm the exact scope to stop writers and replace live state. The previous directories stay under `previous` for manual recovery. On a mid-copy failure services remain stopped. Inspect staged and previous files before restarting. A full restore applies active application state and Caddy. The SSH pair, disabled data and hardware settings remain staged to avoid locking you out or overwriting replacement hardware. Do not retain obsolete recovery copies indefinitely.

## Complete disk loss

1. Boot the ISO and provision a replacement using the reviewed commit recorded in the backup. Keep the same primary member ID. Defer inference. Record the **new** SSH host fingerprint. Locate the new lease and verify the fingerprint before replacing a known_hosts entry.
2. Mount the existing backup and recreate the two root-only restic files with the existing password. Never initialize it again. Export the same variables, run `restic snapshots` and `restic check`. Choose a complete snapshot tagged all.
3. As root use `restic restore SNAPSHOT_ID --target /var/lib/homelab/review --include /etc/homelab --verify`. Compare the old machine.json with `/etc/homelab/machine.json`. Preserve the new disk path, hardware file, wired MAC, trusted networks and working admin keys.
4. Recreate active accounts in original slot order with add-user. For gaps, before adding a member reserve old disabled slots in `disabled` using sudoedit. If necessary reconcile slot numbers in machine.json and redeploy locally. Check the entire active name-to-slot mapping before restoring. Provision fresh credentials temporarily.
5. Run `sudo bash /etc/nixos/scripts/restore.sh all SNAPSHOT_ID`, confirm, verify health, then check each person's history and CA fingerprint. Recover disabled data from staging only when reauthorizing its original owner. Keep the new SSH identity unless deliberately restoring the known-good original key pair. Never reuse keys from a compromised host.
6. Repair DNS, check time sync and reboot. Test restoration onto disposable storage regularly. If the CA was lost or compromised, enroll a replacement root on every client.
