"""What the plugin attaches to (plugin API 2.2; the user, 2026-11-11: "each plugin should reflect the the API its
attached to, and present links that provide documentation"): its cards are sound; the GoCD card names every call the
plugin makes (each request the stand-in GoCD got, as the plugin sent it) and claims none it does not make, with the
Accept header each was sent with; the finder's card names the service manager's calls its code makes and no other; the
changes are marked as writes and none costs; its facts ask nothing; and, with LIMINAL_VENDOR_PAGES=1 alone, every
address on them answers (the only test here that reaches the network)."""
from __future__ import annotations

import inspect
import os
import re

import pytest

from liminal_libs.apps import asking
from liminal_libs.sources import apis as A
from liminal_libs.sources.conformance import problems
from plugin_platform_gocd import MACHINE, GocdPlugin, finders
from plugin_platform_gocd import apis as cards
from plugin_platform_gocd.server import VERSIONS
from stand_ins import URL, FakeGocd, plugin


def card(name: str) -> A.Api:
    return next(a for a in MACHINE.apis if a.name == name)


def named(api: A.Api, method: str, path: str) -> A.Call | None:
    """The card's call that a request is, by its method and path ({part}: one step of the path)."""
    for c in api.calls:
        m, _, template = c.name.partition(" ")
        rx = re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(template))
        if m == method and re.fullmatch(rx, path):
            return c
    return None


def flows() -> FakeGocd:
    """The plugin doing everything it does, against the stand-in GoCD: read, a pipeline run, paused and unpaused, read
    again. Every request, as sent."""
    gocd = FakeGocd()
    p = plugin(gocd)
    p.refresh()  # 0.2.1: Read again alone reads
    p.schedule("liminal-libs")
    p.pause("liminal-platform", "a release under way")
    p.unpause("website")
    p.refresh()
    return gocd


def test_its_cards_are_sound_and_written_for_plugin_api_2_2():
    p = MACHINE
    assert p.api == "2.2" and problems(p) == [] and A.problems(p.apis) == []
    assert [a.name for a in p.apis] == [cards.REST, cards.HERE]
    for a in p.apis:
        assert a.verified == cards.VERIFIED and a.docs.startswith("https://") and a.used and a.covered
        assert all(c.area in {x.name for x in a.areas} for c in a.calls), a.name  # every call in one of its parts
        assert len(a.areas) > len(a.covered) and len(a.calls) > len(a.used)  # more of the API than the plugin uses
    assert card(cards.REST).kind == "rest" and card(cards.HERE).kind == "system"
    assert p.interface()["apis"] == [a.name for a in p.apis]


def test_the_gocd_card_names_every_call_the_plugin_makes_and_no_other():
    gocd = flows()
    rest = card(cards.REST)
    made = set()
    for r in gocd.asked:
        c = named(rest, r.method, r.path)
        assert c is not None and c.used, f"{r.method} {r.path}: not on the card as a call it makes"
        assert r.header("accept") in c.about, f"{c.name}: the card says another Accept than {r.header('accept')}"
        made.add(c.name)
    assert made == {c.name for c in rest.used}  # each call it says it makes, made
    for api, n in VERSIONS.items():
        assert f"application/vnd.go.cd.v{n}+json" in rest.version, api


def test_the_gocd_card_says_which_call_lets_the_plugin_in():
    """GoCD gives its version to anyone: the card says the version is asked without the token, and that the dashboard
    (the pipelines of the user's Default view) is what says whether GoCD lets the plugin in."""
    rest = card(cards.REST)
    version, dashboard = named(rest, "GET", "/go/api/version"), named(rest, "GET", "/go/api/dashboard")
    assert "lets the plugin in" not in version.used and "without the token" in version.used
    assert "lets the plugin in" in dashboard.used and "Default dashboard view" in dashboard.about
    areas = {a.name: a for a in rest.areas}
    assert "lets the plugin in" not in areas["Version"].covered and "Default dashboard view" in areas["Dashboard"].about
    assert "refuses any token" in rest.auth


def test_the_finder_card_names_the_service_manager_calls_its_code_makes():
    here = card(cards.HERE)
    source = inspect.getsource(finders.windows_service)
    calls = {c.name: c for c in here.calls if re.fullmatch(r"[A-Za-z]+", c.name)}  # the service manager's
    assert {n for n, c in calls.items() if c.used} == {"OpenSCManagerW", "OpenServiceW", "GetServiceKeyNameW",
                                                       "QueryServiceStatus", "CloseServiceHandle"}
    for name, c in calls.items():
        assert (f"adv.{name}(" in source) == bool(c.used), name  # StartServiceW and ControlService never called
    files = " ".join(c.name for c in here.used if c.name not in calls)
    for path in (finders.UNIT, finders.SYSTEMD, finders.LINUX_FOLDER, finders.INIT_SCRIPT, finders.FOLDER):
        assert path in files, path


def test_the_changes_are_marked_as_writes_and_none_costs():
    rest = card(cards.REST)
    assert {c.name for c in rest.used if c.writes} == {f"POST /go/api/pipelines/{{pipeline_name}}/{change}"
                                                       for change in ("schedule", "pause", "unpause")}
    assert not any(c.costs for a in MACHINE.apis for c in a.calls)
    assert not any(c.writes for c in card(cards.HERE).used)  # finding GoCD here reads, and changes nothing


def test_its_facts_say_what_it_learned_and_ask_nothing():
    assert GocdPlugin().api_facts() == {}  # nothing read yet, nothing asked
    gocd = FakeGocd()
    p = plugin(gocd)
    p.refresh()
    before = len(gocd.asked)
    with asking.asking(asking.PAGE):  # 0.2.1: its version and how you are signed in are its page's alone
        facts = A.facts_of(p)
    assert len(gocd.asked) == before  # asked nothing to answer
    assert set(facts) == {cards.REST, cards.HERE}
    rest = facts[cards.REST]
    assert rest["Server"] == f"GoCD 25.3.0 (build 20532, 1f2e3d4c5b6a) at {URL}"
    assert rest["Signed in"] == "with GOCD_TOKEN" and rest["API versions asked"] == ("version v1, dashboard v4, agents "
                                                                                    "v7, pipelines v1")
    assert rest["Requests"] == "3 made" and rest["Last answer"].startswith("GET /go/api/agents: HTTP 200 in ")
    assert facts[cards.HERE] == {"GoCD's server here": "no"}


@pytest.mark.skipif(os.environ.get("LIMINAL_VENDOR_PAGES") != "1",
                    reason="reaches the makers' pages: LIMINAL_VENDOR_PAGES=1")
def test_every_address_on_its_cards_answers(monkeypatch):
    monkeypatch.undo()  # this test alone reaches the network (conftest refuses it to every other)
    assert A.dead_links(MACHINE.apis) == []
