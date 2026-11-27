"""GoCD's REST API as the plugin asks it (its reference: https://api.gocd.org/current/), through the library's
Endpoint (liminal-libs 1.62.0, machines/endpoint.py): plain http to this machine alone (https anywhere else), no
redirect followed (GoCD answers at GOCD_URL or not at all: a redirect is said, with where it pointed, and that address
is never asked), every answer read under a bound and a wait, and the token sent as a bearer token (Authorization:
Bearer) to the asks that need a user alone, taken out of every word an error says before any is cut.

GoCD versions each of its APIs by the Accept header, application/vnd.go.cd.vN+json, and a server without the version
asked answers as though the API were not there (404). The plugin was written for these (VERSIONS):

    GET  /api/version                     v1  the server's version, which GoCD gives anyone: asked without the
                                              token, so the token goes nowhere before GoCD has answered as GoCD
    GET  /api/dashboard                   v4  the pipelines of the user's Default dashboard view: each one's group,
                                              whether it is paused or locked, its latest run and that run's stages;
                                              the first ask that needs a user, so its answer says whether GoCD lets
                                              the plugin in (a 202 while GoCD still builds it, after it starts)
    GET  /api/agents                      v7  every agent: its host, its system, its state and what it builds
    POST /api/pipelines/{name}/schedule   v1  a run of the pipeline now, as GoCD's own Trigger
    POST /api/pipelines/{name}/pause      v1  the pipeline paused, its cause given ({"pause_cause": ...})
    POST /api/pipelines/{name}/unpause    v1  the pipeline unpaused

Every POST says X-GoCD-Confirm: true, GoCD's guard against a request a page was led to send. Each request is sent once
(a read that failed is the next Read again's to repeat; a change that got no answer may have been done), and `note` is
told what each came to, for the plugin's api_facts. What GoCD says of an API version it means to retire (its
X-GoCD-API-* headers) is kept beside the answer (`notes_of`). A GoCD without security takes no token: it refuses any,
on every API (401: "... since security has been disabled on this server"), which GocdError.unsecured says."""
from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from liminal_libs.machines.endpoint import MOST, OK, Endpoint, EndpointError, parse_address
from liminal_libs.machines.rest import Answer, scrub
from liminal_libs.machines.world import size_words

ACCEPT = "application/vnd.go.cd.v{}+json"
VERSIONS = {"version": 1, "dashboard": 4, "agents": 7, "pipelines": 1}  # the version of each API the plugin asks for
TITLES = {"version": "Version", "dashboard": "Dashboard", "agents": "Agents", "pipelines": "Pipelines"}  # GoCD's names
READS = {"version": "/api/version", "dashboard": "/api/dashboard", "agents": "/api/agents"}  # under GOCD_URL's /go
ANYONE = ("version",)  # the reads GoCD answers whoever asks: sent without the token
CHANGES = ("schedule", "pause", "unpause")  # POST /api/pipelines/{name}/{change}
CONFIRM = {"X-GoCD-Confirm": "true"}
REDIRECTS = (301, 302, 303, 307, 308)
LOOK_S = 5.0  # seconds a read waits for GoCD: a page's look is short
CHANGE_S = 20.0  # seconds a change waits: GoCD may look at a pipeline's materials before it answers
AGENT = "Liminal platform plugin (GoCD)"  # a fixed name: nothing of the user's, nothing of the machine's
# a pipeline's name as GoCD allows it: letters, digits, _, - and ., not starting with a ., 255 characters at most
# (matched whole, fullmatch: nothing after it, not even a line break)
PIPELINE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,254}")
MAX_CAUSE = 255  # characters of a pause's cause
NOTED = "x-gocd-api-"  # the headers GoCD says an API version's retirement in
SHOWN = 200  # characters of an address said
# bytes read of the dashboard's answer at most: the library's MOST (4 MB) is a GoCD of about a thousand pipelines, this
# about four times as many; the answer is let go once read, only its pipelines kept
DASHBOARD_MOST = 16 << 20
NO_SECURITY = "security has been disabled"  # GoCD's words as it refuses a token it takes none of (no security)


