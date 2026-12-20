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
