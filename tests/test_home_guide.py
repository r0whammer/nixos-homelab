import unittest

from modules.services.household.home_guide import guide


class Guide(unittest.TestCase):
    def test_roles(self):
        for login in ("trent", "jt", "jenny", "kitchen", "basement", "masterbedroom"):
            env = dict(MEMBER=login, WEB_DOMAIN=login+".hermes.home.arpa", ROOM_MODEL="qwen",
                       SHARED_FOLDERS="recipes:manuals", API_SERVER_KEY="must-not-be-included")
            room = login in ("kitchen", "basement", "masterbedroom")
            if room:
                env["ROOM"] = login
            else:
                env.update(WORK_SOCKET="yes", SERVER_REQUESTS="1", PERSONAL_WORKSPACE="/workspace")
            text = guide(env)
            self.assertIn(env["WEB_DOMAIN"], text)
            self.assertIn("household", text)
            self.assertNotIn(env["API_SERVER_KEY"], text)
            self.assertEqual("personal_projects" in text, not room)
            self.assertEqual("server_request" in text, not room)
            self.assertEqual("shared_files" in text, room)

    def test_restricted(self):
        env = dict(MEMBER="guest", WEB_DOMAIN="guest.home.arpa")
        self.assertNotIn("server_request", guide(env))
        self.assertNotIn("workspace_shell", guide(env))
        self.assertIn("No shared folders", guide(dict(env, ROOM="Room")))
