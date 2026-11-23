"""GoCD for Liminal: the GoCD server on this machine or at its address, one of the platform's Continuous Integration
plugins (the user, 2026-11-22: a new class of platform plugins, Continuous Integration, with three of them: Jenkins,
GoCD and Buildbot). Its SECTION is "ci": a platform that draws that section shows it under Continuous Integration
plugins, an older one under Machine plugins.

What it reads, when the platform asks and never on its own:
- whether GoCD's server is installed here and its service's state, starting nothing (finders.py: Windows' service Go
  Server and %ProgramFiles%\\Go Server; on Linux systemd's go-server.service, /usr/share/go-server and
  /etc/init.d/go-server);
- at its address (GOCD_URL, http://127.0.0.1:8153/go unless set), GoCD's version; then, once GoCD lets the plugin in
  (with its personal access token, GOCD_TOKEN, sent as a bearer token; or asking for none, a GoCD without security),
  its pipelines with their last runs (the dashboard) and its agents with what they build. One GET of each, kept READ_S
  (the page asks every few seconds; a change reads again at once; Read again asks now), through server.py: the
  library's Endpoint, so plain http to this machine alone, no redirect followed, every answer bounded.

What it changes, each once the platform's page has confirmed it: a pipeline run now, paused with a cause, or unpaused.
Nothing is installed, started or stopped in this release: where GoCD is not here, the page says how to install it.
The settings are read through the login the plugin is lent (settings.py), and the token is never said, logged or
returned: only whether it is set. The plugin holds no process and no thread between asks, and forgets what it read
when detached."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from liminal_libs.machines.plugin import MachinePlugin
from liminal_libs.machines.world import size_words

from . import apis as cards
from . import finders, settings
from .finders import Finder, Install
from .server import (MAX_CAUSE, PIPELINE, VERSIONS, GocdError, Pipeline, Server, agents_of, notes_of, pipelines_of,
                     version_of, version_words)

__version__ = "0.1.0"
READ_S = 30.0  # what was read is kept this long: the page asks every few seconds; a change reads again at once
ROWS = 200  # a table's rows at most
CAUSE = "paused from Liminal's platform"  # a pause's cause when none is given


def cell(text, sub=None):
    return {"text": text, "sub": sub} if sub else text


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def local(moment: datetime | None, fmt: str = "%b %d %H:%M") -> str:
    """An aware time at this machine's local time ("" for none; in UTC where Windows cannot take it there)."""
    if moment is None:
        return ""
    try:
        return moment.astimezone().strftime(fmt)
    except (OSError, OverflowError, ValueError):
        return moment.astimezone(timezone.utc).strftime(fmt) + " UTC"


def clock(seconds: float) -> str:
    return local(datetime.fromtimestamp(seconds, timezone.utc), "%b %d %H:%M:%S") if seconds else "–"


@dataclass
class Seen:
    """What the asks of GoCD came to since the plugin was attached: how many, how many failed, the last one's words,
    the last failure's."""

    requests: int = 0
    failed: int = 0
    last: str = ""
    trouble: str = ""


@dataclass(frozen=True)
class Reading:
    """One read of GoCD: when (monotonic, for keeping it; the wall's, for the page), the settings' fingerprint it was
    read for, the address asked, the user, whether a token was set (never the token), what of the settings could not
    be taken; GoCD's server as found here; its version (None: not read), whether something of GoCD's answered (its
    version, or a refusal of who asked), whether it let the plugin in (its version read), why not and its kind
    (server.GocdError's, or "settings": nothing asked); then its pipelines and its agents (None: not read) and why not,
    and what GoCD said of the API versions asked."""

    at: float
    when: float
    fingerprint: str
    url: str
    user: str
    token_set: bool
    problems: tuple[str, ...]
    install: Install
    version: dict | None = None
    answered: bool = False
    let_in: bool = False
    trouble: str = ""
    kind: str = ""
    pipelines: tuple[Pipeline, ...] | None = None
    pipelines_trouble: str = ""
    agents: tuple | None = None
    agents_trouble: str = ""
    notes: tuple[tuple[str, str, str], ...] = field(default=())


