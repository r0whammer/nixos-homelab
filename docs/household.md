# Shared household requests

Each person signs in to their own Hermes site and uses their own model. No shared login is needed. The household service has a separate Unix identity and a private SQLite database. It receives structured requests over a local Unix socket. Linux supplies the caller's UID and the deployed roster maps it to a member. The model cannot choose the author or approve a change.

Try this in a private conversation with a model that supports tools.

> Use household check for light.porch in area porch, daily off at 22:00. Do not propose it yet.

A check saves nothing in the household database. It returns related pending, approved and applied requests with their authors and times. To record a shared request ask the agent explicitly.

> Share a household proposal for light.porch in area porch, daily off at 22:00. Tell me the proposal number and any conflicts.

From another account, check the same light at 22:10 with action on. The tool reports a possible conflict. It considers every request for that entity and nearby requests for the same area within 30 minutes, including midnight crossings. Nearby matching actions are possible duplicates. Other times for the same entity are related. At most 40 matches go to the model. Use consistent entity IDs and area slugs. A member can ask to withdraw their own pending request by number. To merge proposals, cancel the originals and submit the agreed schedule.

Only daily on/off schedules are supported. The database contains member, entity, area, local time, action, UTC timestamps, identifiers and decision state. It has no chat or memory access. The model decides when to call the tool and is instructed to ask before sharing. This instruction is not a technical consent gate. Structured proposals are immediately shared and related results can reach another person's model provider. Private discussions that never used the tool, manual automations and changes made on the Pi cannot generate warnings. Ask for a check explicitly when it matters.

## Operator review

Run over SSH. Replace 7 with the request number.

```bash
sudo python3 /etc/nixos/scripts/household.py list
sudo python3 /etc/nixos/scripts/household.py review 7
sudo python3 /etc/nixos/scripts/household.py approve 7
# Or cancel a pending or approved request
sudo python3 /etc/nixos/scripts/household.py cancel 7
```

Approval records a decision only. The operator must confirm at a terminal after reading the related requests. A changed set of related IDs requires another review. Full backups include the ledger. Removing a member leaves shared proposals attributed to them.

## After a future Home Assistant migration

The default service has a private network and can open only Unix sockets. It cannot reach the Pi. Keep the migration placeholder until Home Assistant runs locally. The optional connector supports only daily light schedules. Verify the local instance, timezone, real light entity and existing automations manually before enabling. The [Home Assistant automation config view](https://github.com/home-assistant/core/blob/dev/homeassistant/components/config/automation.py) is version-sensitive. Back up HA and verify compatibility before use.

After migration only, provision a dedicated token with the required automation configuration permission in /var/lib/homelab/ha-token, root-owned mode 0600. Keep a separate recovery copy. Set localHomeAssistant to true in hosts/hermes/settings.nix and deploy. Only the household service receives that token. It calls the fixed local listener on 127.0.0.1 port 8123. The operator can then run `sudo python3 /etc/nixos/scripts/household.py apply 7` and confirm separately. A competing request for the same light and time blocks application. Verify the resulting automation in HA. If the write is unverified, inspect HA before retrying the same ID. Applied automations must be edited or removed in HA. The ledger does not synchronize subsequent manual edits.
