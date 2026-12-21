import unittest

from modules.services import gateway_policy


class GatewayPolicy(unittest.TestCase):
    def test_classes_cover_the_pin_without_overlap(self):
        groups = (gateway_policy.CHAT, gateway_policy.PERSONAL, gateway_policy.CONTROLLED)
        seen = set()
        for group in groups:
            self.assertFalse(seen & group)
            seen |= group
            self.assertTrue(group <= gateway_policy.METHODS)
        self.assertFalse(gateway_policy.LEGACY & gateway_policy.METHODS)
        self.assertEqual(gateway_policy.denied() | seen, gateway_policy.METHODS)
        self.assertTrue(set(gateway_policy.NARROW) <= gateway_policy.CHAT)

    def test_session_inspection_is_open_and_host_control_stays_closed(self):
        for method in ("session.context_breakdown", "session.usage", "session.stats",
                       "session.account_usage", "session.transcript", "model.options"):
            self.assertTrue(gateway_policy.allowed(method), method)
        for method in ("config.set", "config.show", "shell.exec", "cli.exec", "vault.list",
                       "billing.charge", "profiles.create", "session.delete", "projects.delete",
                       "projects.list", "mcp.servers.add", "cron.manage", "skills.manage",
                       "connectors.list", "plugins.manage", "tools.configure"):
            self.assertFalse(gateway_policy.allowed(method), method)
        for method in ("approval.pending", "approval.received", "approval.respond"):
            self.assertTrue(gateway_policy.allowed(method, personal=True))
            self.assertFalse(gateway_policy.allowed(method))
        self.assertTrue(gateway_policy.allowed("projects.list", personal=True))
        self.assertTrue(gateway_policy.allowed("mcp.servers.add", personal=True))
        self.assertTrue(gateway_policy.allowed("skills.manage", personal=True))
        self.assertTrue(gateway_policy.allowed("connectors.list", personal=True))
        self.assertTrue(gateway_policy.allowed("plugins.manage", personal=True))
        self.assertTrue(gateway_policy.allowed("profiles.create", personal=True))
        self.assertTrue(gateway_policy.allowed("profiles.configure", personal=True))
        self.assertFalse(gateway_policy.allowed("projects.delete", personal=True))
        self.assertFalse(gateway_policy.allowed("config.set", personal=True))
        self.assertFalse(gateway_policy.allowed("cli.exec", personal=True))
        self.assertIn("session.mutate", gateway_policy.CONTROLLED)
        self.assertFalse(gateway_policy.allowed("session.mutate"))
        self.assertFalse(gateway_policy.allowed("config.get"))

    def test_only_native_secret_replies(self):
        frame = dict(jsonrpc='2.0', id='srq-0123456789ab', result={'value': 'test-only'})
        self.assertTrue(hasattr(gateway_policy, 'secret_reply'))
        check = gateway_policy.secret_reply
        self.assertTrue(check(frame, 'secret'))
        self.assertTrue(check(dict(frame, result={}), 'secret'))
        for kind in (None, 'sudo', 'approval', 'clarify'):
            self.assertFalse(check(frame, kind))
        for change in (dict(method='shell.exec'), dict(method=None), dict(params={}),
                       dict(id='unrelated'), dict(result={'value': 42}), dict(result={'choice': 'once'})):
            self.assertFalse(check(dict(frame, **change), 'secret'))
