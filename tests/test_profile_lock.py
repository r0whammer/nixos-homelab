import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules.services import profile_lock


class ProfileLock(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.home = Path(self.directory.name)
        self.plugin = self.home / "household-plugin"
        self.plugin.mkdir()
        (self.plugin / "plugin.yaml").write_text("name: household\n")

    def tearDown(self):
        self.directory.cleanup()

    def test_named_agents_keep_the_family_tool_lock(self):
        profile = self.home / "profiles" / "home-assistant"
        profile.mkdir(parents=True)
        (profile / "config.yaml").write_text(
            "model:\n  provider: openai-codex\n  default: gpt-6.3-astra\n"
            "platform_toolsets:\n  cli: [terminal, memory]\n"
            "agent:\n  disabled_toolsets: []\n"
        )
        with patch.dict(os.environ, {"HOUSEHOLD_PLUGIN": str(self.plugin)}):
            profile_lock.lock_named_profiles(self.home, personal=True)
        saved = json.loads((profile / "config.yaml").read_text())
        self.assertEqual(saved["model"]["default"], "gpt-6.3-astra")
        self.assertEqual(saved["platform_toolsets"]["cli"], profile_lock.PERSONAL_TOOLSETS)
        self.assertIn("terminal", saved["agent"]["disabled_toolsets"])
        self.assertNotIn("skills", saved["agent"]["disabled_toolsets"])
        self.assertIn("household", saved["plugins"]["enabled"])
        self.assertTrue((profile / "plugins" / "household").is_symlink())

    def test_profile_names_stay_on_the_pinned_pattern(self):
        self.assertEqual(profile_lock.named_profile("Home-Assistant"), "home-assistant")
        with self.assertRaises(ValueError):
            profile_lock.named_profile("../etc")
        with self.assertRaises(ValueError):
            profile_lock.named_profile("default")
        self.assertEqual(profile_lock.named_profile("default", allow_default=True), "default")
