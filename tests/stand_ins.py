"""GoCD and this machine as stand-ins. `FakeGocd` is the Endpoint's transport: it answers each of GoCD's APIs the plugin
asks at the version it was written for, as GoCD's API reference documents the answers (tests/data holds them, written in
that shape: no GoCD runs here to record them from); a request naming another version finds no API (404, as GoCD
answers), a secured one without the token is refused (401), and every request is kept as it came. `finder` makes the
finder's stand-ins: nothing of this machine is looked at."""
from __future__ import annotations

import json
import re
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
CHANGE = re.compile(r"^/go/api/pipelines/([^/]+)/(schedule|pause|unpause)$")
NOWHERE = {"message": "The url you are trying to reach appears to be incorrect."}  # GoCD's 404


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
    """GoCD's server (the module's docstring): `secured` asks for `token` as a bearer token, `offline` answers nothing
    (nothing listens), `answers` holds a test's own answers by (method, path), given before any other."""

    def __init__(self, token: str = TOKEN, secured: bool = True, offline: bool = False):
        self.token, self.secured, self.offline = token, secured, offline
        self.data = {"/go/api/version": recorded("version.json"), "/go/api/dashboard": recorded("dashboard.json"),
                     "/go/api/agents": recorded("agents.json")}
        self.answers: dict[tuple[str, str], tuple[int, dict, object]] = {}
        self.asked: list[Request] = []
        pipelines = self.data["/go/api/dashboard"]["_embedded"]["pipelines"]
        self.pipelines = {p["name"] for p in pipelines}
        self.paused = {p["name"] for p in pipelines if p["pause_info"]["paused"]}
        self.scheduled: list[str] = []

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
        if self.secured and r.header("authorization") != f"Bearer {self.token}":
            return 401, {"WWW-Authenticate": 'Basic realm="GoCD"'}, {"message": "You are not authenticated!"}
        if r.method == "GET" and r.path in READS:
            if r.header("accept") != f"application/vnd.go.cd.v{READS[r.path]}+json":
                return 404, {}, NOWHERE
            return 200, {}, self.data[r.path]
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
            return 200, {}, {"message": f"Pipeline '{name}' paused successfully."}
        if name not in self.paused:
            return 409, {}, {"message": f"Failed to unpause pipeline '{name}'. Pipeline '{name}' is not paused."}
        self.paused.discard(name)
        return 200, {}, {"message": f"Pipeline '{name}' unpaused successfully."}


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