class _Runtime:
    """What the plugin keeps while it lives, shared by its copies (the registry hands out a shallow one): the last
    reading, and what the asks came to."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reading_lock = threading.Lock()  # one read at a time: a second asker waits, then takes it
        self.reading: Reading | None = None
        self.seen = Seen()


class GocdPlugin(MachinePlugin):
    """GoCD's server for the platform: present when it is installed here or answers at its address, valid when it
    answers and lets the plugin in (with its token, or asking for none)."""

    name = "gocd"
    title = "GoCD"
    about = ("The GoCD server on this machine or at its address: whether it is installed and its service runs, its "
             "version, its pipelines with their last runs and its agents with what each builds; a pipeline run, paused "
             "or unpaused once confirmed; how to install it where it is not")
    api = "2.2"
    # what it attaches to (plugin API 2.2): GoCD's REST API, and the parts of Windows and systemd it finds GoCD by
    # (apis.py: each one's pages, parts and calls)
    apis = cards.APIS
    order = 780
    ICON = "gocd"
    SECTION = "ci"  # drawn under the platform's Continuous Integration plugins (Machine plugins on an older one)
    HOOKS = (*MachinePlugin.HOOKS, "refresh", "schedule", "pause", "unpause")
    # what it says of the interface it shares (the Internal API tab, liminal-libs 1.63.0): Read again only reads; the
    # three changes are GoCD's
    READ_HOOKS = ("refresh",)
    INTERNAL_NOTES = (
        "Its settings (GOCD_URL, GOCD_USER, GOCD_TOKEN) are read through the login it is lent at every read and never "
        "kept: the token goes to GOCD_URL alone, as a bearer token, and is said nowhere.",
        f"GoCD is asked only when its page or a hook asks: one GET of each API a read, kept {READ_S:g} s; no redirect "
        "is followed, and plain http goes to this machine alone.",
        "Nothing is installed, started or stopped in this release: where GoCD is not here, its page says how to "
        "install it.",
    )
    keys = settings.KEYS  # its settings, kept through the platform's login

    def __init__(self, finder: Finder | None = None, transport=None, clock=None, wall=None):
        self._finder = finder  # where GoCD is installed (finders.Finder, a test's stand-ins in it); else this machine's
        self._transport = transport  # the Endpoint's transport (a test's stand-in GoCD); else the requests package
        self._clock = clock or time.monotonic
        self._wall = wall or time.time
        self._rt = _Runtime()

    # -- reading ---------------------------------------------------------------------------------------------------
    def _config(self) -> settings.Config:
        return settings.read(getattr(self, "login", None))

    def _find(self) -> Install:
        try:
            return (self._finder or Finder()).find()
        except Exception as e:  # noqa: BLE001 - a finder that cannot say: not found, and why
            return Install(False, finders.this_system(), note=f"whether GoCD is installed could not be read: "
                                                              f"{type(e).__name__}: {e}"[:200])

    def _server(self, config: settings.Config) -> Server:
        return Server(config.url, config.token, transport=self._transport, note=self._note)

    def _note(self, lead: str, status: int, seconds: float, error: str) -> None:
        """What one request came to (server.Server's note), for api_facts."""
        said = (f"{lead}: HTTP {status} in {seconds * 1000:.0f} ms" if status else f"{lead}: no answer") + \
            f", {clock(self._wall())}"
        with self._rt.lock:
            s = self._rt.seen
            s.requests += 1
            s.last = said
            if error:
                s.failed += 1
                s.trouble = error[:300]

    def _kept(self) -> Reading | None:
        with self._rt.lock:
            kept = self._rt.reading
        return kept if kept is not None and self._clock() - kept.at < READ_S else None

    def _read(self, fresh: bool = False) -> Reading:
        """GoCD as found here and at its address, kept READ_S for the settings it was read with (`fresh`: read now)."""
        with self._rt.reading_lock:
            config = self._config()
            kept = self._kept()
            if kept is not None and not fresh and kept.fingerprint == config.fingerprint:
                return kept
            reading = self._ask(config, self._find())
            with self._rt.lock:
                self._rt.reading = reading
            return reading

    def _ask(self, config: settings.Config, install: Install) -> Reading:
        base = {"at": self._clock(), "when": self._wall(), "fingerprint": config.fingerprint, "url": config.url,
                "user": config.user, "token_set": bool(config.token), "problems": config.problems, "install": install}
        if not config.url:
            return Reading(**base, trouble=config.problems[0] if config.problems else "no address to ask",
                           kind="settings")
        gocd = self._server(config)
        notes: list[tuple[str, str, str]] = []
        try:
            got = gocd.read("version")
            version = version_of(got.data)
        except GocdError as e:
            return Reading(**base, answered=e.kind == "refused", trouble=str(e), kind=e.kind)
        notes += [("version", k, v) for k, v in notes_of(got)]
        parts = {}
        for api, reader in (("dashboard", pipelines_of), ("agents", agents_of)):
            try:
                got = gocd.read(api)
                parts[api] = (reader(got.data), "")
                notes += [(api, k, v) for k, v in notes_of(got)]
            except GocdError as e:
                parts[api] = (None, str(e))
        return Reading(**base, version=version, answered=True, let_in=True, pipelines=parts["dashboard"][0],
                       pipelines_trouble=parts["dashboard"][1], agents=parts["agents"][0],
                       agents_trouble=parts["agents"][1], notes=tuple(notes))

    def _forget(self) -> None:
        with self._rt.lock:
            self._rt.reading = None

    def detach(self) -> None:
        """Detached (the platform ending, the plugin turned off): what it read and what its asks came to are
        forgotten; nothing of its own was running."""
        with self._rt.lock:
            self._rt.reading = None
            self._rt.seen = Seen()
        super().detach()

    # -- the hooks -------------------------------------------------------------------------------------------------
    def present(self) -> bool:
        """Whether a GoCD server is installed here (its Windows service or folder; its systemd unit, folder or init
        script on Linux) or answers at its address (GOCD_URL)."""
        kept = self._kept()
        if kept is not None:
            return kept.install.installed or kept.answered
        if self._find().installed:
            return True
        return self._read().answered

    def status(self) -> dict:
        """The page: whether GoCD is installed here and its service's state, its address and version, and once it
        lets the plugin in, its pipelines with their last runs and its agents, with the changes the page confirms
        first; how to install it where it is not."""
        r = self._read()
        why = "" if r.let_in else self._why(r)
        more = [x for x in r.problems if x not in why]  # what of the settings was not taken (a token pasted wrong)
        if why and more:
            why += f" ({'; '.join(more)})"
        out: dict = {"present": r.install.installed or r.answered, "summary": self._summary(r), "valid": r.let_in,
                     "why": why}
        out.update(self._facts(r))
        out["tables"] = self._tables(r)
        out["forms"] = self._forms(r)
        out["actions"] = [{"hook": "refresh", "args": [], "title": "Read again",
                           "note": f"asks GoCD again now (what was read is kept {READ_S:g} s)"}]
        trouble = ([x for x in (r.pipelines_trouble, r.agents_trouble) if x] + list(r.problems)) if r.let_in else []
        if trouble:
            out["problem"] = "; ".join(trouble)
        return out

    def refresh(self) -> dict:
        """GoCD asked again now: its version, then its pipelines and its agents (what was read is kept READ_S
        otherwise)."""
        r = self._read(fresh=True)
        return {"said": self._summary(r), "ok": True,
                "lines": [x for x in (r.trouble, r.pipelines_trouble, r.agents_trouble) if x] or [r.install.line()]}

    def schedule(self, pipeline) -> dict:
        """A pipeline run now, as GoCD's own Trigger (POST /go/api/pipelines/{name}/schedule), sent once after the
        page's confirmation; GoCD's refusal (a paused pipeline, a run it will not start) in its own words."""
        name = self._pipeline(pipeline)
        got = self._change("schedule", name)
        return {"said": self._message(got.data) or f"a run of {name} asked of GoCD", "ok": True,
                "lines": ["the Pipelines table shows the run once GoCD has started it"]}

    def pause(self, pipeline, reason=None) -> dict:
        """A pipeline paused with its cause (`reason`, CAUSE unless given): GoCD schedules no new run of it, by its
        materials' changes or by hand, until it is unpaused; a run under way goes on."""
        name = self._pipeline(pipeline)
        cause = " ".join(str(reason if reason is not None else "").split())[:MAX_CAUSE] or CAUSE
        got = self._change("pause", name, cause)
        return {"said": self._message(got.data) or f"{name} paused", "ok": True, "lines": [f"its cause: {cause}"]}

    def unpause(self, pipeline) -> dict:
        """A pipeline unpaused: GoCD schedules it again, its materials' new changes starting runs as before."""
        name = self._pipeline(pipeline)
        got = self._change("unpause", name)
        return {"said": self._message(got.data) or f"{name} unpaused", "ok": True, "lines": []}

    def api_facts(self) -> dict:
        """What it learned of its APIs while it ran (plugin API 2.2), asking nothing: GoCD's version and address as
        last read, whether it let the plugin in and how, when; the requests made since it was attached and the last
        one's answer; what GoCD said of the API versions asked; where GoCD's server was found here. Nothing read yet:
        {}."""
        with self._rt.lock:
            r, s = self._rt.reading, Seen(**vars(self._rt.seen))
        if r is None and not s.requests:
            return {}
        out: dict[str, dict[str, str]] = {}
        facts: dict[str, str] = {}
        if r is not None:
            facts["Server"] = (f"GoCD {version_words(r.version)} at {r.url}" if r.version else
                               f"not read at {r.url or 'no address'}")
            facts["Signed in"] = self._signed_in(r)
            facts["Read"] = f"{clock(r.when)} (kept {READ_S:g} s)"
            facts["API versions asked"] = ", ".join(f"{api} v{n}" for api, n in VERSIONS.items())
            for api, header, value in r.notes:
                facts[f"{api}: {header}"] = value
        if s.requests:
            facts["Requests"] = f"{s.requests:,} made" + (f", {s.failed:,} failed" if s.failed else "")
            facts["Last answer"] = s.last
            if s.trouble:
                facts["Last trouble"] = s.trouble
        out[cards.REST] = facts
        if r is not None:
            out[cards.HERE] = {"GoCD's server here": r.install.line()}
            if r.install.service:
                out[cards.HERE]["Its service"] = f"{r.install.service}: {r.install.state or 'its state not known'}"
        return out

    # -- the changes -----------------------------------------------------------------------------------------------
    @staticmethod
    def _pipeline(pipeline) -> str:
        name = str(pipeline if pipeline is not None else "").strip()
        if not PIPELINE.match(name):
            raise ValueError(f"not a pipeline's name: {name[:80]!r} (letters, digits, _, - and ., not starting "
                             "with a .)")
        return name

    def _change(self, change: str, name: str, cause: str = ""):
        config = self._config()
        if not config.url:
            raise ValueError(f"GoCD is not asked: {config.problems[0] if config.problems else 'no address to ask'}")
        try:
            return self._server(config).change(change, name, cause)
        finally:
            self._forget()  # the page reads again: what GoCD shows now

    @staticmethod
    def _message(data) -> str:
        message = data.get("message") if isinstance(data, dict) else None
        return " ".join(message.split())[:300] if isinstance(message, str) else ""

    # -- what the page says ----------------------------------------------------------------------------------------
    @staticmethod
    def _signed_in(r: Reading) -> str:
        user = f" as {r.user}" if r.user else ""
        if r.let_in:
            return f"with {settings.TOKEN}{user}" if r.token_set else "not needed: this GoCD asks no one to sign in"
        if r.kind == "refused":
            return f"no: GoCD refused {settings.TOKEN}" if r.token_set else f"no: {settings.TOKEN} is not set"
        return f"not known: GoCD did not say ({settings.TOKEN} {'set' if r.token_set else 'not set'})"

    @staticmethod
    def _counts(pipelines) -> str:
        found = {}
        for p in pipelines:
            found[p.state] = found.get(p.state, 0) + 1
        parts = [f"{found[s]} {s.lower()}" for s in ("Building", "Failing", "Failed", "Paused") if found.get(s)]
        return plural(len(pipelines), "pipeline") + (f" ({', '.join(parts)})" if parts else "")

    @staticmethod
    def _agent_counts(agents) -> str:
        building = sum(1 for a in agents if a.work == "building")
        free = sum(1 for a in agents if a.work == "free")
        parts = [x for x in (f"{building} building" if building else "", f"{free} free" if free else "") if x]
        return plural(len(agents), "agent") + (f" ({', '.join(parts)})" if parts else "")

    def _summary(self, r: Reading) -> str:
        if r.let_in:
            said = f"GoCD {r.version['version']} at {r.url}"
            if r.pipelines is not None:
                said += f" · {self._counts(r.pipelines)}"
            if r.agents is not None:
                said += f" · {self._agent_counts(r.agents)}"
            return said
        if r.kind == "settings":
            return f"GoCD is not asked: {settings.URL} is no address to ask"
        if r.kind == "refused":
            return (f"GoCD at {r.url} refused the token" if r.token_set else
                    f"GoCD answers at {r.url} and asks who you are: set {settings.TOKEN}")
        if r.kind == "offline":
            if not r.install.installed:
                return f"GoCD is not installed here, and nothing answers at {r.url}"
            state = f" (its service {r.install.service} is {r.install.state})" if r.install.state else ""
            return f"GoCD is installed here{state}, and nothing answers at {r.url}"
        if r.kind == "redirect":
            return f"GoCD at {r.url} sends its asks elsewhere: not followed"
        return f"GoCD at {r.url} is not read"

    @staticmethod
    def _start_words(i: Install) -> str:
        if i.system == "windows":
            return f"from Windows' Services, or sc start \"{i.service}\" as an administrator"
        return f"sudo systemctl start {i.service.removesuffix('.service')}" if i.service else "as its install says"

    def _why(self, r: Reading) -> str:
        if r.kind == "settings":
            return f"nothing is asked: {r.trouble}"
        if r.kind == "offline":
            if not r.install.installed:
                return (f"GoCD is not installed here, and nothing answers at {r.url}: the table Install GoCD says how "
                        f"to install it, or set {settings.URL} to where your GoCD answers")
            i = r.install
            if i.state in ("running", "starting", "resuming"):
                return (f"{i.how} is {i.state}, yet nothing answers at {r.url}: GoCD takes a minute or two to start, "
                        f"or {settings.URL} is not its address")
            if i.state in ("stopped", "stopping", "paused", "pausing"):
                return (f"{i.how} is {i.state}, and nothing answers at {r.url}: start it "
                        f"({self._start_words(i)}); this plugin starts nothing")
            return f"GoCD is installed here ({i.how}), and nothing answers at {r.url}: {r.trouble}"
        if r.kind == "refused":
            if not r.token_set:
                return (f"GoCD answers at {r.url} and asks who you are: set {settings.TOKEN} to a personal access "
                        "token made in GoCD (your user menu: Personal Access Tokens)")
            return (f"GoCD refused the token: {r.trouble}. Make a new personal access token in GoCD and set "
                    f"{settings.TOKEN} to it")
        return f"GoCD is not read: {r.trouble}"

    def _facts(self, r: Reading) -> dict:
        out: dict = {"installed": r.install.line()}
        if r.answered and not r.install.installed and r.install.system in ("windows", "linux"):
            out["installed"] += ", yet GoCD answers at its address (in WSL, a container or another machine)"
        if r.install.service:
            out["service"] = f"{r.install.service}: {r.install.state or 'its state not known'}"
        out["url"] = r.url or f"none asked: {settings.URL} is no address to ask"
        out["signedIn"] = self._signed_in(r)
        if r.version:
            out["version"] = version_words(r.version)
        if r.pipelines is not None:
            out["pipelines"] = self._counts(r.pipelines)
        if r.agents is not None:
            out["agents"] = self._agent_counts(r.agents)
        out["readAt"] = f"{clock(r.when)} (kept {READ_S:g} s; Read again asks now)"
        return out

    # -- the tables and the forms ----------------------------------------------------------------------------------
    def _tables(self, r: Reading) -> list[dict]:
        if not r.install.installed and not r.answered:
            return [self._install_table(r)]
        return [self._pipelines_table(r), self._agents_table(r)]

    @staticmethod
    def _install_table(r: Reading) -> dict:
        rows = [[system, how, where] for system, how, where in finders.HOW]
        at = (f"nothing answers at {r.url}" if r.kind == "offline" else f"{settings.URL} is no address to ask"
              if r.kind == "settings" else f"GoCD is not read at {r.url}")
        return {"title": "Install GoCD", "rows": rows,
                "note": (f"GoCD's server is not installed here, and {at}. This release installs and starts nothing: "
                         "each system's way, and where it is told whole. Once it runs, set "
                         f"{settings.TOKEN} if it asks you to sign in, or {settings.URL} for a GoCD elsewhere."),
                "columns": [{"title": "System"}, {"title": "How"}, {"title": "Where"}], "empty": ""}

    @staticmethod
    def _not_read(r: Reading, trouble: str) -> str:
        """Why a table is not read, in words: why GoCD did not let the plugin in, else the table's own trouble."""
        if r.let_in:
            return trouble or "not read"
        if r.kind == "refused" and not r.token_set:
            return f"GoCD asks who you are: set {settings.TOKEN}"
        return r.trouble or "GoCD is not read"

    @staticmethod
    def _capped(rows: list, note: str) -> tuple[list, str]:
        return (rows[:ROWS], f"{note} · the first {ROWS} of {len(rows):,}") if len(rows) > ROWS else (rows, note)

    def _pipelines_table(self, r: Reading) -> dict:
        on = f"at {r.url}" if r.url else "GoCD's"
        columns = [{"title": "Pipeline"}, {"title": "Last run"}, {"title": "Stages"}, {"title": "State"},
                   {"title": "Run"}, {"title": "Pause"}]
        if r.pipelines is None:
            return {"title": "Pipelines", "note": on, "columns": columns, "rows": [],
                    "empty": f"Not read: {self._not_read(r, r.pipelines_trouble)}"}
        rows = []
        for p in r.pipelines:
            run = p.run
            if run is None:
                last = "never run"
            else:
                when = " · ".join(x for x in (f"run {run.counter}" if run.label != str(run.counter) else "",
                                              f"by {run.triggered_by}" if run.triggered_by else "",
                                              local(run.scheduled)) if x)
                last = cell(run.label, when or None)
            stages = ", ".join(f"{s.name}: {'not run' if s.status == 'Unknown' else s.status.lower()}"
                               for s in run.stages) if run else "–"
            state = cell(p.state, self._state_sub(p))
            rows.append([cell(p.name, p.group or None), last, stages or "–", state, self._run_button(p),
                         self._pause_button(p)])
        rows, note = self._capped(rows, on)
        return {"title": "Pipelines", "note": note, "columns": columns, "rows": rows,
                "empty": "No pipeline in GoCD yet: GoCD's own page makes one.",
                "actions": [{"form": "schedule", "title": "Run a pipeline…"}] if r.pipelines else []}

    @staticmethod
    def _state_sub(p: Pipeline) -> str | None:
        if p.paused:
            by = f"by {p.paused_by}" if p.paused_by else ""
            return ": ".join(x for x in (by, p.pause_reason) if x) or None
        parts = []
        if p.run is not None and p.run.state not in ("Passed", "Scheduled"):
            stage = next((s.name for s in p.run.stages if s.status == p.run.state), "")
            parts.append(f"at {stage}" if stage else "")
        if p.locked:
            parts.append("locked: one run at a time")
        return " · ".join(x for x in parts if x) or None

    @staticmethod
    def _run_button(p: Pipeline) -> dict:
        b = {"form": "schedule", "title": "Run…", "values": {"pipeline": p.name}, "label": f"Run {p.name} now"}
        if p.can_operate is False:
            b.update(disabled=True, note="GoCD gives you no right to run it")
        elif p.paused:
            b.update(disabled=True, note="paused: unpause it first")
        return b

    @staticmethod
    def _pause_button(p: Pipeline) -> dict:
        if p.paused:
            b = {"form": "unpause", "title": "Unpause…", "values": {"pipeline": p.name}, "label": f"Unpause {p.name}"}
        else:
            b = {"form": "pause", "title": "Pause…", "values": {"pipeline": p.name}, "label": f"Pause {p.name}"}
        if p.can_pause is False:
            b.update(disabled=True, note="GoCD gives you no right to pause it")
        return b

    def _agents_table(self, r: Reading) -> dict:
        on = f"at {r.url}" if r.url else "GoCD's"
        columns = [{"title": "Agent"}, {"title": "System"}, {"title": "State"}, {"title": "Work"},
                   {"title": "Free space", "num": True}]
        if r.agents is None:
            return {"title": "Agents", "note": on, "columns": columns, "rows": [],
                    "empty": f"Not read: {self._not_read(r, r.agents_trouble)}"}
        rows = []
        for a in r.agents:
            facts = " · ".join(x for x in (", ".join(a.resources), ", ".join(a.environments)) if x)
            rows.append([cell(a.hostname, " · ".join(x for x in (a.ip, facts) if x) or None),
                         cell(a.system or "–", f"agent {a.version}" if a.version else None),
                         cell(a.state or "–", a.config_state or None),
                         cell(a.work, a.job or None),
                         size_words(a.free_space) if a.free_space is not None else "–"])
        rows, note = self._capped(rows, on)
        return {"title": "Agents", "note": note, "columns": columns, "rows": rows,
                "empty": "No agent has come to GoCD yet: an agent installed and pointed at GoCD shows here."}

    @staticmethod
    def _forms(r: Reading) -> list[dict]:
        """The forms the platform's page draws (status.forms): each a hook and its arguments in order, asked once the
        user has confirmed it."""
        if not r.pipelines:
            return []

        def pick(found) -> dict:
            return {"name": "pipeline", "label": "Pipeline", "type": "choice", "value": found[0].name,
                    "choices": [{"value": p.name, "title": p.name,
                                 "note": " · ".join(x for x in (p.group, p.state) if x)} for p in found]}

        forms = []
        runnable = [p for p in r.pipelines if not p.paused and p.can_operate is not False]
        if runnable:
            forms.append({"id": "schedule", "hook": "schedule", "title": "Run a pipeline",
                          "note": "GoCD starts a new run of it, as its own Trigger does.",
                          "fields": [pick(runnable)], "submit": "Review",
                          "confirm": {"title": "Run {pipeline} now?",
                                      "words": ("GoCD starts a new run of {pipeline} with its materials' newest "
                                                "changes, as its own Trigger does; its jobs run on the agents that "
                                                "match them."),
                                      "yes": "Run it"}})
        pausable = [p for p in r.pipelines if not p.paused and p.can_pause is not False]
        if pausable:
            forms.append({"id": "pause", "hook": "pause", "title": "Pause a pipeline",
                          "note": "No new run of it starts until it is unpaused; a run under way goes on.",
                          "fields": [pick(pausable),
                                     {"name": "reason", "label": "Why", "type": "text", "value": "",
                                      "placeholder": CAUSE, "note": f"GoCD shows it beside the pipeline ({MAX_CAUSE} "
                                                                    "characters at most)"}],
                          "submit": "Review",
                          "confirm": {"title": "Pause {pipeline}?",
                                      "words": ("GoCD schedules no new run of {pipeline}, by its materials' changes or "
                                                "by hand, until it is unpaused; a run under way goes on."),
                                      "yes": "Pause it"}})
        paused = [p for p in r.pipelines if p.paused and p.can_pause is not False]
        if paused:
            forms.append({"id": "unpause", "hook": "unpause", "title": "Unpause a pipeline",
                          "note": "GoCD schedules it again.", "fields": [pick(paused)], "submit": "Review",
                          "confirm": {"title": "Unpause {pipeline}?",
                                      "words": ("GoCD schedules {pipeline} again: its materials' new changes "
                                                "start runs."),
                                      "yes": "Unpause it"}})
        return forms


MACHINE = GocdPlugin()