class GocdError(Exception):
    """An ask of GoCD that failed, in words that never hold the token. `status`: the answer's HTTP status (0: none
    came); `kind`: "offline" (no answer came), "redirect" (sent elsewhere: not followed), "refused" (401 or 403: who
    asked is not let in), "missing" (404: no such API at this address, or not at the version asked), "conflict" (409:
    GoCD will not, as things are), "loading" (202: GoCD still builds its dashboard, after it starts), "answer" (what
    answered is no answer of GoCD's) or "http" (any other status)."""

    def __init__(self, message: str, status: int = 0, kind: str = "http"):
        super().__init__(message)
        self.status = status
        self.kind = kind

    @property
    def unsecured(self) -> bool:
        """GoCD's own word that it has no security set up, so it takes no token: its 401 to a bearer token ("Bearer
        authentication credentials are not required, since security has been disabled on this server.")."""
        return self.status == 401 and NO_SECURITY in str(self).lower()

    @property
    def past_sign_in(self) -> bool:
        """Whether GoCD itself answered the ask past its sign-in, whatever else went wrong: any status of its own
        below 500 but a refusal (401, 403) and a redirect. Not when no answer came, nor a 5xx (a proxy's, perhaps)."""
        return 0 < self.status < 500 and self.kind not in ("refused", "redirect")


def kind_of(status: int) -> str:
    """A failed ask's kind by its status (GocdError's words)."""
    return ("offline" if status == 0 else "refused" if status in (401, 403) else "missing" if status == 404
            else "conflict" if status == 409 else "http")


def shown(url: str) -> str:
    """An address as the page says it: its scheme, host, port and path; never a user, a password, a query or a
    fragment."""
    try:
        parts = urlsplit(str(url))
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        return "an address that is none"
    where = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{where}{port}{parts.path}"[:SHOWN] if parts.scheme and host else parts.path[:SHOWN] or "/"


