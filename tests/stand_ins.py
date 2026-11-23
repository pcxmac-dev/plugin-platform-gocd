"""GoCD and this machine as stand-ins. `FakeGocd` is the Endpoint's transport: it answers each of GoCD's APIs the plugin
asks at the version it was written for, as GoCD's API reference documents the answers (tests/data holds them, written in
that shape: no GoCD runs here to record them from), and lets in whom GoCD's own filters let in: its version to anyone;
a secured one refuses every other ask without the token, and a wrong token on any (401); one without security refuses
any token, its version's ask too (401, in GoCD's words). A request naming another version finds no API (404, as GoCD
answers), and every request is kept as it came. `finder` makes the finder's stand-ins: nothing of this machine is
looked at."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from liminal_libs.apps import EnvironmentLogin
from liminal_libs.machines.endpoint import Reply

from plugin_platform_gocd import GocdPlugin
from plugin_platform_gocd.finders import Finder

DATA = Path(__file__).parent / "data"
TOKEN = "gocd-pat-7f3c9a1e5b2d4c6a8e0f1a2b3c4d5e6f"  # a stand-in's personal access token
URL = "http://127.0.0.1:8153/go"
READS = {"/go/api/version": 1, "/go/api/dashboard": 4, "/go/api/agents": 7}  # each read's path and its version
ANYONE = {"/go/api/version"}  # what GoCD answers whoever asks (its AuthorizeFilterChain's allowAllAccessFilter)
CHANGE = re.compile(r"^/go/api/pipelines/([^/]+)/(schedule|pause|unpause)$")
NOWHERE = {"message": "The url you are trying to reach appears to be incorrect."}  # GoCD's 404
NOT_SIGNED_IN = {"message": "You are not authenticated!"}  # a secured GoCD's 401 to an ask without credentials
BAD_TOKEN = {"message": "Invalid Personal Access Token."}  # its 401 to a token it does not know
# a GoCD without security, to any bearer token (its AccessTokenAuthenticationFilter), on every API
UNSECURED = {"message": "Bearer authentication credentials are not required, since security has been disabled on this "
                        "server."}


def recorded(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@dataclass
class Request:
    """A request as GoCD got it: its method, address, headers (by lowercased name) and body."""

    method: str
    url: str
    headers: dict
    body: bytes | None

    @property
    def path(self) -> str:
        return urlsplit(self.url).path

    @property
    def host(self) -> str:
        return urlsplit(self.url).netloc

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "")

    @property
    def json(self):
        return json.loads(self.body) if self.body else None


class FakeGocd:
    """GoCD's server (the module's docstring): `secured` asks for `token` as a bearer token (its version excepted),
    else takes none; `offline` answers nothing (nothing listens); `answers` holds a test's own answers by (method,
    path), given before any other."""

    def __init__(self, token: str = TOKEN, secured: bool = True, offline: bool = False):
        self.token, self.secured, self.offline = token, secured, offline
        self.data = {"/go/api/version": recorded("version.json"), "/go/api/dashboard": recorded("dashboard.json"),
                     "/go/api/agents": recorded("agents.json")}
        self.answers: dict[tuple[str, str], tuple[int, dict, object]] = {}
        self.asked: list[Request] = []
        pipelines = self.data["/go/api/dashboard"]["_embedded"]["pipelines"]
        self.pipelines = {p["name"] for p in pipelines}
        self.paused = {p["name"] for p in pipelines if p["pause_info"]["paused"]}
        self.causes: dict[str, str] = {}  # a pause's cause by pipeline, as the changes gave it
        self.scheduled: list[str] = []

    def dashboard(self) -> dict:
        """The dashboard as GoCD shows it now: each pipeline paused or not as the changes left it (by admin, the
        token's user, with the cause given)."""
        data = self.data["/go/api/dashboard"]
        pipelines = data["_embedded"]["pipelines"]

        def now(p: dict) -> dict:
            paused = p["name"] in self.paused
            if paused == bool(p["pause_info"]["paused"]):
                return p
            info = {"paused": paused, "paused_by": "admin" if paused else None,
                    "pause_reason": self.causes.get(p["name"]) if paused else None,
                    "paused_at": "2026-11-23T10:00:00Z" if paused else None}
            return {**p, "pause_info": info}

        return {**data, "_embedded": {**data["_embedded"], "pipelines": [now(p) for p in pipelines]}}

    def __call__(self, method, url, headers, body, timeout, stream):
        request = Request(method, url, {str(k).lower(): str(v) for k, v in headers.items()}, body)
        self.asked.append(request)
        if self.offline:
            raise ConnectionRefusedError(10061, "No connection could be made because the target machine actively "
                                                "refused it")
        status, extra, payload = self._answer(request)
        version = READS.get(request.path, 1)
        out = {"Content-Type": f"application/vnd.go.cd.v{version}+json; charset=utf-8", **extra}
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        return Reply(status, out, [data], lambda: None)

    def _answer(self, r: Request) -> tuple[int, dict, object]:
        if (r.method, r.path) in self.answers:
            return self.answers[(r.method, r.path)]
        bearer = r.header("authorization")
        if bearer and not self.secured:
            return 401, {}, UNSECURED
        if self.secured and bearer and bearer != f"Bearer {self.token}":
            return 401, {}, BAD_TOKEN
        if self.secured and not bearer and not (r.method == "GET" and r.path in ANYONE):
            return 401, {"WWW-Authenticate": 'Basic realm="GoCD"'}, NOT_SIGNED_IN
        if r.method == "GET" and r.path in READS:
            if r.header("accept") != f"application/vnd.go.cd.v{READS[r.path]}+json":
                return 404, {}, NOWHERE
            return 200, {}, self.dashboard() if r.path == "/go/api/dashboard" else self.data[r.path]
        found = CHANGE.match(r.path)
        if r.method != "POST" or not found or r.header("accept") != "application/vnd.go.cd.v1+json":
            return 404, {}, NOWHERE
        if r.header("x-gocd-confirm") != "true":
            return 400, {}, {"message": "Missing required header 'X-GoCD-Confirm' with value 'true'"}
        name, change = found.groups()
        if name not in self.pipelines:
            return 404, {}, {"message": f"Pipeline '{name}' not found."}
        if change == "schedule":
            if name in self.paused:
                return 409, {}, {"message": f"Failed to trigger pipeline [{name}] {{ Pipeline [{name}] is paused }}"}
            self.scheduled.append(name)
            return 202, {}, {"message": f"Request to schedule pipeline {name} accepted"}
        if change == "pause":
            if name in self.paused:
                return 409, {}, {"message": f"Failed to pause pipeline '{name}'. Pipeline '{name}' is already paused."}
            self.paused.add(name)
            self.causes[name] = (r.json or {}).get("pause_cause", "")
            return 200, {}, {"message": f"Pipeline '{name}' paused successfully."}
        if name not in self.paused:
            return 409, {}, {"message": f"Failed to unpause pipeline '{name}'. Pipeline '{name}' is not paused."}
        self.paused.discard(name)
        return 200, {}, {"message": f"Pipeline '{name}' unpaused successfully."}


class Held(FakeGocd):
    """GoCD whose next dashboard answer, while `holding`, is made and then held until `released`: `reached` says it
    is held. A test of two asks at once orders them by these, never by luck (or a sleep)."""

    def __init__(self, holding: bool = True, **kw):
        super().__init__(**kw)
        self.holding = holding
        self.reached, self.released = threading.Event(), threading.Event()

    def __call__(self, method, url, headers, body, timeout, stream):
        reply = super().__call__(method, url, headers, body, timeout, stream)
        if self.holding and method == "GET" and url.endswith("/api/dashboard"):
            self.holding = False
            self.reached.set()
            self.released.wait(10)
        return reply


def raising(error: BaseException):
    """A transport that raises what the requests package would (an untrusted certificate, a name not found)."""
    def transport(method, url, headers, body, timeout, stream):
        raise error
    return transport


class Clock:
    """A clock a test moves on (the plugin's monotonic one)."""

    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def finder(system: str = "windows", files=(), reads=None, service=None, env=None) -> Finder:
    """The finder's stand-ins: the paths that are there, the small files' texts (by path), the service manager's
    answer by service name (None: no such service), the variables naming Program Files."""
    there = set(files)
    texts = dict(reads or {})
    return Finder(system=system, env={"ProgramFiles": r"C:\Program Files"} if env is None else env,
                  exists=lambda path: path in there or path in texts, read=texts.get,
                  service=service or (lambda name: None))


def plugin(gocd: FakeGocd | None = None, env=None, found: Finder | None = None, clock=None) -> GocdPlugin:
    """The plugin as the platform attaches it, its login a stand-in's (GOCD_TOKEN set unless `env` says otherwise),
    nothing installed here unless `found` says so."""
    p = GocdPlugin(finder=found or finder(), transport=gocd if gocd is not None else FakeGocd(), clock=clock)
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": TOKEN} if env is None else dict(env))
    return p
