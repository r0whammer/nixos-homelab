import json
import tempfile
import unittest
from pathlib import Path

from modules.services import launch


class LaunchConfig(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.provider = self.root / "provider"
        self.provider.write_text(json.dumps({
            "model": {"provider": "openai-codex", "default": "gpt-6.3-astra"}
        }))

    def tearDown(self):
        self.directory.cleanup()

    def write(self, room=None, local_model=""):
        return launch.write_runtime_config(
            self.root, json.loads(self.provider.read_text()), room=room, local_model=local_model,
            room_context="65536", ollama_port="11434", web_port="19001",
            web_domain="alex.hermes.home.arpa", provider_path=self.provider)

    def saved(self):
        return json.loads((self.root / "config.yaml").read_text())

    def test_personal_settings_survive_restart_until_the_operator_provider_changes(self):
        self.write()
        config = self.saved()
        config["model"] = {"provider": "openai-codex", "default": "gpt-6.3-luna"}
        config["mcp_servers"] = {"notes": {"url": "https://example.invalid/mcp"}}
        (self.root / "config.yaml").write_text(json.dumps(config))
        model, _ = self.write()
        saved = self.saved()
        self.assertEqual(model["default"], "gpt-6.3-luna")
        self.assertEqual(saved["model"]["default"], "gpt-6.3-luna")
        self.assertIn("notes", saved["mcp_servers"])
        self.assertEqual(saved["platform_toolsets"]["cli"], launch.PERSONAL_TOOLSETS)
        self.assertNotIn("skills", saved["agent"]["disabled_toolsets"])
        self.assertIn("terminal", saved["agent"]["disabled_toolsets"])
        self.provider.write_text(json.dumps({
            "model": {"provider": "openai-codex", "default": "gpt-6.3-sol"}
        }))
        model, _ = self.write()
        self.assertEqual(model["default"], "gpt-6.3-sol")
        self.assertEqual(self.saved()["model"]["default"], "gpt-6.3-sol")
        self.assertIn("notes", self.saved()["mcp_servers"])

    def test_room_config_stays_on_the_local_model(self):
        self.provider.write_text(json.dumps({"model": {"provider": "openrouter", "default": "unconfigured"}}))
        model, fallback = self.write(room="Kitchen", local_model="qwen")
        saved = self.saved()
        self.assertEqual(model["default"], "qwen")
        self.assertEqual(fallback, [])
        self.assertEqual(saved["platform_toolsets"]["api_server"], launch.ROOM_PLATFORM_TOOLSETS)
        self.assertIn("skills", saved["agent"]["disabled_toolsets"])
        self.assertIn("127.0.0.1:11434/v1", saved["model"]["base_url"])
