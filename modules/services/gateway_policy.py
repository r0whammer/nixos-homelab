"""Classify the pinned Hermes gateway methods for the family chat socket."""

# Refresh METHODS from tests/gateway_inventory.py whenever the Hermes lock changes.
# A name that is not listed in CHAT, PERSONAL or CONTROLLED stays disabled.
METHODS = frozenset("""
a2a.forward agents.list approval.pending approval.received approval.respond billing.auto_reload
billing.charge billing.charge_status billing.keep_going_on_credits billing.state billing.step_up bot_delivery.list
bot_relay.deliver bot_relay.outbox.drain bot_relay.reply bot_relay.roster.sync browser.manage clarify.lock
clarify.respond cli.exec client.activity client.capabilities client.hello clipboard.paste
command.dispatch command.observe command.resolve commands.catalog complete.path complete.slash
config.get config.set config.show connection.respond connectors.accounts connectors.accounts.remove
connectors.accounts.rename connectors.catalog connectors.connect connectors.list connectors.operation.status connectors.operation.wake
connectors.policy.get connectors.policy.set connectors.tools cron.cancel cron.manage cron.recover
cron.status cron.submit delegation.pause delegation.status diagnostics.share_nous display.install
display.lease.acquire display.lease.release display.observe display.start display.status display.stop
display.switchSandboxImage display.thumbnail file.attach free_tier.ack_notice free_tier.challenge_result free_tier.claim_nudge
free_tier.provision free_tier.status gateway.capabilities groups.approve groups.attachment.download groups.attachment.upload
groups.capabilities groups.context groups.continue groups.create groups.demote groups.disband
groups.discard groups.list groups.list_all groups.log groups.members.update groups.peer.invite
groups.peer.register groups.peer.revoke groups.promote groups.rename groups.replica_state groups.replicate
groups.retry groups.send groups.state groups.stop handoff.fail handoff.request
handoff.state i18n.catalog i18n.languages image.attach image.attach_bytes image.detach
image.generate image.render inbox.list inbox.read input.detect_drop insights.get
kanban.run learning.delete learning.detail learning.edit learning.frames llm.oneshot
machine.facts mcp.catalog mcp.servers.add mcp.servers.list mcp.servers.oauth.callback mcp.servers.oauth.cancel
mcp.servers.oauth.poll mcp.servers.oauth.start mcp.servers.remove mcp.servers.set_api_key mcp.servers.status mcp.servers.test
media.attach media.attach_bytes message.react model.disconnect model.options model.save_key
onboarding.set_run onboarding.skip onboarding.start onboarding.state paste.collapse pdf.attach
pet.cancel pet.cells pet.disable pet.export pet.gallery pet.generate
pet.generate.status pet.hatch pet.info pet.info.meta pet.remove pet.rename
pet.scale pet.select pet.thumb ping plugins.catalog.lookup plugins.list
plugins.manage preview.restart process.kill process.list process.stop profiles.configure
profiles.create profiles.describe profiles.get_asset profiles.list profiles.set_asset project.facts
projects.add_folder projects.archive projects.create projects.delete projects.discover_repos projects.for_cwd
projects.get projects.list projects.project_sessions projects.record_repos projects.remove_folder projects.set_active
projects.set_agents projects.set_primary projects.tree projects.update prompt.background prompt.btw
prompt.cancel prompt.history.add prompt.history.list prompt.receipt prompt.recheck_detached_hold prompt.replace_queued
prompt.resolve_unknown prompt.resume_queue prompt.steer_queued prompt.submit reload.env reload.mcp
request.answer rollback.diff rollback.list rollback.restore rollback.session_diff runtime.describe
session.account_usage session.activate session.active_list session.archive session.automation session.branch
session.branch_stored session.branch_whole session.close session.compress session.context_breakdown session.control
session.control.read session.create session.cwd.set session.delete session.detach session.events.since
session.events.stats session.export session.foreign.import session.foreign.list session.foreign.preview session.history
session.info session.interrupt session.list session.most_recent session.mutate session.prune
session.redirect session.resume session.save session.set_hidden session.stats session.status
session.steer session.title session.transcript session.undo session.usage session.workspace.move
session.worktrees setup.runtime_check setup.status shared_metrics.desktop_connections shared_metrics.desktop_daily shared_metrics.desktop_dislike
shared_metrics.desktop_feature_use shared_metrics.desktop_friction shared_metrics.desktop_long_frames shared_metrics.desktop_onboarding shared_metrics.set shared_metrics.slash_command
shared_metrics.startup_latency shared_metrics.status shared_metrics.update_run shell.exec skills.manage skills.reload
slash.exec spawn_tree.list spawn_tree.load spawn_tree.save subagent.interrupt subagent.list
subagent.roster subagent.steer subagent.tail subscription.change subscription.preview subscription.resume
subscription.state subscription.upgrade system.battery terminal.resize tools.configure tools.list
tools.show toolsets.list usage.bars vault.add vault.list vault.lock
vault.preview.fill vault.remove vault.source.set vault.sources vault.unlock vault.update
verification.status voice.record voice.toggle voice.tts wake.feed wake.pause
wake.resume wake.start wake.status wake.stop worker.adopt worker.persist
worker.register
""".split())

