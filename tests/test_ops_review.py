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

    def capture(self, script):
        result = ops.capture(["bash", "-s"], script, directory=None)
        self.addCleanup(result["spool"].close)
        return result

    def test_bounded_output(self):
        result = ops.page(self.capture("echo first; echo second >&2; exit 9"))
        self.assertEqual(result["output"], "first\nsecond\n")
        self.assertEqual(result["exit_code"], 9)
        self.assertIsNone(ops.page(self.capture("true"))["next_offset"])
        for size in (65536, 65537, 300000):
            result = self.capture(f"printf '%0{size}d' 0")
            pages = [ops.page(result)]
            while pages[-1]["next_offset"] is not None:
                pages.append(ops.page(result, pages[-1]["next_offset"]))
            self.assertEqual(len(pages[0]["output"]), 65536)
            self.assertEqual("".join(p["output"] for p in pages), "0" * size)
            self.assertFalse(pages[-1]["truncated"])
            self.assertEqual(pages[0], ops.page(result))

    def test_utf8_and_offsets(self):
        result = self.capture("printf '%065535d' 0; printf '🌎end'")
        first = ops.page(result)
        self.assertEqual(first["next_offset"], 65535)
        self.assertEqual(ops.page(result, first["next_offset"])["output"], "🌎end")
        for bad in (-1, True, 1.5, 65542, 10**30):
            with self.assertRaises(ValueError):
                ops.page(result, bad)

    @patch.object(ops, "RETAIN_LIMIT", 70000)
    def test_overflow_is_drained_and_reported(self):
        result = self.capture("printf '%0300000d' 0")
        last = ops.page(result, 65536)
        self.assertTrue(last["truncated"])
        self.assertEqual(last["total_bytes"], 300000)
        self.assertEqual(last["retained_bytes"], 70000)
        self.assertEqual(len(last["output"]), 4464)
        self.assertIsNone(last["next_offset"])

    @patch.dict(ops.USERS, {"1": "trent", "2": "jt"}, clear=True)
    @patch.dict(ops.jobs, clear=True)
    def test_output_is_scoped_and_expires(self):
        ops.jobs["test"] = dict(actor="trent", expires=float("inf"), result=self.capture("printf example"))
        status = dict(operation="status", id="test")
        with self.assertRaises(ValueError):
            ops.request("jt", status)
        self.assertEqual(ops.request("trent", status)["output"], "example")
        spool = ops.jobs["test"]["result"]["spool"]
        ops.jobs["test"]["expires"] = 0
        with self.assertRaises(KeyError):
            ops.request("trent", status)
        self.assertNotIn("test", ops.jobs)
        self.assertTrue(spool.closed)
