import os
import unittest
from unittest.mock import patch
from modules.services import household


class AssistantTools(unittest.TestCase):
    def register_tool(self, **tool):
        self.tools[tool["name"]] = tool["handler"]

    def test_room(self):
        with patch.dict(os.environ, {"ROOM": "Kitchen", "WORK_SOCKET": "/not-used"}):
            self.tools = {}
            household.register(self)
            self.assertEqual(set(self.tools), {"household", "current_time", "weather_forecast", "search_web"})
            self.assertIn("local_time", self.tools["current_time"]({}))
            with self.assertRaises(ValueError):
                household.workspace({"command": "pwd"})

    def test_search(self):
        with patch.object(household, "fetch", return_value=b"<rss><channel><item><title>Example</title></item></channel></rss>"):
            self.assertEqual(household.search({"query": "test"})["untrusted_search_results"][0]["title"], "Example")

    def test_weather(self):
        with patch.object(household, "fetch", side_effect=[
            b'{"results":[{"name":"Boston","admin1":"Massachusetts","latitude":42,"longitude":-71}]}',
            b'{"timezone":"America/New_York","current":{"weather_code":3},"daily":{"weather_code":[61]}}'
        ]):
            result = household.weather({"city": "Boston", "region": "Massachusetts"})
            self.assertEqual(result["current"]["conditions"], "overcast")
            self.assertEqual(result["daily"]["conditions"], ["rain"])