class Server:
    """GoCD's API at `base` (an address settings.address made), asked with `token` as a bearer token, when there is
    one, by every ask but those GoCD answers anyone (ANYONE: its version). `transport` is the Endpoint's (a test's
    stand-in GoCD); `note(lead, status, seconds, error)` is told what each request came to. Making one sends
    nothing."""

    def __init__(self, base: str, token: str = "", *, transport: Callable | None = None,
                 note: Callable | None = None, look_s: float = LOOK_S, change_s: float = CHANGE_S):
        self.base = base
        self._token = token
        self._transport = transport
        self._note = note
        self._look, self._change = look_s, change_s
        _, _, _, self.prefix = parse_address(base, 0)

    def __repr__(self) -> str:
        return f"<GoCD at {self.base}>"  # never its token

    @property
    def _secrets(self) -> tuple[str, ...]:
        """What is taken out of every word said: the token, and the token as a server or a proxy that changes its
        case says it back (the Endpoint's own three)."""
        t = self._token
        return tuple(dict.fromkeys((t, t.lower(), t.upper()))) if t else ()

    def read(self, api: str) -> Answer:
        """One of GoCD's reads (READS: version, dashboard, agents), its answer when GoCD gives one; GocdError in words
        otherwise. The version is asked without the token (GoCD gives it anyone); the dashboard is read up to
        DASHBOARD_MOST bytes, and its 202, GoCD still building it after it starts, is a GocdError of its own
        ("loading") in GoCD's words."""
        path = READS[api]
        answer = self._ask(api, "GET", path, signed=api not in ANYONE,
                           most=DASHBOARD_MOST if api == "dashboard" else MOST)
        if api == "dashboard" and answer.status == 202:
            said = message_of(answer.data) or "no words came back"
            raise GocdError(scrub(f"GET {self.prefix}{path}: HTTP 202: {said} (GoCD is still building its dashboard, "
                                  "as it does once after it starts: Read again asks it once more)", self._secrets),
                            202, "loading")
        return answer

    def change(self, change: str, pipeline: str, cause: str = "") -> Answer:
        """One of a pipeline's changes (CHANGES), sent once with X-GoCD-Confirm: a pause with its cause as its body;
        ValueError, nothing sent, for a change or a pipeline's name that is none."""
        if change not in CHANGES:
            raise ValueError(f"a pipeline is scheduled, paused or unpaused, not {str(change)[:40]!r}")
        if not PIPELINE.fullmatch(str(pipeline or "")):
            raise ValueError(f"not a pipeline's name: {str(pipeline)[:80]!r} (letters, digits, _, - and ., not "
                             "starting with a .)")
        body = {"pause_cause": cause} if change == "pause" else None
        return self._ask("pipelines", "POST", f"/api/pipelines/{pipeline}/{change}", json=body, extra=CONFIRM,
                         timeout=self._change)

    def _ask(self, api: str, method: str, path: str, *, json=None, extra: Mapping[str, str] | None = None,
             timeout: float | None = None, signed: bool = True, most: int = MOST) -> Answer:
        at = Endpoint(self.base, key=self._token if signed else "", most=most,
                      headers={"Accept": ACCEPT.format(VERSIONS[api]), **(extra or {})}, timeout=self._look,
                      transport=self._transport, agent=AGENT)
        lead = f"{method} {self.prefix}{path}"
        try:
            answer = at.answer(method, path, json=json, timeout=timeout, ok=OK + REDIRECTS)
        except EndpointError as e:
            self._told(lead, at.seen)
            # the token taken out here too: an ask sent without it may still be answered with it
            raise GocdError(scrub(self._words(api, e, most), self._secrets), e.status, kind_of(e.status)) from None
        self._told(lead, at.seen)
        if answer.status in REDIRECTS:
            where = answer.header("location")
            # the token taken out of where it points before that address is cut: a token cut in two is found nowhere
            target = shown(scrub(urljoin(at.url(path), where), self._secrets)) if where else "an address it did not say"
            raise GocdError(scrub(f"{lead}: HTTP {answer.status}, sending it on to {target}: not followed (GoCD is "
                                  f"asked at {self.base} alone)", self._secrets), answer.status, "redirect")
        return answer

    def _told(self, lead: str, seen: Mapping) -> None:
        if self._note is not None:
            self._note(lead, int(seen.get("status") or 0), float(seen.get("seconds") or 0.0),
                       scrub(str(seen.get("error") or ""), self._secrets))

    @staticmethod
    def _words(api: str, e: EndpointError, most: int = MOST) -> str:
        words = str(e)  # the Endpoint's: the request, then why, the token taken out
        if e.status == 404 and api == "version":
            words += " (no GoCD answers at this address: is GOCD_URL GoCD's own, with its /go?)"
        elif e.status == 404 and api != "pipelines":  # a change's 404 is GoCD's word: no such pipeline
            words += (f" (this GoCD may not have the v{VERSIONS[api]} {TITLES[api]} API the plugin asks for: it is "
                      "older or newer than the GoCD the plugin was written for)")
        elif e.status in OK and size_words(most) in words:  # past the bytes read of one answer (the Endpoint's words)
            words += (f" (this GoCD's {TITLES[api].lower()} is larger than the {size_words(most)} the plugin reads of "
                      "it: GoCD's own page shows it)")
        return words


def message_of(data) -> str:
    """The message an answer of GoCD's says ({"message": ...}) on one line, 300 characters at most; "" for none."""
    message = data.get("message") if isinstance(data, Mapping) else None
    return " ".join(message.split())[:300] if isinstance(message, str) else ""


def notes_of(answer: Answer) -> tuple[tuple[str, str], ...]:
    """What GoCD said of the API version asked, beside its answer: its X-GoCD-API-* headers (a version deprecated in a
    release, removed in another, where to read of it), as given."""
    return tuple((name, str(value)[:SHOWN]) for name, value in sorted(answer.headers.items()) if name.startswith(NOTED))


