"""GoCD for Liminal: the GoCD server on this machine or at its address, one of the platform's Continuous Integration
plugins (the user, 2026-11-22: a new class of platform plugins, Continuous Integration, with three of them: Jenkins,
GoCD and Buildbot). Its SECTION is "ci": a platform that draws that section shows it under Continuous Integration
plugins, an older one under Machine plugins.

What it reads, never on its own:
- whether GoCD's server is installed here and its service's state, starting nothing (finders.py: Windows' service Go
  Server and %ProgramFiles%\\Go Server; on Linux systemd's go-server.service, /usr/share/go-server and
  /etc/init.d/go-server);
- at its address (GOCD_URL, http://127.0.0.1:8153/go unless set), GoCD's version, which GoCD gives anyone, so it is
  asked without the token (the token goes nowhere before GoCD has answered as GoCD); then its pipelines with their
  last runs (the dashboard: the first read that needs a user, so its answer says whether GoCD lets the plugin in, with
  its personal access token, GOCD_TOKEN, sent as a bearer token, or asking for none, a GoCD without security) and its
  agents with what they build. One GET of each, when you ask Read again on its page and after a change asked there
  (0.2.1), through server.py: the library's Endpoint, so plain http to this machine alone, no redirect followed, every
  answer bounded. A second read waits AWAIT_S at most for one under way, then is answered with what was read last.

Who may ask a read (0.2.1; the review of 2026-11-26, F1; the user, 2026-11-26, for reads made with a key: "Page-only"):
Read again (`refresh`) is the one hook that reads GoCD, beside its three changes, each of which reads anew what was
read before it; all four are asked only from the plugin's page (PAGE_ONLY_HOOKS). A read sends your token, and what
comes back is what GoCD shows to you (its pipelines, their runs, its agents). `present` and `status`, which anyone on
this machine may ask, send GoCD nothing: they say what was read last, or that GoCD was not read yet, with GoCD's server
as found here (finders.py, which needs no key and no rights and starts nothing). Before 0.2.1 the status itself read
GoCD once its 30 s were over, and `refresh` was a read anyone could ask, so any program here could have GoCD asked with
your token.

What it changes, each once the platform's page has confirmed it, and asked from that page alone (PAGE_ONLY_HOOKS): a
pipeline run now, paused with a cause, or unpaused. Nothing is installed, started or stopped in this release: where
GoCD is not here, the page says how to install it. The settings are read through the login the plugin is lent
(settings.py), and the token is never said, logged or returned: only whether it is set. The plugin holds no process
and no thread between asks, and forgets what it read when detached.

0.2.0 (Monday list item 34; service-containers-design §5.3, the user's answers of 2026-11-25: "Containers only",
"Containers too", "Seeded, PC-only first"): built on the library's ContainedService. GoCD's server and an agent beside it
are installed, started, stopped, updated and removed only as containers, through the container plugin you pick, in its
plans you approve on the page (recipe.py). Its sign-in is seeded before the first start (a hash of GOCD_ADMIN_PASSWORD,
never the password); it runs on this PC alone until that sign-in answers, then Expose… opens it to your network. Its
data sharing with its makers is switched off once it answers. A GoCD you installed yourself is still found and read.

What it read is the page's alone (0.2.1, the user's answers of 2026-11-27: "Their read tables are shown only to the
signed-in page", and "read when you open their page, signed in (the page asks once)"). Once something of GoCD's
answered, the status carries its version, how you are signed in, the pipelines and agents, the changes' forms and
GoCD's words only when it is asked as the page: liminal-platform 0.42.2 asks so for a person its login shows signed in.
Anyone else (another plugin, a program on this machine, a browser no one is signed in at) is given the plain view: its
address, GoCD's server as found here, when it read, `present`, `valid` and `why` as the page's, its containers' own
tables and forms, and nothing GoCD answered; its facts the same. Its status says `onOpen` (Read again), so the page asks
it once each time a person signed in opens it. A platform before 0.42.2 asks every status as no one: its page shows the
plain view there, and asks nothing as it opens."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import base64

from liminal_libs.apps import asking
from liminal_libs.instances import Refusal
from liminal_libs.machines.containedservice import ContainedService, Pace
from liminal_libs.machines.endpoint import Endpoint, EndpointError
from liminal_libs.machines.world import size_words

from . import apis as cards
from . import finders, recipe, settings
from .finders import Finder, Install
from .server import (MAX_CAUSE, PIPELINE, VERSIONS, GocdError, Pipeline, Server, agents_of, message_of, notes_of,
                     pipelines_of, version_of, version_words)

__version__ = "0.2.1"
AWAIT_S = 5.0  # a second read waits this long for one under way, then is answered with what was read last
UNREAD = "not read yet (Read again asks it)"  # the summary's end before any read (0.2.1: the status reads nothing)
ASKS = "Read again asks GoCD"  # why its tables are empty before any read
ROWS = 200  # a table's rows at most
CAUSE = "paused from Liminal's platform"  # a pause's cause when none is given
TRIGGERED = "triggered by "  # how GoCD's dashboard says who started a run: "Triggered by changes", "Triggered by admin"
SHOWN = "shown on its page to a person signed in"  # what it read, for anyone but that page (0.2.1)
TROUBLE = f"the last read did not go through whole: what GoCD answered is {SHOWN}"
ON_OPEN = {"hook": "refresh"}  # asked by the page once as a person signed in opens it (liminal-platform 0.42.2)


def for_the_page() -> bool:
    """Whether the one asking is the plugin's page, a person signed in there (liminal-platform 0.42.2 asks a status so
    only for a person its login shows): what was read is given to it alone (0.2.1)."""
    return asking.asker() == asking.PAGE


def cell(text, sub=None):
    return {"text": text, "sub": sub} if sub else text


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def sentence(text: str) -> str:
    """Words ended as a sentence: a full stop added unless they end in one already (GoCD's messages often do)."""
    text = text.rstrip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def triggered(text: str) -> str:
    """Who started a run, as the Last run cell says it: "by changes" for GoCD's "Triggered by changes"; GoCD's words
    as given where they say it another way."""
    who = text[len(TRIGGERED):].strip() if text[:len(TRIGGERED)].lower() == TRIGGERED else ""
    return f"by {who}" if who else text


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
    be taken; GoCD's server as found here; whether the login answered, and whether the address is this machine's; its
    version (None: not read), whether something of GoCD's answered (its version, or a refusal of who asked), whether
    it let the plugin in (its first read that needs a user answered past its sign-in), why not and its kind
    (server.GocdError's; "settings": nothing asked; "reading": a read begun earlier has not ended; "unread", 0.2.1:
    no read at all, what the status says before Read again was asked), whether GoCD said it has no security (so it
    refused the token); then its pipelines (None: not read; `loading`: GoCD still builds its dashboard) and its agents
    (None: not read) and why not, and what GoCD said of the API versions asked."""

    at: float
    when: float
    fingerprint: str
    url: str
    user: str
    token_set: bool
    problems: tuple[str, ...]
    install: Install
    read_ok: bool = True
    local: bool = True
    version: dict | None = None
    answered: bool = False
    let_in: bool = False
    trouble: str = ""
    kind: str = ""
    unsecured: bool = False
    pipelines: tuple[Pipeline, ...] | None = None
    pipelines_trouble: str = ""
    loading: bool = False
    agents: tuple | None = None
    agents_trouble: str = ""
    notes: tuple[tuple[str, str, str], ...] = field(default=())

    @property
    def present(self) -> bool:
        """Whether GoCD is there: installed here, or something of its answering at its address when it was read."""
        return self.install.installed or self.answered


class _Runtime:
    """What the plugin keeps while it lives, shared by its copies (the registry hands out a shallow one): the last
    reading, what the asks came to, and how many times what was read was forgotten (a change made, the plugin
    detached): a read begun before that is answered and not kept, since it read GoCD as it was before."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reading_lock = threading.Lock()  # one read at a time: a second one waits AWAIT_S at most
        self.reading: Reading | None = None
        self.seen = Seen()
        self.generation = 0  # moved on by each forgetting


class GocdPlugin(ContainedService):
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
    order = 771  # the Continuous Integration plugins in the user's naming: Jenkins 770, GoCD 771, Buildbot 772
    ICON = "gocd"
    SECTION = "ci"  # drawn under the platform's Continuous Integration plugins (Machine plugins on an older one)
    HOOKS = (*ContainedService.HOOKS, "refresh", "schedule", "pause", "unpause")
    LAN_FIRST = False  # seeded sign-in, this PC alone first (the user, 2026-11-25: "Seeded, PC-only first")
    # the three changes are asked from its page alone, never by another plugin (liminal-libs 1.66.0, apps/asking.py:
    # an older library does not read it). 0.2.1 (the review of 2026-11-26, F1; the user, 2026-11-26, for reads made
    # with a key: "Page-only"): Read again too, the one hook that reads GoCD with your token. Another plugin's ask and
    # an ask that names no one are refused, and liminal-platform asks its login whether you are at the page. It was a
    # read anyone here could ask (READ_HOOKS). `present` and `status` stay anyone's (MachinePlugin's reads) and ask
    # GoCD nothing.
    PAGE_ONLY_HOOKS = ("schedule", "pause", "unpause", "refresh")
    INTERNAL_NOTES = (
        "Its settings (GOCD_URL, GOCD_USER, GOCD_TOKEN) are read through the login it is lent at every read and never "
        "kept: the token goes to GOCD_URL alone, as a bearer token, with the asks that need a user (not the version, "
        "which GoCD gives anyone), and is said nowhere.",
        "GoCD is read when you ask Read again from its page, and after a change asked there: one GET of each API a "
        "read; no redirect is followed, and plain http goes to this machine alone. Its status and present ask GoCD "
        f"nothing: they say what was read last. A second read waits {AWAIT_S:g} s at most for one under way.",
        "Its three changes (schedule, pause, unpause) and Read again are asked from its page alone (PAGE_ONLY_HOOKS): "
        "another plugin's ask of one is refused, and each change is sent once the page has confirmed it.",
        "Its containers are asked of a container plugin's plans alone (hosting, service_plan, apply_plan): Install… "
        "and every change are its page's alone; it opens to your network only once its seeded sign-in answers.",
    )
    keys = settings.KEYS  # its settings, kept through the platform's login

    def __init__(self, finder: Finder | None = None, transport=None, clock=None, wall=None, pace: Pace | None = None,
                 pins=None):
        ContainedService.__init__(self, pace)
        self._pins = pins  # recipe.PINS unless a test's
        self._finder = finder  # where GoCD is installed (finders.Finder, a test's stand-ins in it); else this machine's
        self._transport = transport  # the Endpoint's transport (a test's stand-in GoCD); else the requests package
        self._clock = clock or time.monotonic
        self._wall = wall or time.time
        self._rt = _Runtime()

    # -- reading ---------------------------------------------------------------------------------------------------
    def _config(self) -> settings.Config:
        return settings.read(getattr(self, "login", None), self.address())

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

    def _kept(self, config: settings.Config | None = None) -> Reading | None:
        """What was read last, while the settings still name the address, the user and the token it was read with
        (their fingerprint; `config`: the settings when the caller has read them; the login is asked, never GoCD):
        other settings drop it."""
        with self._rt.lock:
            kept = self._rt.reading
        if kept is None:
            return None
        config = config if config is not None else self._config()
        return kept if kept.fingerprint == config.fingerprint else None

    def _shown(self) -> Reading:
        """What the page shows, asking GoCD nothing (0.2.1): what was read last, else that GoCD was not read yet (kind
        "unread"), with the settings as they are and GoCD's server as found here. Settings that name no address to ask
        say so themselves (kind "settings")."""
        config = self._config()
        kept = self._kept(config)
        if kept is not None:
            return kept
        if not config.url:
            return self._ask(config, self._find())  # nothing to ask: the settings say why
        return Reading(**self._base(config, self._find()), kind="unread", trouble=ASKS)

    def _read(self) -> Reading:
        """GoCD read now, as found here and at its address, and kept: asked by Read again, and by a change for what
        was read before it, never by the status (0.2.1). While another read is under way it waits AWAIT_S for it at
        most, then is answered with what was read last (`_waiting`): a GoCD that answers slowly holds up no other
        asker. A read begun before a change was made, or before what was read was forgotten, is answered, not kept."""
        rt = self._rt
        if not rt.reading_lock.acquire(timeout=AWAIT_S):
            return self._waiting()
        try:
            config = self._config()
            with rt.lock:
                generation = rt.generation
            reading = self._ask(config, self._find())
            with rt.lock:
                if rt.generation == generation:  # nothing changed nor forgotten while GoCD was read
                    rt.reading = reading
            return reading
        finally:
            rt.reading_lock.release()

    def _waiting(self) -> Reading:
        """What a second read is answered while one is under way: what was read last for these settings, however
        old; else that GoCD is being read (kind "reading"). Nothing is asked of GoCD, and nothing is kept."""
        config = self._config()
        with self._rt.lock:
            last = self._rt.reading
        if last is not None and last.fingerprint == config.fingerprint:
            return last
        if not config.url:
            return self._ask(config, self._find())  # nothing to ask: the settings say why
        return Reading(**self._base(config, self._find()), kind="reading",
                       trouble=f"a read of GoCD at {config.url} begun earlier has not ended yet")

    def _base(self, config: settings.Config, install: Install) -> dict:
        return {"at": self._clock(), "when": self._wall(), "fingerprint": config.fingerprint, "url": config.url,
                "user": config.user, "token_set": bool(config.token), "problems": config.problems, "install": install,
                "read_ok": config.read_ok, "local": settings.here(config.url)}

    def _ask(self, config: settings.Config, install: Install) -> Reading:
        """GoCD asked: its version without the token (GoCD gives it anyone, so the token goes nowhere before GoCD has
        answered as GoCD); then its dashboard, the first read that needs a user, whose answer says whether GoCD lets
        the plugin in (refused: nothing more is asked); then its agents."""
        base = self._base(config, install)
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
        parts: dict[str, tuple] = {}
        let_in, failed, loading = False, None, False
        for api, reader in (("dashboard", pipelines_of), ("agents", agents_of)):
            try:
                got = gocd.read(api)
                notes += [(api, k, v) for k, v in notes_of(got)]
                parts[api] = (reader(got.data), "")
                let_in = True
            except GocdError as e:
                if e.kind == "refused" and not let_in:  # the first read that needs a user, refused: not let in
                    return Reading(**base, version=version, answered=True, trouble=str(e), kind="refused",
                                   unsecured=e.unsecured, notes=tuple(notes))
                parts[api] = (None, str(e))
                let_in = let_in or e.past_sign_in
                loading = loading or e.kind == "loading"
                failed = failed or e
        (pipelines, pipelines_trouble), (agents, agents_trouble) = parts["dashboard"], parts["agents"]
        if not let_in:  # neither read that needs a user was answered by GoCD itself: whether it lets the plugin in
            return Reading(**base, version=version, answered=True, trouble=str(failed), kind=failed.kind,
                           pipelines_trouble=pipelines_trouble, agents_trouble=agents_trouble, notes=tuple(notes))
        return Reading(**base, version=version, answered=True, let_in=True, pipelines=pipelines,
                       pipelines_trouble=pipelines_trouble, loading=loading, agents=agents,
                       agents_trouble=agents_trouble, notes=tuple(notes))

    def _forget(self) -> None:
        with self._rt.lock:
            self._rt.reading = None
            self._rt.generation += 1

    def _again(self) -> None:
        """After a change, made or refused: what was read before it goes (a read under way then is kept by no one),
        and where GoCD had been read it is read anew, for the page that showed it and asked the change (its status
        reads nothing, 0.2.1). A read that cannot be made leaves GoCD not read (Read again asks it), and is never
        raised over the change's own answer. A change asked where nothing was read reads nothing after it."""
        with self._rt.lock:
            had = self._rt.reading is not None
        self._forget()
        if not had:
            return
        try:
            self._read()
        except Exception:  # noqa: BLE001 - the change was asked: its answer is said whatever the read after it does
            pass

    # -- its containers (ContainedService) ------------------------------------------------------------------------
    def _admin_password(self) -> str:
        try:
            got = (self.login.variables([recipe.ADMIN_PASSWORD]) or {}) if self.login is not None else {}
        except Exception:  # noqa: BLE001 - a login that cannot be asked: none set
            return ""
        return str(got.get(recipe.ADMIN_PASSWORD) or "")

    def spec_for(self, system, name, options):
        """GoCD's recipe (recipe.py): its server, its sign-in seeded as a hash, and an agent beside it."""
        return recipe.spec(system, name, options, "" if options.get("fit") else self._admin_password(), self._pins)

    def _here_server(self, hosted, token: str = "") -> Server:
        url = settings.address(self.address(hosted))
        return Server(url, token, transport=self._transport, note=self._note)

    def ready(self, hosted):
        """Whether GoCD's server answers at its container's port: its version (which GoCD gives anyone)."""
        try:
            self._here_server(hosted).read("version")
        except (GocdError, ValueError) as e:
            return False, str(e)
        return True, ""

    def lan_ready(self, hosted):
        """Whether its seeded sign-in answers: its dashboard refused to a request without it."""
        try:
            self._here_server(hosted).read("dashboard")
        except GocdError as e:
            if e.kind == "refused":
                return True, ""
            return False, str(e)
        except ValueError as e:
            return False, str(e)
        return False, "GoCD lets anyone read its dashboard: its sign-in is not on, so it stays on this PC"

    def after(self, action, hosted, line):
        """Once installed: GoCD's data sharing with its makers switched off (PATCH /api/data_sharing/settings, as its
        admin, to its here alone)."""
        self._forget()
        if action != "install":
            return []
        password = self._admin_password()
        if not password:
            return [f"its data sharing is not switched off: {recipe.ADMIN_PASSWORD} is not set"]
        basic = base64.b64encode(f"{recipe.ADMIN}:{password}".encode("utf-8")).decode("ascii")
        try:
            at = Endpoint(settings.address(self.address(hosted)), transport=self._transport,
                          headers={"Accept": "application/vnd.go.cd.v1+json", "Authorization": f"Basic {basic}"})
            at.answer("PATCH", "/api/data_sharing/settings", json={"allow": False})
        except (EndpointError, Refusal, ValueError) as e:
            said = str(e).replace(password, "<hidden>").replace(basic, "<hidden>")
            return [f"its data sharing could not be switched off ({said[:200]}): Admin › Server Configuration does"]
        line("GoCD's data sharing with its makers switched off")
        return ["its data sharing switched off; sign in as admin with GOCD_ADMIN_PASSWORD, make a personal access "
                "token, set GOCD_TOKEN; then enable its agent on its Agents page"]

    def detach(self) -> None:
        """Detached (the platform ending, the plugin turned off): what it read and what its asks came to are
        forgotten; nothing of its own was running."""
        with self._rt.lock:
            self._rt.reading = None
            self._rt.seen = Seen()
            self._rt.generation += 1
        super().detach()

    # -- the hooks -------------------------------------------------------------------------------------------------
    def present(self) -> bool:
        """Whether a GoCD server is placed in a container, installed here (its Windows service or folder; its systemd
        unit, folder or init script on Linux), or answered at its address (GOCD_URL) when it was last read. It asks
        GoCD nothing (0.2.1)."""
        if self.service_present():
            return True
        return self._shown().present

    def status(self) -> dict:
        """The page, as GoCD was last read: whether it is installed here and its service's state, its address and
        version, and once it let the plugin in, its pipelines with their last runs and its agents, with the changes
        the page confirms first; how to install it where it is not. It asks GoCD nothing (0.2.1: anyone on this
        machine may ask a status, so it reads nothing with your token): before any read it says so, with GoCD's server
        as found here."""
        r = self._shown()
        why = "" if r.let_in else self._why(r)
        more = [x for x in r.problems if x not in why]  # what of the settings was not taken (a token pasted wrong)
        if why and more:
            why += f" ({'; '.join(more)})"
        out: dict = {"present": r.present or self.service_present(), "summary": self._summary(r),
                     "valid": r.let_in or self.service_valid(), "why": ""}
        if why:
            out["note"] = why  # said, never invalid: it can be placed in a container
        out.update(self._facts(r))
        out["tables"] = self._tables(r)
        out["forms"] = self._forms(r)
        read = (len(out["tables"]), len(out["forms"]))  # its first tables and forms: what was read (its containers' after)
        out["actions"] = [{"hook": "refresh", "args": [], "title": "Read again", "note": "asks GoCD now"}]
        out["onOpen"] = dict(ON_OPEN)
        if self.app is not None:  # where it can run, asked of the container plugins through its app
            svc = self.service_status()
            out["tables"] += svc.get("tables") or []
            out["forms"] += svc.get("forms") or []
        trouble = ([x for x in (r.pipelines_trouble, r.agents_trouble) if x] + list(r.problems)) if r.let_in else []
        if trouble:
            out["problem"] = "; ".join(trouble)
        return out if not r.answered or for_the_page() else self._plain(out, *read)

    @staticmethod
    def _plain(page: dict, tables: int, forms: int) -> dict:
        """The status for anyone but its page once something of GoCD's answered (0.2.1; the user, 2026-11-27: "Their
        read tables are shown only to the signed-in page"): its address, GoCD's server as found here and when it read;
        `present`, `valid` and `why` are the page's own (the platform attaches and lets go by whatever status it read
        last, whoever asked), its containers' own tables and forms stay, and nothing GoCD answered is in it: not its
        version, how you are signed in, a pipeline, an agent, a count, a change's form or its words. Before a read, and
        where nothing of GoCD's answered, the page's view holds nothing of GoCD, and is given to everyone."""
        out = {k: page[k] for k in ("present", "valid", "why", "installed", "service", "url", "readAt", "actions",
                                    "onOpen") if k in page}
        at = f"at {page.get('url', '')}"
        hidden = [{**{k: v for k, v in t.items() if k != "actions"}, "note": at, "rows": [],
                   "empty": f"What it read is {SHOWN}."} for t in page["tables"][:tables]]
        out.update({"summary": f"GoCD {at}: what Read again found is {SHOWN}",
                    "tables": [*hidden, *page["tables"][tables:]], "forms": page["forms"][forms:]})
        for key in ("note", "problem"):
            if page.get(key):
                out[key] = TROUBLE
        return out

    def refresh(self) -> dict:
        """GoCD asked now: its version, then its pipelines and its agents (while a read is under way, what was read
        last). Asked only from its page (PAGE_ONLY_HOOKS), and beside a change the one hook that reads: what the
        status shows until the next."""
        r = self._read()
        return {"said": self._summary(r), "ok": True,
                "lines": [x for x in (r.trouble, r.pipelines_trouble, r.agents_trouble) if x] or [r.install.line()]}

    def schedule(self, pipeline) -> dict:
        """A pipeline run now, as GoCD's own Trigger (POST /go/api/pipelines/{name}/schedule), sent once after the
        page's confirmation; GoCD's refusal (a paused pipeline, a run it will not start) in its own words."""
        name = self._pipeline(pipeline)
        got = self._change("schedule", name)
        return {"said": message_of(got.data) or f"a run of {name} asked of GoCD", "ok": True,
                "lines": ["the Pipelines table shows the run once GoCD has started it"]}

    def pause(self, pipeline, reason=None) -> dict:
        """A pipeline paused with its cause (`reason`, CAUSE unless given): GoCD schedules no new run of it, by its
        materials' changes or by hand, until it is unpaused; a run under way goes on."""
        name = self._pipeline(pipeline)
        cause = " ".join(str(reason if reason is not None else "").split())[:MAX_CAUSE] or CAUSE
        got = self._change("pause", name, cause)
        return {"said": message_of(got.data) or f"{name} paused", "ok": True, "lines": [f"its cause: {cause}"]}

    def unpause(self, pipeline) -> dict:
        """A pipeline unpaused: GoCD schedules it again, its materials' new changes starting runs as before."""
        name = self._pipeline(pipeline)
        got = self._change("unpause", name)
        return {"said": message_of(got.data) or f"{name} unpaused", "ok": True, "lines": []}

    def api_facts(self) -> dict:
        """What it learned of its APIs while it ran (plugin API 2.2), asking nothing: GoCD's version and address as
        last read (while the settings still name the address, the user and the token it was read with), whether it
        let the plugin in and how, when; the requests made since it was attached and the last one's answer; what GoCD
        said of the API versions asked; where GoCD's server was found here. Nothing read yet: {}."""
        with self._rt.lock:
            s = Seen(**vars(self._rt.seen))
        r = self._kept()
        if r is None and not s.requests:
            return {}
        out: dict[str, dict[str, str]] = {}
        facts: dict[str, str] = {}
        page = for_the_page()  # 0.2.1: its version, how you are signed in and GoCD's words for its page alone
        if r is not None:
            facts["Server"] = (f"GoCD {version_words(r.version)} at {r.url}" if r.version and page else
                               f"at {r.url or 'no address'}" if r.version else f"not read at {r.url or 'no address'}")
            if page:
                facts["Signed in"] = self._signed_in(r)
            facts["Read"] = f"{clock(r.when)} (Read again reads anew)" + ("" if page else f": what it found is {SHOWN}")
            facts["API versions asked"] = ", ".join(f"{api} v{n}" for api, n in VERSIONS.items())
            for api, header, value in r.notes if page else ():
                facts[f"{api}: {header}"] = value
        if s.requests:
            facts["Requests"] = f"{s.requests:,} made" + (f", {s.failed:,} failed" if s.failed else "")
            facts["Last answer"] = s.last
            if s.trouble and page:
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
        if not PIPELINE.fullmatch(name):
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
            self._again()  # what was read before the change is not what GoCD shows now

    # -- what the page says ----------------------------------------------------------------------------------------
    @staticmethod
    def _signed_in(r: Reading) -> str:
        user = f" as {r.user}" if r.user else ""
        if r.kind == "unread":
            return f"not asked yet ({settings.TOKEN} {'set' if r.token_set else 'not set'})"
        if r.let_in:
            return f"with {settings.TOKEN}{user}" if r.token_set else "not needed: this GoCD asks no one to sign in"
        if r.kind == "refused":
            if r.version is None:
                return "no: what answers refuses even GoCD's version, before GoCD is asked"
            if r.unsecured:
                return f"no: this GoCD has no security, and refuses {settings.TOKEN}: remove it"
            return f"no: GoCD refused {settings.TOKEN}" if r.token_set else f"no: {settings.TOKEN} is not set"
        return f"not known: GoCD did not say ({settings.TOKEN} {'set' if r.token_set else 'not set'})"

    @staticmethod
    def _unasked(r: Reading) -> str:
        """Why nothing was asked, in words: the login that could not be read, else GOCD_URL."""
        return ("its settings could not be read from the login" if not r.read_ok else
                f"{settings.URL} is no address to ask")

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
        gocd = f"GoCD {r.version['version']}" if r.version else "GoCD"
        if r.let_in:
            said = f"{gocd} at {r.url}"
            if r.pipelines is not None:
                said += f" · {self._counts(r.pipelines)}"
            elif r.loading:
                said += " · its dashboard still being built"
            if r.agents is not None:
                said += f" · {self._agent_counts(r.agents)}"
            return said
        if r.kind == "settings":
            return f"GoCD is not asked: {self._unasked(r)}"
        if r.kind == "unread":
            return f"GoCD at {r.url}: {UNREAD}"
        if r.kind == "reading":  # a second Read again's answer: the status never has it
            return f"GoCD at {r.url} is being read: a read begun earlier has not ended"
        if r.kind == "refused":
            if r.version is None:
                return f"what answers at {r.url} asks who you are before GoCD can"
            if r.unsecured:
                return f"{gocd} at {r.url} has no security, and refuses the token: remove {settings.TOKEN}"
            return (f"{gocd} at {r.url} refused the token" if r.token_set else
                    f"{gocd} answers at {r.url} and asks who you are: set {settings.TOKEN}")
        if r.kind == "redirect":
            return f"GoCD at {r.url} sends its asks elsewhere: not followed"
        if r.version:  # its version read, and neither read that needs a user answered by GoCD itself
            return f"{gocd} answers at {r.url}, yet its dashboard and its agents are not read"
        if r.kind == "offline":
            if not r.local:
                return f"nothing answers at {r.url}"
            if not r.install.installed:
                return f"GoCD is not installed here, and nothing answers at {r.url}"
            state = f" (its service {r.install.service} is {r.install.state})" if r.install.state else ""
            return f"GoCD is installed here{state}, and nothing answers at {r.url}"
        return f"GoCD at {r.url} is not read"

    @staticmethod
    def _start_words(i: Install) -> str:
        if i.system == "windows":
            return f"from Windows' Services, or sc start \"{i.service}\" as an administrator"
        return f"sudo systemctl start {i.service.removesuffix('.service')}" if i.service else "as its install says"

    def _why(self, r: Reading) -> str:
        if r.kind == "settings":
            return f"nothing is asked: {r.trouble}"
        if r.kind == "unread":  # nothing asked yet, which is no trouble: what of the settings was not taken is said
            return "; ".join(r.problems)
        if r.kind == "refused":
            if r.version is None:
                return (f"what answers at {r.url} refuses even GoCD's version, which GoCD gives anyone: something "
                        f"before GoCD (a proxy) asks who you are, and the plugin signs in to GoCD alone ({r.trouble})")
            if r.unsecured:
                return (f"GoCD at {r.url} has no security set up, so it takes no token and refuses {settings.TOKEN} "
                        f"({r.trouble.rstrip(' .')}): remove {settings.TOKEN}, and GoCD is read without one")
            if not r.token_set:
                return (f"GoCD answers at {r.url} and asks who you are: set {settings.TOKEN} to a personal access "
                        "token made in GoCD (your user menu: Personal Access Tokens)")
            return (f"GoCD refused the token: {sentence(r.trouble)} Make a new personal access token in GoCD and set "
                    f"{settings.TOKEN} to it, or, if this GoCD has no security set up, remove {settings.TOKEN}")
        if r.version:  # its version read, and neither read that needs a user answered by GoCD itself
            return f"GoCD answered its version at {r.url}, then not its dashboard nor its agents: {r.trouble}"
        if r.kind == "offline":
            if not r.local:
                return (f"nothing answers at {r.url}: {r.trouble}; is GoCD running there, and is {settings.URL} its "
                        "address?")
            if not r.install.installed:
                return (f"GoCD is not installed here, and nothing answers at {r.url}: {r.trouble}; Install… it in a "
                        f"container (below), or install it yourself (gocd.org/download) and set {settings.URL} to "
                        "where your GoCD answers")
            i = r.install
            if i.state in ("running", "starting", "resuming"):
                return (f"{i.how} is {i.state}, yet nothing answers at {r.url}: {r.trouble}; GoCD takes a minute or "
                        f"two to start, or {settings.URL} is not its address")
            if i.state in ("stopped", "stopping", "paused", "pausing"):
                return (f"{i.how} is {i.state}, and nothing answers at {r.url}: start it "
                        f"({self._start_words(i)}); this plugin starts nothing")
            return f"GoCD is installed here ({i.how}), and nothing answers at {r.url}: {r.trouble}"
        return f"GoCD is not read: {r.trouble}"

    def _facts(self, r: Reading) -> dict:
        out: dict = {"installed": r.install.line()}
        if r.answered and not r.install.installed and r.install.system in ("windows", "linux"):
            out["installed"] += ", yet GoCD answers at its address (in WSL, a container or another machine)"
        if r.install.service:
            out["service"] = f"{r.install.service}: {r.install.state or 'its state not known'}"
        out["url"] = r.url or f"none asked: {self._unasked(r)}"
        out["signedIn"] = self._signed_in(r)
        if r.version:
            out["version"] = version_words(r.version)
        if r.pipelines is not None:
            out["pipelines"] = self._counts(r.pipelines)
        if r.agents is not None:
            out["agents"] = self._agent_counts(r.agents)
        out["readAt"] = f"{'not yet' if r.kind == 'unread' else clock(r.when)} (Read again asks GoCD now)"
        return out

    # -- the tables and the forms ----------------------------------------------------------------------------------
    def _tables(self, r: Reading) -> list[dict]:
        # how to install GoCD here, where it is not and nothing of its answers at this machine's address; for an
        # address on another machine (or before any read) the tables say why they are not read instead
        if not r.install.installed and not r.answered and r.local and r.kind != "unread":
            return []  # 0.2.0: Install… in a container below; installing it yourself is a line of its note
        return [self._pipelines_table(r), self._agents_table(r)]

    @staticmethod
    def _not_read(r: Reading, trouble: str) -> str:
        """Why a table is not read, in words: why GoCD did not let the plugin in, else the table's own trouble."""
        if r.let_in:
            return trouble or "not read"
        if r.kind == "refused" and r.version is not None:
            if r.unsecured:
                return f"GoCD has no security set up, and refuses every token: remove {settings.TOKEN}"
            if not r.token_set:
                return f"GoCD asks who you are: set {settings.TOKEN}"
        return trouble or r.trouble or "GoCD is not read"

    @staticmethod
    def _capped(rows: list, note: str) -> tuple[list, str]:
        return (rows[:ROWS], f"{note} · the first {ROWS} of {len(rows):,}") if len(rows) > ROWS else (rows, note)

    def _pipelines_table(self, r: Reading) -> dict:
        # GoCD's dashboard lists the pipelines of the user's Default view: one hidden from it there is not here
        on = (f"at {r.url}" if r.url else "GoCD's") + (" · the pipelines of the user's Default dashboard view (one "
                                                       "hidden from it in GoCD is not listed)")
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
                                              triggered(run.triggered_by) if run.triggered_by else "",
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