# Chat, session inspection and the reads official clients need to open a conversation.
CHAT = frozenset("""
image.attach_bytes image.detach media.attach_bytes
client.capabilities commands.catalog gateway.capabilities insights.get model.options onboarding.state
ping profiles.list prompt.cancel prompt.history.add prompt.history.list prompt.replace_queued
prompt.resume_queue prompt.steer_queued prompt.submit runtime.describe session.account_usage session.activate
session.active_list session.archive session.branch session.branch_stored session.branch_whole session.close
session.compress session.context_breakdown session.control.read session.create session.events.since session.export
session.history session.info session.interrupt session.list session.resume session.stats
session.status session.title session.transcript session.usage setup.runtime_check setup.status
usage.bars
""".split())

# Available only on a personal account. The gateway still rewrites paths and fields.
PERSONAL = frozenset("""
approval.pending approval.received approval.respond
connection.respond connectors.accounts connectors.accounts.remove connectors.accounts.rename
connectors.catalog connectors.connect connectors.list connectors.operation.status connectors.operation.wake
connectors.policy.get connectors.policy.set connectors.tools
mcp.catalog mcp.servers.add mcp.servers.list mcp.servers.oauth.callback mcp.servers.oauth.cancel
mcp.servers.oauth.poll mcp.servers.oauth.start mcp.servers.remove mcp.servers.set_api_key
mcp.servers.status mcp.servers.test model.disconnect model.save_key
plugins.catalog.lookup plugins.list plugins.manage profiles.configure profiles.create
profiles.describe profiles.get_asset profiles.set_asset projects.archive projects.create projects.for_cwd
projects.get projects.list projects.project_sessions projects.set_active projects.tree projects.update
reload.env reload.mcp session.cwd.set session.workspace.move skills.manage skills.reload
tools.configure tools.list tools.show toolsets.list
""".split())

# Settings may not turn these back on. The launcher also restores the lock on restart.
LOCKED_TOOLSETS = frozenset("""
terminal file browser web code_execution delegation cronjob session_search
""".split())

# Reached only through the checks in policy.py.
CONTROLLED = frozenset("""
config.get config.set session.mutate file.attach slash.exec command.dispatch
""".split())

# Older client names that this pin does not register. Harmless if a client still sends them.
LEGACY = frozenset("""
prompt.suggestion session.messages
""".split())

# Drop client fields the family socket does not need for these reads.
NARROW = {
    "gateway.capabilities": frozenset(),
    "insights.get": frozenset({"days", "profile"}),
    "ping": frozenset(),
    "session.account_usage": frozenset({"session_id", "profile"}),
    "session.export": frozenset({"session_id", "profile", "format", "redact"}),
    "session.stats": frozenset({"session_id", "profile"}),
    "session.transcript": frozenset({"session_id", "profile", "cursor", "limit", "order"}),
    "usage.bars": frozenset({"profile"}),
}


def native_mode(method, params):
    """Pass only native mode requests to Hermes. Never accept general config writes."""
    if not isinstance(params, dict) or not isinstance(params.get('session_id'), str) or not params['session_id'].strip():
        return False
    if params.get('profile', '') not in ('', 'default'):
        return False
    fields = set(params) - {'session_id', 'profile'}
    if method == 'config.get':
        return fields == {'key'} and params['key'] == 'yolo'
    if method == 'config.set':
        # Desktop's /yolo goes directly to the session owner, not through slash.exec.
        return fields == {'key', 'value'} and params['key'] == 'yolo' and params['value'] in ('0', '1')
    if method == 'slash.exec' and fields == {'command'} and isinstance(params['command'], str):
        parts = params['command'].strip().removeprefix('/').split(None, 1)
        if not parts:
            return False
        name, arg = parts[0], parts[1] if len(parts) == 2 else ''
    elif method == 'command.dispatch' and fields in ({'name'}, {'name', 'arg'}):
        name, arg = params['name'], params.get('arg', '')
        if not isinstance(name, str) or not isinstance(arg, str):
            return False
        name = name.removeprefix('/')
    else:
        return False
    return (name == 'plan' or (name == 'approvals' and arg in ('', 'manual', 'smart', 'off'))
            or (name == 'yolo' and not arg))


def denied():
    return METHODS - CHAT - PERSONAL - CONTROLLED


def allowed(method, personal=False):
    if method in CHAT or method in LEGACY:
        return True
    return bool(personal and method in PERSONAL)


def secret_reply(frame, pending_method):
    """A value or cancellation, never an RPC call. Hermes checks the viewer again."""
    import re
    if pending_method != 'secret' or not isinstance(frame, dict):
        return False
    if not isinstance(frame.get('id'), str) or not re.fullmatch('srq-[0-9a-f]{12}', frame['id']):
        return False
    if frame.get('jsonrpc', '2.0') != '2.0':
        return False
    result = frame.get('result')
    return (set(frame) <= {'id', 'jsonrpc', 'result'} and isinstance(result, dict)
            and set(result) <= {'value'} and isinstance(result.get('value', ''), str))
