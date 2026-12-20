import unittest
from unittest.mock import patch

from modules.services import ops


class ServerAccess(unittest.TestCase):
    @patch.dict(ops.USERS, {"123": "trent"}, clear=True)
    def test_legacy_proposals_and_nonoperators_are_denied(self):
        with self.assertRaises(ValueError):
            ops.request("trent", {"operation": "propose", "script": "id"})
        with self.assertRaises(ValueError):
            ops.request("kitchen", {"operation": "permissions"})

    def test_bounded_output(self):
        result = ops.capture(["bash", "-s"], "echo first; echo second >&2; exit 9")
        self.assertEqual(result, dict(state="exit 9", exit_code=9, output="first\nsecond\n", truncated=False))
        for size in (ops.OUTPUT_LIMIT, 300000):
            result = ops.capture(["bash", "-s"], f"printf '%0{size}d' 0")
            self.assertEqual(result["output"], "0" * ops.OUTPUT_LIMIT)
            self.assertEqual(result["truncated"], size > ops.OUTPUT_LIMIT)
            self.assertEqual(result["exit_code"], 0)

    @patch.dict(ops.USERS, {"1": "trent", "2": "jt"}, clear=True)
    @patch.dict(ops.jobs, clear=True)
    def test_output_is_scoped_and_expires(self):
        ops.jobs["test"] = dict(actor="trent", expires=float("inf"), result={"output": "example"})
        status = dict(operation="status", id="test")
        with self.assertRaises(ValueError):
            ops.request("jt", status)
        self.assertEqual(ops.request("trent", status)["output"], "example")
        ops.jobs["test"]["expires"] = 0
        with self.assertRaises(KeyError):
            ops.request("trent", status)
        self.assertNotIn("test", ops.jobs)
