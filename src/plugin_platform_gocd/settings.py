"""The plugin's settings, read through its login and nothing else (as every platform plugin's: the user, 2026-11-08:
"again, all the settings are stored on a login-app db"). Each is a pair named by its variable (GOCD_TOKEN is the pair
`gocd-token`), asked of the login the platform lends the plugin, else of an EnvironmentLogin of its own (the command
line, a test's). No settings file: a value is never written anywhere, and the token is never said, logged or returned:
only whether it is set.

- GOCD_URL: GoCD's address, http://127.0.0.1:8153/go unless set (its server's own: plain http on port 8153, under
  /go). Typed without a scheme it is http, at port 8153 unless it names one; with a scheme and no port, the scheme's
  own port; without a path, /go. Plain http goes to this machine alone: the token and everything GoCD answers would
  cross the network readable, so another machine's GoCD is asked over https (a reverse proxy before it).
- GOCD_USER: the GoCD user the token was made for, said on the page; the token alone signs in.
- GOCD_TOKEN: a personal access token made in GoCD, which takes it as a bearer token (Authorization: Bearer). A GoCD
  without security takes none: it refuses any token (401), so it is left unset there."""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field

from liminal_libs.apps import EnvironmentLogin
from liminal_libs.instances import is_local
from liminal_libs.machines.endpoint import base_url, parse_address
from liminal_libs.machines.rest import scrub
from liminal_libs.sources.keys import KeyVar

URL, USER, TOKEN = "GOCD_URL", "GOCD_USER", "GOCD_TOKEN"
DEFAULT_PORT = 8153  # GoCD's server's own plain http port
CONTEXT = "/go"  # the path GoCD's server answers under, its API's too (/go/api/...)
DEFAULT_URL = f"http://127.0.0.1:{DEFAULT_PORT}{CONTEXT}"
MAX_USER = 255

KEYS = (
    KeyVar(URL, label="GoCD's address", secret=False,
           hint=(f"optional: GoCD's address with its /go ({DEFAULT_URL} unless set); plain http to this machine alone, "
                 "https to another")),
    KeyVar(USER, label="GoCD user", secret=False,
           hint=("optional: your GoCD user name, the one the token was made for (said on the page: the token alone "
                 "signs in)")),
    KeyVar(TOKEN, label="Personal access token",
           hint=("a personal access token made in GoCD (your user menu: Personal Access Tokens), sent as a bearer "
                 "token; a GoCD without security asks for none, and refuses one (401): leave it unset there")),
)
NAMES = tuple(k.name for k in KEYS)


@dataclass(frozen=True)
class Config:
    """The settings as read: the address asked ("" when GOCD_URL cannot be one: nothing is asked), the user, the token
    (never in its repr), the names of the settings set, and what was set but could not be taken, in words that never
    hold the token."""

    url: str = DEFAULT_URL
    user: str = ""
    token: str = field(default="", repr=False)
    present: frozenset = frozenset()
    problems: tuple[str, ...] = ()
    read_ok: bool = True  # the login answered (False: it could not be asked, and nothing is asked of GoCD)

    @property
    def secrets(self) -> tuple[str, ...]:
        """What is taken out of every word the plugin says."""
        return (self.token,) if self.token else ()

    @property
    def fingerprint(self) -> str:
        """A digest of the address, the user and the token, kept in memory to notice a change; never shown nor
        written."""
        return hashlib.sha256("\0".join((self.url, self.user, self.token)).encode("utf-8")).hexdigest()


def address(typed) -> str:
    """GOCD_URL as the address asked (the module's docstring says how it is read); ValueError in words for one that is
    none, and for plain http to another machine."""
    text = str(typed or "").strip() or DEFAULT_URL
    host, port, tls, prefix = parse_address(text, DEFAULT_PORT)
    url = base_url(host, port, tls, prefix or CONTEXT)
    if not tls and not is_local(host):
        raise ValueError(f"{URL} is {url}: plain http to another machine, where the token and everything GoCD answers "
                         "could be read on the way, so nothing is asked; give GoCD's https address (a reverse proxy "
                         "before it), or this machine's GoCD")
    return url


def here(url: str) -> bool:
    """Whether an address (address()'s) is this machine's: where installing GoCD is the way to have it answer. True
    for none (nothing is asked)."""
    if not url:
        return True
    try:
        return is_local(parse_address(url, DEFAULT_PORT)[0])
    except ValueError:
        return True


def parse(values: Mapping[str, str], default: str = "") -> Config:
    """The settings from their values by variable (those not set left out or empty)."""
    v = {n: str(values.get(n) or "").strip() for n in NAMES}
    present = frozenset(n for n in NAMES if v[n])
    problems: list[str] = []
    token = v[TOKEN]
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in token):  # pasted with a line break: never sent
        problems.append(f"{TOKEN} holds a space or a line break: enter it again, alone (nothing is sent with it)")
        token = ""
    elif not token.isascii():
        problems.append(f"{TOKEN} holds a character that is no plain letter, digit or sign (a curly quote): enter it "
                        "again as GoCD gave it (nothing is sent with it)")
        token = ""
    try:
        url = address(v[URL] or default)
    except ValueError as e:
        said = scrub(str(e), (v[TOKEN],) if v[TOKEN] else ())  # an address typed wrong is quoted: never with the token
        problems.insert(0, said if said.startswith(URL) else f"{URL}: {said}")
        url = ""
    user = v[USER]
    if len(user) > MAX_USER or any(ord(c) < 32 or ord(c) == 127 for c in user):
        problems.append(f"{USER} is a user's name of {MAX_USER} characters at most, with no line break: it is left out")
        user = ""
    return Config(url=url, user=user, token=token, present=present, problems=tuple(problems))


def read(login=None, default: str = "") -> Config:
    """The settings as `login` furnishes them (the login the platform lends the plugin), else an EnvironmentLogin's: the
    variables set, by their pairs' names. A login that cannot be asked furnishes none, says so, and nothing is asked of
    GoCD. `default` (0.2.0): where GoCD is asked when GOCD_URL is not set: its container's port at its here."""
    asked = login if login is not None else EnvironmentLogin()
    try:
        values = asked.variables(NAMES) or {}
    except Exception as e:  # noqa: BLE001 - a login that cannot be asked: nothing set, and why (its type, never values)
        return Config(url="", problems=(f"the settings could not be read from the login: {type(e).__name__}",),
                      read_ok=False)
    return parse(values, default)
