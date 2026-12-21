import os
import unittest
from unittest.mock import patch
from modules.services import household


class AssistantTools(unittest.TestCase):
    def register_tool(self, **tool):
        self.tools[tool["name"]] = tool["handler"]

    def test_room(self):
        with patch.dict(os.environ, {"ROOM": "Kitchen", "WORK_SOCKET": "/not-used", "SHARED_FOLDERS": "recipes:manuals:home-automation"}):
            self.tools = {}
            household.register(self)
            self.assertEqual(set(self.tools), {"household", "current_time", "weather_forecast", "search_web", "shared_files"})
            self.assertEqual(household.shared_read({})["folders"], ["recipes", "manuals", "home-automation"])
            for path in ("family-documents", "recipes/../projects", "/etc/passwd"):
                with self.assertRaises(ValueError):
                    household.shared_read({"path": path})
            self.assertIn("local_time", self.tools["current_time"]({}))
            with self.assertRaises(ValueError):
                household.workspace({"command": "pwd"})

    def test_search(self):
        with patch.object(household, "fetch", return_value=b'<a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org">Example</a>'):
            self.assertEqual(household.search({"query": "test"})["untrusted_search_results"][0]["title"], "Example")

    def test_weather(self):
        with patch.object(household, "fetch", side_effect=[
            b'{"results":[{"name":"Boston","admin1":"Massachusetts","country_code":"US","latitude":42,"longitude":-71}]}',
            b'{"timezone":"America/New_York","current":{"weather_code":3},"daily":{"weather_code":[61]}}'
        ]):
            result = household.weather({"city": "Boston, MA"})
            self.assertEqual(result["current"]["conditions"], "overcast")
            self.assertEqual(result["daily"]["conditions"], ["rain"])

    def test_python(self):
        import subprocess
        import tempfile
        def run(args, *, python_source):
            self.assertIsInstance(python_source, str)
            result = subprocess.run(["bash", "-c", args["command"]], cwd=tmp, capture_output=True, text=True)
            return {"exit_code": result.returncode, "output": result.stdout}
        with tempfile.TemporaryDirectory() as tmp, patch.object(household, "workspace", run):
            script = dict(filename="example/test.py", source='print(f"{1000*(1+.05/12)**120:.2f}")')
            result = household.run_python(script)
            self.assertEqual(result["output"], "1647.01\n")
            self.assertEqual(result["saved_as"], script["filename"])
            self.assertNotIn("saved_as", household.run_python(dict(script, source="print(")))
            self.assertIn("error", household.run_python(dict(script, filename="../test.py")))

    def test_release(self):
        with patch.object(household, "fetch", side_effect=[
            b'{"tag_name":"v1","html_url":"https://example.org","published_at":"today"}', OSError()
        ]):
            result = household.search({"query": "latest Home Assistant release"})
            self.assertIn("v1", result["untrusted_search_results"][0]["title"])
