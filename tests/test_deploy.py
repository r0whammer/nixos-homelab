"""Exercise the deploy transaction with fake activation and a throwaway checkout."""
import os
from pathlib import Path
import subprocess as sp
import tempfile
import unittest


class Deploy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/healthcheck.sh").write_text('echo health >> "$LOG"\nexit "$HEALTH"\n')
        self.log = self.base / "log"
        self.env = dict(os.environ, LOG=str(self.log), PATH=f"{self.base}:{os.environ['PATH']}",
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        for cmd in [["init", "-q"], ["add", "."],
                    ["-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "fixture"]]:
            sp.run(["git", *cmd], cwd=self.repo, check=True, env=self.env)
        for name in ["nix-env", "systemd-run", "systemctl", "nix", "new/bin/switch-to-configuration",
                     "previous/bin/switch-to-configuration"]:
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#!/bin/sh\necho "' + name + ' $*" >> "$LOG"\n' +
                            (f'if [ "$1" = build ]; then echo {self.base}/new; fi\n' if name == "nix" else 'exit 0\n'))
            path.chmod(0o700)
        for file in ["machine.json", "hardware-configuration.nix"]:
            (self.base / file).write_text("fixture")
        common = self.base / "common"
        common.write_text(f'set -euo pipefail\nmachine={self.base}/machine.json\n'
                          'fail() { exit 12; }\nlock_operations() { :; }\n')
        script = (Path(__file__).parents[1] / "scripts/deploy.sh").read_text()
        self.script = self.base / "deploy.sh"
        self.script.write_text(script.replace("/etc/nixos/scripts/common.sh", str(common))
                               .replace("/etc/homelab", str(self.base))
                               .replace("/run/current-system", str(self.base / "previous"))
                               .replace("/nix/var/nix/profiles/system", str(self.base / "profile"))
                               .replace("/var/tmp", str(self.base)))

    def deploy(self, health):
        return sp.run(["bash", self.script, "--local"], cwd=self.repo,
                      stdin=sp.DEVNULL, capture_output=True, text=True,
                      env=dict(self.env, HEALTH=str(health), SSH_CONNECTION=""))

    def test_health_gates_persistence(self):
        result = self.deploy(0)
        self.assertEqual(result.returncode, 0, result.stderr)
        log = self.log.read_text()
        self.assertLess(log.index("new/bin/switch-to-configuration test"), log.index("health"))
        self.assertLess(log.index("health"), log.index("new/bin/switch-to-configuration switch"))

    def test_failed_health_rolls_back(self):
        self.assertNotEqual(self.deploy(1).returncode, 0)
        log = self.log.read_text()
        self.assertIn("previous/bin/switch-to-configuration switch", log)
        self.assertNotIn("new/bin/switch-to-configuration switch", log)

    def test_dirty_tree_aborts_before_build(self):
        (self.repo / "untracked").touch()
        self.assertEqual(self.deploy(0).returncode, 12)
        self.assertFalse(self.log.exists())
