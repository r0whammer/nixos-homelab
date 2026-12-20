import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/services"))
import ledger


class Household(unittest.TestCase):
    def setUp(self):
        self.db = ledger.connect(":memory:")
        self.addCleanup(self.db.close)
        self.req = dict(operation="propose", entity="light.porch", area="porch", time="23:55", action="off")
        self.op = "@operator"

    def call(self, who, **changes):
        with self.db:
            return ledger.handle(self.db, who, self.req | changes)

    def test_private_check_and_midnight(self):
        self.call("sam", operation="check")
        self.assertFalse(ledger.handle(self.db, self.op, {"operation":"list"})["requests"])
        self.call("sam")
        result = self.call("trent", operation="check", action="on", time="00:05")
        self.assertEqual(result["related"][0]["match"], "possible conflict")
        self.assertEqual(result["related"][0]["member"], "sam")
        self.assertTrue(self.call("trent", entity="light.other", operation="check")["related"])
        self.assertFalse(self.call("trent", entity="light.other", area="kitchen", operation="check")["related"])
        self.assertEqual(self.call("sam")["id"], 1)

    def test_closed_schema_and_ownership(self):
        self.call("sam")
        for extra in [dict(member="sam"), dict(text="private"), dict(time="25:30"),
                      dict(area="a b"), dict(entity="all"), dict(action="toggle"),
                      dict(operation="withdraw", id=1), dict(operation="approve", id=1),
                      dict(operation="apply", id=1), dict(operation="list")]:
            with self.assertRaises(ValueError):
                self.call("trent", **extra)
        self.assertEqual(self.call("sam", operation="withdraw", id=1)["state"], "cancelled")
        self.assertFalse(self.call("trent", operation="check")["related"])

    def test_review_and_disabled_connector(self):
        self.call("sam")
        self.call("trent", action="on")
        self.assertIn("error", self.call(self.op, operation="approve", id=1, reviewed=[]))
        self.call(self.op, operation="approve", id=1, reviewed=[2])
        with patch("ledger.HTTPConnection") as http:
            self.assertIn("error", self.call(self.op, operation="apply", id=1, reviewed=[2]))
            self.call(self.op, operation="cancel", id=2)
            with patch.dict(os.environ, {}, clear=True):
                self.assertIn("error", self.call(self.op, operation="apply", id=1, reviewed=[]))
            http.assert_not_called()

    def test_local_approved_light_only(self):
        self.call("sam")
        self.call(self.op, operation="approve", id=1, reviewed=[])
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, CREDENTIALS_DIRECTORY=d), \
                patch("ledger.HTTPConnection") as http:
            (Path(d) / "ha-token").write_text(secrets.token_hex(24))
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"result":"ok"}'
            self.assertTrue(self.call(self.op, operation="apply", id=1, reviewed=[])["applied"])
            http.assert_called_once_with("127.0.0.1", 8123, timeout=5)
            method, path, body, _ = http.return_value.request.call_args.args
            self.assertEqual(method, "POST")
            self.assertTrue(path.startswith("/api/config/automation/config/household_"))
            self.assertEqual(json.loads(body)["actions"], [
                {"action":"light.turn_off", "target":{"entity_id":"light.porch"}}])
            with self.assertRaises(ValueError):
                self.call(self.op, operation="apply", id=1, reviewed=[])


class Shared(unittest.TestCase):
    def setUp(self):
        self.db = ledger.connect(":memory:")
        self.addCleanup(self.db.close)
        roles = {"kitchen": dict(room=True, login="kitchen", domain="kitchen.home.arpa", approve=False),
                 "sam": dict(room=False, login="sam", domain="sam.home.arpa", approve=True)}
        ctx = patch.object(ledger, "ACCESS", roles)
        ctx.start()
        self.addCleanup(ctx.stop)

    def call(self, actor, operation, **args):
        with self.db:
            return ledger.handle(self.db, actor, dict(operation=operation, **args))

    def test_items(self):
        added = self.call("kitchen", "add", list="shopping", text="Milk")
        self.assertEqual(self.call("sam", "add", list="shopping", text="Milk"), added)
        self.assertEqual(self.call("sam", "items", list="shopping")["items"][0]["member"], "kitchen")
        self.call("sam", "complete", id=added["id"])
        self.assertFalse(self.call("kitchen", "items")["lists"])
        with self.assertRaises(ValueError):
            self.call("sam", "add", list="notes", text="ok", author="kitchen")

    def test_permissions_and_confirmation(self):
        import review
        req = dict(entity="light.kitchen", area="kitchen", action="on", time="12:00")
        self.call("kitchen", "propose", **req)
        self.assertNotIn("confirm_in_browser", self.call("kitchen", "review", id=1))
        self.assertIn("confirm_in_browser", self.call("sam", "review", id=1))
        with self.assertRaises(ValueError):
            self.call("sam", "approve", id=1, reviewed=[])
        with self.assertRaises(ValueError):
            review.snapshot(self.db, "kitchen", 1)
        expected = review.snapshot(self.db, "sam", 1)
        self.call("sam", "propose", **(req | dict(action="off")))
        with self.assertRaises(ValueError):
            review.decide(self.db, "sam", expected)
        review.decide(self.db, "sam", review.snapshot(self.db, "sam", 1))
        self.assertEqual(self.call("kitchen", "review", id=1)["request"]["state"], "approved")
        self.call("@operator", "set", member="kitchen", capability="read", enabled=False)
        with self.assertRaises(ValueError):
            self.call("kitchen", "items")
        with self.assertRaises(ValueError):
            self.call("@operator", "set", member="kitchen", capability="approve", enabled=True)