# -- what the answers say ------------------------------------------------------------------------------------------
def _dict(value) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _text(value, most: int = 120) -> str:
    """A field's words (a string, or a number as GoCD writes some), on one line and cut at `most`; "" for none."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return " ".join(str(value).split())[:most]


def _flag(value) -> bool | None:
    """A yes or no GoCD gives (can_operate, can_pause); None where it gives none (an older GoCD)."""
    return value if isinstance(value, bool) else None


def moment(value) -> datetime | None:
    """A time as GoCD's answers give one (ISO 8601 with its Z for UTC, or milliseconds since 1970), aware; None for
    none."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        return None
    if text[-1] in "Zz":
        text = text[:-1] + "+00:00"
    try:
        found = datetime.fromisoformat(text)
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def version_of(data) -> dict:
    """The server's version as /api/version says it: {"version", "build", "sha", "full"}; GocdError when what
    answered says none (it is no GoCD's answer)."""
    d = _dict(data)
    version = _text(d.get("version"), 40)
    if not version:
        raise GocdError("what answered at /api/version says no version: it is no GoCD's answer", 200, "answer")
    return {"version": version, "build": _text(d.get("build_number"), 40), "sha": _text(d.get("git_sha"), 64)[:12],
            "full": _text(d.get("full_version"))}


def version_words(v: dict) -> str:
    """A version as the page says it: 25.3.0 (build 20532, 1f2e3d4c5b6a)."""
    extra = ", ".join(x for x in (f"build {v['build']}" if v.get("build") else "", v.get("sha") or "") if x)
    return f"{v['version']} ({extra})" if extra else v["version"]


@dataclass(frozen=True)
class Stage:
    """A stage of a run, as the dashboard says it: its name, its status (GoCD's word: Building, Failing, Passed, Failed,
    Cancelled, or Unknown for one not run) and its run's counter."""

    name: str
    status: str
    counter: str = ""


@dataclass(frozen=True)
class Run:
    """A pipeline's run (GoCD's pipeline instance): its label, its counter, what triggered it, when it was scheduled,
    its stages in order."""

    label: str
    counter: int
    triggered_by: str
    scheduled: datetime | None
    stages: tuple[Stage, ...]

    @property
    def state(self) -> str:
        """The run's state in a word: Building or Failing while a stage runs, else Failed or Cancelled where a stage
        did, Waiting where those that ran passed and a later one has not run (a manual stage, say), Passed when all
        did, Scheduled when none has run yet."""
        ran = [s.status for s in self.stages if s.status and s.status != "Unknown"]
        if not ran:
            return "Scheduled"
        for word in ("Building", "Failing", "Failed", "Cancelled"):
            if word in ran:
                return word
        return "Waiting" if len(ran) < len(self.stages) else "Passed"


@dataclass(frozen=True)
class Pipeline:
    """A pipeline as the dashboard says it: its name and group, whether it is paused (by whom, why) or locked, whether
    the user may run it and pause it (None where GoCD does not say), and its latest run (None: never run)."""

    name: str
    group: str = ""
    paused: bool = False
    paused_by: str = ""
    pause_reason: str = ""
    locked: bool = False
    can_operate: bool | None = None
    can_pause: bool | None = None
    run: Run | None = None

    @property
    def state(self) -> str:
        return "Paused" if self.paused else self.run.state if self.run else "Never run"


def _run(value) -> Run | None:
    r = _dict(value)
    counter = r.get("counter")
    if isinstance(counter, bool) or not isinstance(counter, int):
        return None
    stages = tuple(Stage(_text(s.get("name")), _text(s.get("status"), 20), _text(s.get("counter"), 20))
                   for s in map(_dict, _list(_dict(r.get("_embedded")).get("stages"))) if _text(s.get("name")))
    return Run(_text(r.get("label")) or str(counter), counter, _text(r.get("triggered_by")),
               moment(r.get("scheduled_at")), stages)


