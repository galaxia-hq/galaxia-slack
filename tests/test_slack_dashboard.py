"""Slack against a real dashboard (application_layer.testing): its backend a process of its own, on the tests' Slack
(SLACK_FAKE: fake_slack.py's FakeSlack, made in its process in client.Client's place) -- connected from its panel's
route, an agent's draft kept and told to its panels, sent by the user; the app's events in the group; the dashboard's
"line" schedule keeping the line up in its process, no panel open."""
import os
import unittest
import unittest.mock

from application_layer.dashboard import app_schedules
from application_layer.testing import NOW, Dashboard, HomeBase, until

from fake_slack import FOLDER
from galaxia_slack.backend import FAKE_ENV

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_slack.py") + ":FakeSlack"


class DashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        env = unittest.mock.patch.dict(os.environ, {FAKE_ENV: FAKE})
        env.start()
        self.addCleanup(env.stop)
        self.d = Dashboard(apps=[FOLDER]).within(self)
        self.inst = self.d.open("slack", "g")

    def ask(self, method, path, body=None):
        status, got, _ = self.d.app_ask("slack", self.inst, method, path, body)
        self.assertLess(status, 400, got)
        return got

    def test_connected_a_draft_kept_told_to_its_panels_and_sent_by_the_user(self):
        self.d.host.attach("g", self.inst.id, "c2")                            # an agent working with Slack
        sub, leave = self.d.host.subscribe("slack", self.inst, [])               # a panel open
        self.addCleanup(leave)
        got = self.ask("POST", "connect", {"user_token": "xoxp-1", "app_token": "xapp-1", "wait": True})
        self.assertEqual(got["setup"]["status"], "connected")
        state = self.ask("GET", "state")
        self.assertEqual({c["label"] for c in state["conversations"]}, {"#paper-deadline", "DM with Maya Chen"})
        made = self.d.post("/api/apps/call", {"app": "slack", "gatherer": "g", "instance": self.inst.id,
                                              "tool": "draft", "args": {"conversation": "#paper-deadline",
                                                                        "text": "Thanks, Leo!"}})
        self.assertFalse(made["isError"], made)
        (draft,) = self.ask("GET", "state")["drafts"]
        self.assertEqual((draft["text"], draft["label"]), ("Thanks, Leo!", "#paper-deadline"))
        told = []
        self.assertTrue(until(lambda: told.append(sub.queue.get(timeout=5)) or any(
            k == "message" and v.get("kind") == "draft" for k, v in told), 10))
        sent = self.ask("POST", "draft", {"id": draft["id"], "action": "send"})["draft"]
        self.assertEqual(sent["status"], "sent")
        history = self.ask("GET", "history?conversation=C1")
        self.assertIn("Thanks, Leo!", [m["text"] for m in history["messages"]])
        def recorded():                                                      # the app's events, in the group
            self.d.host.flush()
            return [e["type"] for e in self.d.host.read("slack", self.inst, ["slack.drafted", "slack.sent"])]
        self.assertTrue(until(lambda: recorded() == ["slack.drafted", "slack.sent"], 10), recorded())

    def test_a_file_the_panel_shares_reaches_its_process_as_its_bytes_and_the_manifest_as_its_text(self):
        self.ask("POST", "connect", {"user_token": "xoxp-1", "app_token": "xapp-1", "wait": True})
        status, got, _ = self.d.app_ask("slack", self.inst, "POST", "upload?name=../plan.txt", b"\x00plan\xff",
                                        headers={"Content-Type": "application/octet-stream"})
        self.assertEqual((status, got["name"], got["size"]), (200, "plan.txt", 6))          # (not JSON: a raw route)
        status, text, headers = self.d.app_ask("slack", self.inst, "GET", "manifest")
        with open(os.path.join(FOLDER, "slack_app_manifest.json"), "rb") as fh:
            self.assertEqual((status, text), (200, fh.read()))                              # as written, to paste
        self.assertTrue(headers.get("content-type", "").startswith("text/plain"))

    def test_the_line_schedule_keeps_the_line_up_in_its_process_with_no_panel_open(self):
        self.ask("POST", "connect", {"user_token": "xoxp-1", "app_token": "xapp-1", "wait": True})
        state = os.path.join(self.tmp.name, "schedules.json")
        s = app_schedules.Schedules(self.d.host, path=state, clock=lambda: NOW, threads=False, gatherers=lambda: ["g"])
        s.tick(NOW)                                                              # first seen: from its next time on
        self.assertIn("slack/line", s.tick(NOW + 61))
        self.assertTrue(s.state["slack/line"]["last"]["ok"], s.state["slack/line"])
        self.assertEqual(self.ask("GET", "state")["setup"]["status"], "connected")


if __name__ == "__main__":
    unittest.main()
