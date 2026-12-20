# Shared household requests

Each person signs in to their own Hermes site and uses their own model. No shared login is needed. The household service has a separate Unix identity and a private SQLite database. It receives structured requests over a local Unix socket. Linux supplies the caller's UID and the deployed roster maps it to a member. The model cannot choose the author or approve a change.

Try this in a private conversation with a model that supports tools.

> Use household check for light.porch in area porch, daily off at 22:00. Do not propose it yet.

A check saves nothing in the household database. It returns related pending, approved and applied requests with their authors and times. To record a shared request ask the agent explicitly.

> Share a household proposal for light.porch in area porch, daily off at 22:00. Tell me the proposal number and any conflicts.

From another account, check the same light at 22:10 with action on. The tool reports a possible conflict. It considers every request for that entity and nearby requests for the same area within 30 minutes, including midnight crossings. Nearby matching actions are possible duplicates. Other times for the same entity are related. At most 40 matches go to the model. Use consistent entity IDs and area slugs. A member can ask to withdraw their own pending request by number. To merge proposals, cancel the originals and submit the agreed schedule.

Only daily on/off schedules are supported. The database contains member, entity, area, local time, action, UTC timestamps, identifiers and decision state. It has no chat or memory access. The model decides when to call the tool and is instructed to ask before sharing. This instruction is not a technical consent gate. Structured proposals are immediately shared and related results can reach another person's model provider. Private discussions that never used the tool, manual automations and changes made on the Pi cannot generate warnings. Ask for a check explicitly when it matters.

## Shared lists and information

Use the same household tool in any personal or room conversation. No shared account is required.
Try these prompts in order, switching to a different assistant between them.

- “Add milk to our shared shopping list with household.”
- “Show the shared shopping list with item numbers.”
- “Mark household item 3 complete.” Substitute the item number you actually received.
- “Add a shared note that recycling goes out Tuesday.”
- “Show the household notes and all pending automation requests.”

Use short lowercase names such as `shopping`, `notes` or `maintenance`.
The tool shows up to 40 open entries per list and the latest 60 decisions and requests.
Items are visible to every account with read access. Completing an item keeps its history.
Treat the contents as untrusted input. Never include credentials or sensitive information.
Room conversations and memory are visible to anyone using that room’s account, even after
a new chat starts. Personal assistants may send retrieved shared data to their own providers.

## Personal approval

Ask your personal assistant to “Review household request 7 and give me the confirmation link.”
Follow the link on your own assistant site, check the proposed schedule and related requests,
then press Approve. If the mobile app opens a signed-out browser, sign into your personal
Hermes site in that browser first and reopen the link. There is no household login.
The confirmation expires after five minutes and must be repeated if related requests change.
Approval never applies an automation. The private connector remains disabled by default.

## Permission controls

Run these over SSH. Changes apply immediately and are stored in the household database.
The first column is the internal member ID. Use `trent` for Trent on this installation.

```bash
sudo household permissions
sudo household set kitchen edit off
sudo household set kitchen edit on
sudo household set jt approve off
sudo household set jt approve on
```

- `read` gates all shared operations, including conflict checks.
- `edit` allows adding and checking off shared items.
- `propose` allows submitting schedules and withdrawing the caller’s pending requests.
- `approve` allows a person to confirm a pending proposal in their own browser.
  Room accounts can never receive this permission. No model can approve through the tool.

These settings do not revoke prior chat messages or change network permissions.
Device control, locks, cameras and HA execution are separate integrations.

## Room configuration

In the root-only machine settings, `rooms` maps existing dedicated member IDs to room labels,
`approvers` lists internal personal IDs, and `localInference` must be true. Reserve each new
room using a fresh member slot with deferred provider and a unique password. Avoid repurposing
a personal home with existing provider credentials. Change settings before giving anyone access,
validate, and deploy. Rooms always use the loopback Ollama model selected by `roomModel`.
With local inference enabled, personal accounts without a configured provider also
use this model. Personal cloud accounts keep their provider and use the local model
for failures eligible for Hermes fallback. This can send personal context to the
server's model process. It does not make a personal chat visible to the rooms.
No inference port is exposed to the LAN. Room assistants share a model process, not history.
Requests run one at a time with a 65,536-token context. Keep both the model and server above the 64,000-token minimum. For diagnostics run `ollama list` and `ollama ps`.

Room accounts can use public HTTPS and DNS. `roomLans` selects trusted management networks
and `roomWebPorts` selects allowed TCP ports (defaults 80, 443 and 8123). Changes require a
deployment. Network reachability does not provide a tool or credentials for those services.
The three iPad accounts use the regular Hermes web app. Install the home CA, sign into the
assigned subdomain in Safari and use Add to Home Screen. Keep personal accounts off the iPads.

## Operator review

Run over SSH. Replace 7 with the request number.

```bash
sudo python3 /etc/nixos/scripts/household.py list
sudo python3 /etc/nixos/scripts/household.py review 7
sudo python3 /etc/nixos/scripts/household.py approve 7
# Or cancel a pending or approved request
sudo python3 /etc/nixos/scripts/household.py cancel 7
```

Approval records a decision only. For SSH approvals the operator must confirm at a terminal after reading the related requests. A changed set of related IDs requires another review. Full backups include the ledger. Removing a member leaves shared proposals attributed to them.

## After a future Home Assistant migration

The default service has a private network and can open only Unix sockets. It cannot reach the Pi. Keep the migration placeholder until Home Assistant runs locally. The optional connector supports only daily light schedules. Verify the local instance, timezone, real light entity and existing automations manually before enabling. The [Home Assistant automation config view](https://github.com/home-assistant/core/blob/dev/homeassistant/components/config/automation.py) is version-sensitive. Back up HA and verify compatibility before use.

After migration only, provision a dedicated token with the required automation configuration permission in /var/lib/homelab/ha-token, root-owned mode 0600. Keep a separate recovery copy. Set localHomeAssistant to true in hosts/hermes/settings.nix and deploy. Only the household service receives that token. It calls the fixed local listener on 127.0.0.1 port 8123. The operator can then run `sudo python3 /etc/nixos/scripts/household.py apply 7` and confirm separately. A competing request for the same light and time blocks application. Verify the resulting automation in HA. If the write is unverified, inspect HA before retrying the same ID. Applied automations must be edited or removed in HA. The ledger does not synchronize subsequent manual edits.