def pipelines_of(data) -> tuple[Pipeline, ...]:
    """Every pipeline the dashboard lists (GET /api/dashboard): its group from the pipeline groups, its pause and lock,
    its latest run (the one with the highest counter), by group and name; GocdError when what answered lists none at
    all (it is no dashboard)."""
    embedded = _dict(_dict(data).get("_embedded"))
    if not isinstance(embedded.get("pipelines"), list):
        raise GocdError("what answered at /api/dashboard lists no pipelines: it is no GoCD dashboard", 200, "answer")
    groups: dict[str, str] = {}
    for g in map(_dict, _list(embedded.get("pipeline_groups"))):
        for name in _list(g.get("pipelines")):
            if isinstance(name, str):
                groups.setdefault(name, _text(g.get("name")))
    out = []
    for p in map(_dict, embedded["pipelines"]):
        name = _text(p.get("name"), 255)
        if not name:
            continue
        pause = _dict(p.get("pause_info"))
        runs = [r for r in map(_run, _list(_dict(p.get("_embedded")).get("instances"))) if r is not None]
        out.append(Pipeline(name, groups.get(name, ""), pause.get("paused") is True, _text(pause.get("paused_by")),
                            _text(pause.get("pause_reason"), 300), p.get("locked") is True,
                            _flag(p.get("can_operate")), _flag(p.get("can_pause")),
                            max(runs, key=lambda r: r.counter) if runs else None))
    return tuple(sorted(out, key=lambda x: (x.group.lower(), x.name.lower())))


@dataclass(frozen=True)
class Agent:
    """An agent as GET /api/agents says it: its id, host, address, system, state (GoCD's: Idle, Building, LostContact,
    Missing, Cancelled, Unknown), its build's state, whether it is enabled (Enabled, Disabled, Pending), its free space
    in bytes (None where it says none), its version, the job it builds, its resources and environments."""

    uuid: str
    hostname: str
    ip: str = ""
    system: str = ""
    state: str = ""
    build_state: str = ""
    config_state: str = ""
    free_space: int | None = None
    version: str = ""
    job: str = ""
    resources: tuple[str, ...] = ()
    environments: tuple[str, ...] = ()

    @property
    def work(self) -> str:
        """What it is doing, in words: building, free, disabled, waiting to be enabled, cancelling; "–" when it is
        not there to ask (lost contact, missing: its state says it)."""
        if self.config_state == "Pending":
            return "waiting to be enabled"
        if self.config_state == "Disabled":
            return "disabled"
        if "Building" in (self.build_state, self.state):
            return "building"
        if "Cancelled" in (self.build_state, self.state):
            return "cancelling"
        return "free" if self.state == "Idle" else "–"


def agents_of(data) -> tuple[Agent, ...]:
    """Every agent GET /api/agents lists, by host name; GocdError when what answered lists none at all (it is no list
    of GoCD's agents)."""
    embedded = _dict(_dict(data).get("_embedded"))
    if not isinstance(embedded.get("agents"), list):
        raise GocdError("what answered at /api/agents lists no agents: it is no list of GoCD's agents", 200, "answer")
    out = []
    for a in map(_dict, embedded["agents"]):
        uuid, host = _text(a.get("uuid"), 64), _text(a.get("hostname"), 255)
        if not (uuid or host):
            continue
        build = _dict(a.get("build_details"))
        job = " / ".join(x for x in (_text(build.get(k)) for k in ("pipeline_name", "stage_name", "job_name")) if x)
        free = a.get("free_space")
        envs = tuple(x for x in ((_text(e) or _text(_dict(e).get("name"))) for e in _list(a.get("environments"))) if x)
        out.append(Agent(uuid, host or uuid, _text(a.get("ip_address"), 64), _text(a.get("operating_system")),
                         _text(a.get("agent_state"), 40), _text(a.get("build_state"), 40),
                         _text(a.get("agent_config_state"), 40),
                         free if isinstance(free, int) and not isinstance(free, bool) and free >= 0 else None,
                         _text(a.get("agent_version"), 40), job,
                         tuple(x for x in map(_text, _list(a.get("resources"))) if x), envs))
    return tuple(sorted(out, key=lambda x: (x.hostname.lower(), x.uuid)))
