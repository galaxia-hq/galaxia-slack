"""Slack, for the Slack app's own tests: FakeSlack, in client.Client's shape -- a channel (#paper-deadline, with a
message of Leo Park's an hour old) and a DM with Maya Chen, and what was posted. The unit tests make the backend with
it (make_client); its browser tests have its process make it in Client's place (SLACK_FAKE, backend.py's FAKE_ENV:
"<this file>:FakeSlack")."""
import os
import sys
import time

FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if FOLDER not in sys.path:
    sys.path.insert(0, FOLDER)                     # the app's modules by name, as galaxia_app.run imports them

import backend as be  # noqa: E402

ME, MAYA, LEO = "UME", "UMAYA", "ULEO"


def ts_ago(seconds: float) -> str:
    return f"{time.time() - seconds:.6f}"


def full(m: dict) -> dict:
    """A message as client.Client gives it (history, replies): every field, from Slack's few."""
    return be.slack.message(m, ME)


class FakeSlack:
    """Slack, as client.Client gives it: a channel and a DM with old messages, and what was posted."""

    made = []
    grant = None               # the token's permissions (None: all the app uses)

    def __init__(self, user_token, app_token=""):
        self.user_token, self.app_token = user_token, app_token
        self.me = ME
        self.convs = [{"id": "C1", "kind": "channel", "name": "paper-deadline", "user": "", "members": [],
                       "topic": "Camera-ready Fri"},
                      {"id": "D1", "kind": "im", "name": "", "user": MAYA, "members": [], "topic": ""}]
        self.people = [{"id": ME, "name": "sep", "real_name": "Sep", "bot": False, "handle": "sep"},
                       {"id": MAYA, "name": "maya", "real_name": "Maya Chen", "bot": False, "handle": "maya",
                        "image": "https://avatars.example/maya.png", "status": {"emoji": ":palm_tree:", "text": "Away",
                                                                               "until": 0}, "tz": "Europe/Berlin"},
                       {"id": LEO, "name": "leo", "real_name": "Leo Park", "bot": False, "handle": "lpark"}]
        old = ts_ago(3600)
        self.msgs = {"C1": [{"ts": old, "user": LEO, "text": "Added the citations.", "thread_ts": "", "reply_count": 0,
                             "latest_reply": "", "edited": False, "subtype": ""}], "D1": []}
        self.threads = {}
        self.posted = []
        self.on_event = None
        self.closed = False
        self.extra = {}            # conversations.info for ones not listed
        self.cursors = {}          # the user's read cursors in Slack's own app
        self.asked_read = []
        self.hits = None           # search's hits, for recent() (None: its default)
        self.followed = {}         # (conversation, thread) -> [subscribed, last_read], as Slack keeps them
        self.asked_thread = []
        self.not_there = set()     # conversations conversations.info can't find
        self.others = {"USLACK": {"id": "USLACK", "name": "slack", "real_name": "Slack", "bot": True}}   # users.info only
        self.asked_user = []
        self.asked_history = []
        self.updated, self.deleted, self.waiting = [], [], []
        self.reacted, self.downloads, self.uploads, self.marked = [], [], [], []
        self.files, self.blobs = {}, {}
        self.granted = set(be.NEEDED if FakeSlack.grant is None else FakeSlack.grant)
        FakeSlack.made.append(self)

    def who(self):
        return {"user_id": ME, "user": "sep", "team": "Lab", "team_id": "T1", "url": "https://lab.slack.com/",
                "scopes": sorted(self.granted)}

    def conversations(self):
        return [dict(c) for c in self.convs]

    def conversation(self, cid):
        return next((dict(c) for c in self.convs if c["id"] == cid), self.extra.get(cid))

    def users(self):
        return [dict(u) for u in self.people]

    def history(self, cid, latest="", limit=50, oldest=""):
        self.asked_history.append(cid)
        got = [m for m in self.msgs.get(cid, []) if (not latest or float(m["ts"]) < float(latest))
               and (not oldest or float(m["ts"]) > float(oldest))]
        got.sort(key=lambda m: -float(m["ts"]))
        if oldest and not latest:                       # as Slack does: the OLDEST `limit` after `oldest`
            return [dict(m) for m in got[-limit:]], len(got) > limit
        return [dict(m) for m in got[:limit]], len(got) > limit

    def replies(self, cid, ts, limit=200):
        parent = next((m for m in self.msgs.get(cid, []) if m["ts"] == ts), None)
        return ([dict(parent)] if parent else []) + [dict(m) for m in self.threads.get((cid, ts), [])]

    def post(self, cid, text, thread_ts="", broadcast=False):
        ts = f"{time.time():.6f}"
        self.posted.append({"channel": cid, "text": text, "thread_ts": thread_ts, "broadcast": broadcast, "ts": ts})
        return {"ts": ts, "user": ME, "text": text, "thread_ts": thread_ts, "reply_count": 0, "latest_reply": "",
                "edited": False, "subtype": "thread_broadcast" if (thread_ts and broadcast) else ""}

    def search(self, query, limit=20):
        if "citation" in query:
            return [{"channel": "C1", "channel_name": "paper-deadline", "ts": self.msgs["C1"][0]["ts"], "user": LEO,
                     "username": "leo", "text": "Added the citations.", "permalink": "", "thread_ts": ""}]
        if "budget" in query:
            return [{"channel": "C0OPS7777", "channel_name": "ops", "ts": "300.000003", "user": MAYA, "username": "maya",
                     "text": "The budget\nis in.", "permalink": "", "thread_ts": "200.000002"}]
        return []

    def recent(self, after, pages=3):
        self.recent_after, self.recent_pages = after, pages
        if self.hits is not None:
            return [dict(h) for h in self.hits]
        return [{"channel": "D1", "ts": ts_ago(600), "thread_ts": ""}, {"channel": "CNOTMINE", "ts": ts_ago(60), "thread_ts": ""}]

    def thread_state(self, cid, ts):
        self.asked_thread.append((cid, ts))
        sub, last = self.followed.get((cid, ts), (False, ""))
        return {"subscribed": sub, "last_read": last}

    def last_read(self, cid):
        self.asked_read.append(cid)
        if cid in self.not_there:
            raise be.slack.SlackError("channel_not_found")
        return self.cursors.get(cid, "")

    def user(self, uid):
        self.asked_user.append(uid)
        return dict(self.others[uid]) if uid in self.others else None

    def open_dm(self, user):
        c = {"id": f"D-{user}", "kind": "im", "name": "", "user": user, "members": [], "topic": ""}
        self.convs.append(c)
        return dict(c)

    def update(self, cid, ts, text):
        self.updated.append((cid, ts, text))
        return {"ts": ts, "text": text}

    def delete(self, cid, ts):
        self.deleted.append((cid, ts))

    def permalink(self, cid, ts):
        return f"https://lab.slack.com/archives/{cid}/p{ts.replace('.', '')}"

    def members(self, cid):
        return [ME, MAYA, LEO]

    def schedule(self, cid, text, at, thread_ts=""):
        x = {"id": f"Q{len(self.waiting) + 1}", "channel": cid, "post_at": int(at), "text": text, "thread_ts": thread_ts}
        self.waiting.append(x)
        return dict(x)

    def scheduled(self, cid):
        return [dict(x) for x in self.waiting if x["channel"] == cid]

    def unschedule(self, cid, sid):
        self.waiting = [x for x in self.waiting if x["id"] != sid]

    def react(self, cid, ts, name, on):
        if "reactions:write" not in self.granted:
            raise be.slack.SlackError("missing_scope")
        self.reacted.append((cid, ts, name, on))
        m = next(m for m in self.msgs.get(cid, []) if m["ts"] == ts)
        rs = m.setdefault("reactions", [])
        r = next((r for r in rs if r["name"] == name), None)
        if on and r is None:
            rs.append({"name": name, "count": 1, "users": [ME]})
        elif on and ME not in r["users"]:
            r["users"].append(ME); r["count"] += 1
        elif not on and r is not None and ME in r["users"]:
            r["users"].remove(ME); r["count"] -= 1
            if not r["count"]:
                rs.remove(r)

    def reactions(self, cid, ts):
        m = next(m for m in self.msgs.get(cid, []) if m["ts"] == ts)
        return full({**m, "reactions": m.get("reactions") or []}).get("reactions") or []

    def file(self, fid):
        if fid not in self.files:
            raise be.slack.SlackError("file_not_found")
        return dict(self.files[fid])

    def download(self, url, path, most):
        self.downloads.append(url)
        data, kind = self.blobs[url]
        with open(path, "wb") as f:
            f.write(data)
        return kind

    def upload(self, cid, files, text="", thread_ts=""):
        fid = f"F0UP{len(self.uploads) + 1:04d}X"
        self.uploads.append((cid, [(open(p, "rb").read(), n) for p, n in files], text, thread_ts))
        m = {"ts": f"{time.time():.6f}", "user": ME, "text": text, "thread_ts": thread_ts, "subtype": "file_share",
             "files": [{"id": fid, "name": files[0][1], "mimetype": "text/plain"}]}
        if thread_ts:
            self.threads.setdefault((cid, thread_ts), []).append(m)
        else:
            self.msgs.setdefault(cid, []).append(m)
        return [fid]

    def emoji(self):
        return {"partyparrot": "https://emoji.example/parrot.gif", "parrot": "alias:partyparrot"}

    def mark(self, cid, ts):
        self.marked.append((cid, ts))

    def channels(self):
        return [{"id": "C1", "kind": "channel", "name": "paper-deadline", "user": "", "members": 4, "topic": "", "purpose": "", "member": True},
                {"id": "C0LUNCH42", "kind": "channel", "name": "lunch", "user": "", "members": 12, "topic": "", "purpose": "food", "member": False}]

    def join(self, cid):
        c = {"id": cid, "kind": "channel", "name": "lunch", "user": "", "members": [], "topic": ""}
        self.convs.append(c)
        return dict(c)

    def leave(self, cid):
        self.convs = [c for c in self.convs if c["id"] != cid]

    def pins(self, cid):
        return [full(m) for m in self.msgs.get(cid, [])[:1]]

    def open_group(self, users):
        c = {"id": "G-" + "-".join(users), "kind": "mpim", "name": "mpdm-" + "--".join(users), "user": "",
             "members": [ME, *users], "topic": ""}
        self.convs.append(c)
        return dict(c)

    def listen(self, on_event, on_status):
        self.on_event = on_event
        self.up = True
        on_status("connected")

    def connected(self):
        return getattr(self, "up", False)

    def close(self):
        self.closed = True
        self.up = False
