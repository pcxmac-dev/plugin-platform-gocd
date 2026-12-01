"""GoCD read at its address (a stand-in GoCD: stand_ins.FakeGocd, letting in whom GoCD's own filters let in) and drawn
on the platform's page: offline and not installed (how to install it), installed and stopped, nothing answering at
another machine (why, and no offer to install GoCD here); its version given to anyone and read without the token, then
its dashboard refused without one; signed in (its pipelines and its agents), a GoCD that asks no one to sign in, one
without security that refuses a token, a token refused; a dashboard GoCD still builds, one of thousands of pipelines,
one too large to read; the changes once confirmed and the headers they go with; a redirect said and not followed, the
token taken out of where it points; plain http to another machine never asked; what was read kept and read again, a
read under way holding up no one, a change made during one read again; the token said nowhere. Since 0.2.1 Read again
alone reads, beside a change (each asked only from its page: test_who_asks.py), and the status says what was read last,
asking GoCD nothing."""
from __future__ import annotations

import json
import socket
import ssl
import threading
from datetime import datetime, timezone

import pytest

import plugin_platform_gocd
from liminal_libs.apps import EnvironmentLogin, asking
from plugin_platform_gocd import UNREAD, GocdPlugin, local, settings, triggered
from plugin_platform_gocd.server import GocdError, Server
from stand_ins import TOKEN, URL, Clock, FakeGocd, Held, Request, finder, plugin, raising

V1, V4, V7 = (f"application/vnd.go.cd.v{n}+json" for n in (1, 4, 7))
NOT_LISTENING = "GET /go/api/version: nothing listens at 127.0.0.1:8153"
BUILDING = {"message": "Dashboard is being processed, this may take a few seconds. Please check back later."}
READ_AGAIN = {"hook": "refresh", "args": [], "title": "Read again", "note": "asks GoCD now"}
NOT_READ = f"GoCD at {URL}: {UNREAD}"  # the summary before any read


@pytest.fixture(autouse=True)
def as_its_page():
    """Every test here reads the plugin as its page does (0.2.1: what was read is the page's alone; who is given what
    is test_who_asks.py's)."""
    with asking.asking(asking.PAGE):
        yield


def shown(p) -> dict:
    """The status as its page shows it once Read again was asked there: the one way GoCD is read (0.2.1)."""
    p.refresh()
    return p.status()


def said(*answers) -> str:
    return json.dumps(answers, default=str)


def table(st: dict, title: str) -> dict:
    return next(t for t in st["tables"] if t["title"] == title)


def text(c) -> str:
    return c["text"] if isinstance(c, dict) and "text" in c else c


def aside(ask):
    """`ask()` in a thread of its own: its answer once it gives one within 2 s, or None while it is still waiting (the
    thread is let end on its own)."""
    answered: list = []
    thread = threading.Thread(target=lambda: answered.append(ask()), daemon=True)
    thread.start()
    thread.join(2)
    return answered[0] if answered else None


# -- offline, stopped, and how to install it ------------------------------------------------------------------------
def test_offline_and_not_installed_the_page_says_how_to_install_it():
    gocd = FakeGocd(offline=True)
    st = shown(plugin(gocd))
    assert st["present"] is False and st["valid"] is True
    assert st["summary"] == f"GoCD is not installed here, and nothing answers at {URL}"
    assert st["note"] == (f"GoCD is not installed here, and nothing answers at {URL}: {NOT_LISTENING}; Install… it "
                         "in a container (below), or install it yourself (gocd.org/download) and set GOCD_URL to "
                         "where your GoCD answers")
    assert (st["installed"], st["url"], st["signedIn"]) == ("no", URL, "not known: GoCD did not say (GOCD_TOKEN set)")
    assert st["tables"] == []  # 0.2.0: no native install table; Install… in a container where it is attached
    assert st["forms"] == [] and [a["hook"] for a in st["actions"]] == ["refresh"]
    [asked] = gocd.asked  # its version alone, without the token: nothing answered it as GoCD
    assert (asked.method, asked.url) == ("GET", f"{URL}/api/version")
    assert asked.header("accept") == V1 and asked.header("authorization") == ""


def test_installed_and_stopped_the_page_says_to_start_it_and_starts_nothing():
    gocd = FakeGocd(offline=True)
    st = shown(plugin(gocd, found=finder(files={r"C:\Program Files\Go Server"}, service=lambda n: "stopped")))
    assert st["present"] is True and st["valid"] is True
    assert st["summary"] == f"GoCD is installed here (its service Go Server is stopped), and nothing answers at {URL}"
    assert st["note"] == (f'the Windows service Go Server is stopped, and nothing answers at {URL}: start it (from '
                         'Windows\' Services, or sc start "Go Server" as an administrator); this plugin starts nothing')
    assert st["service"] == "Go Server: stopped"
    assert [t["title"] for t in st["tables"]] == ["Pipelines", "Agents"]
    assert table(st, "Pipelines")["empty"] == f"Not read: {NOT_LISTENING}"
    assert len(gocd.asked) == 1


def test_installed_on_linux_and_starting_the_page_says_it_takes_a_while():
    files = {"/usr/lib/systemd/system/go-server.service", "/run/systemd/system"}
    procs = {"/sys/fs/cgroup/system.slice/go-server.service/cgroup.procs": "812\n"}
    st = shown(plugin(FakeGocd(offline=True), found=finder("linux", files, reads=procs)))
    assert st["note"] == (f"systemd's go-server.service is running, yet nothing answers at {URL}: {NOT_LISTENING}; "
                         "GoCD takes a minute or two to start, or GOCD_URL is not its address")
    stopped = shown(plugin(FakeGocd(offline=True), found=finder("linux", files)))
    assert "start it (sudo systemctl start go-server)" in stopped["note"]


@pytest.mark.parametrize("error, words", [
    (ssl.SSLCertVerificationError(1, "certificate verify failed: self-signed certificate"),
     "the certificate gocd.internal.example:443 shows is not one this machine trusts"),
    (socket.gaierror(11001, "getaddrinfo failed"), "gocd.internal.example:443 is no name this machine finds"),
    (TimeoutError("timed out"), "no answer from gocd.internal.example:443 within 5 s")])
def test_why_nothing_answers_at_another_machine_is_said_and_no_install_here_offered(error, words):
    st = shown(plugin(raising(error), env={"GOCD_URL": "https://gocd.internal.example", "GOCD_TOKEN": TOKEN}))
    at = "https://gocd.internal.example/go"
    assert st["present"] is False and st["valid"] is True and st["summary"] == f"nothing answers at {at}"
    assert st["note"] == (f"nothing answers at {at}: GET /go/api/version: {words}; is GoCD running there, and is "
                         "GOCD_URL its address?")
    assert [t["title"] for t in st["tables"]] == ["Pipelines", "Agents"]  # installing GoCD here is not the way
    assert table(st, "Pipelines")["empty"] == table(st, "Agents")["empty"] == f"Not read: GET /go/api/version: {words}"


# -- its version, its sign-in, and what it reads once let in ---------------------------------------------------------
def test_a_secured_gocd_gives_its_version_to_anyone_and_without_a_token_asks_who_you_are():
    gocd = FakeGocd()
    st = shown(plugin(gocd, env={}))
    assert st["present"] is True and st["valid"] is True and "problem" not in st
    assert st["summary"] == f"GoCD 25.3.0 answers at {URL} and asks who you are: set GOCD_TOKEN"
    assert st["note"] == (f"GoCD answers at {URL} and asks who you are: set GOCD_TOKEN to a personal access token made "
                         "in GoCD (your user menu: Personal Access Tokens)")
    assert st["signedIn"] == "no: GOCD_TOKEN is not set" and st["version"] == "25.3.0 (build 20532, 1f2e3d4c5b6a)"
    assert table(st, "Pipelines")["empty"] == table(st, "Agents")["empty"] == "Not read: GoCD asks who you are: set " \
                                                                              "GOCD_TOKEN"
    # its version, anyone's; then the dashboard, the first read that needs a user, refused: the agents never asked
    assert [(r.path, r.header("authorization")) for r in gocd.asked] == [("/go/api/version", ""),
                                                                         ("/go/api/dashboard", "")]
    assert st["forms"] == []


def test_signed_in_it_reads_the_version_the_pipelines_and_the_agents_once_each():
    gocd = FakeGocd()
    st = shown(plugin(gocd, env={"GOCD_TOKEN": TOKEN, "GOCD_USER": "ciara"}))
    assert [(r.method, r.path, r.header("accept"), r.header("authorization")) for r in gocd.asked] == [
        ("GET", "/go/api/version", V1, ""), ("GET", "/go/api/dashboard", V4, f"Bearer {TOKEN}"),
        ("GET", "/go/api/agents", V7, f"Bearer {TOKEN}")]  # the token with the asks that need a user alone
    assert all(r.host == "127.0.0.1:8153" for r in gocd.asked)
    assert all(r.body is None and r.header("x-gocd-confirm") == "" for r in gocd.asked)  # reads: nothing to confirm
    assert st["present"] is True and st["valid"] is True and st["why"] == "" and "problem" not in st
    assert st["summary"] == (f"GoCD 25.3.0 at {URL} · 4 pipelines (1 building, 1 failed, 1 paused) · 3 agents "
                             "(1 building, 1 free)")
    assert st["version"] == "25.3.0 (build 20532, 1f2e3d4c5b6a)" and st["signedIn"] == "with GOCD_TOKEN as ciara"
    assert st["pipelines"] == "4 pipelines (1 building, 1 failed, 1 paused)"
    assert st["installed"] == "no, yet GoCD answers at its address (in WSL, a container or another machine)"


def test_the_pipelines_table_says_each_one_s_last_run_and_state():
    pipelines = table(shown(plugin()), "Pipelines")
    assert [c["title"] for c in pipelines["columns"]] == ["Pipeline", "Last run", "Stages", "State", "Run", "Pause"]
    assert pipelines["note"] == f"at {URL} · the pipelines of the user's Default dashboard view (one hidden from it " \
                                "in GoCD is not listed)"
    rows = {text(r[0]): r for r in pipelines["rows"]}
    assert list(rows) == ["liminal-libs", "liminal-platform", "nightly-backup", "website"]  # by group, then name
    libs = rows["liminal-libs"]
    assert libs[0] == {"text": "liminal-libs", "sub": "liminal"}
    scheduled = local(datetime(2026, 11, 22, 20, 58, 11, 539000, tzinfo=timezone.utc))  # this machine's time
    assert libs[1] == {"text": "41", "sub": f"by changes · {scheduled}"}  # its latest run: 41; GoCD's "Triggered by"
    assert libs[2] == "build: passed, test: building" and libs[3] == {"text": "Building", "sub": "at test"}
    assert libs[4] == {"form": "schedule", "title": "Run…", "values": {"pipeline": "liminal-libs"},
                       "label": "Run liminal-libs now"}
    assert libs[5]["form"] == "pause" and libs[5]["values"] == {"pipeline": "liminal-libs"}
    platform = rows["liminal-platform"]
    assert platform[1]["text"] == "1.2.0-17" and platform[1]["sub"].startswith("run 17 · by admin · ")
    assert platform[2] == "build: passed, test: failed, deploy: not run"
    assert platform[3] == {"text": "Failed", "sub": "at test · locked: one run at a time"}
    website = rows["website"]
    assert website[3] == {"text": "Paused", "sub": "by admin: moving the host"}
    assert website[4]["disabled"] is True and website[4]["note"] == "paused: unpause it first"
    assert website[5]["form"] == "unpause"
    backup = rows["nightly-backup"]
    assert backup[1] == "never run" and backup[2] == "–" and text(backup[3]) == "Never run"
    assert backup[4]["disabled"] is True and backup[5]["disabled"] is True  # GoCD gives this user neither right


def test_who_started_a_run_is_said_once():
    """GoCD's dashboard says "Triggered by changes" (PipelineInstanceModel's words for display): "by changes" on the
    page, never "by Triggered by changes"; words said another way are shown as GoCD gives them."""
    assert (triggered("Triggered by changes"), triggered("triggered by  admin")) == ("by changes", "by admin")
    assert (triggered("Forced by admin"), triggered("Triggered by ")) == ("Forced by admin", "Triggered by ")


def test_the_agents_table_says_each_one_s_system_state_and_work():
    agents = table(shown(plugin()), "Agents")
    assert [c["title"] for c in agents["columns"]] == ["Agent", "System", "State", "Work", "Free space"]
    rows = {text(r[0]): r for r in agents["rows"]}
    assert list(rows) == ["build-01", "build-02", "new-agent"]
    one = rows["build-01"]
    assert one[0] == {"text": "build-01", "sub": "10.0.0.21 · linux, python · ci"}
    assert one[1] == {"text": "Ubuntu 24.04.3 LTS", "sub": "agent 25.3.0"}
    assert one[2] == {"text": "Building", "sub": "Enabled"}
    assert one[3] == {"text": "building", "sub": "liminal-libs / test / pytest"} and one[4] == "79.1 GB"
    assert text(rows["build-02"][3]) == "free" and rows["build-02"][4] == "200 GB"
    assert text(rows["new-agent"][3]) == "waiting to be enabled" and rows["new-agent"][4] == "–"


def test_the_forms_offer_only_what_each_pipeline_allows():
    st = shown(plugin())
    forms = {f["id"]: f for f in st["forms"]}
    assert list(forms) == ["schedule", "pause", "unpause"]
    assert all(f["hook"] == f["id"] and f["confirm"]["yes"] for f in forms.values())
    choices = {k: [c["value"] for c in f["fields"][0]["choices"]] for k, f in forms.items()}
    assert choices == {"schedule": ["liminal-libs", "liminal-platform"], "pause": ["liminal-libs", "liminal-platform"],
                       "unpause": ["website"]}
    assert [x["name"] for x in forms["pause"]["fields"]] == ["pipeline", "reason"]
    assert forms["schedule"]["confirm"]["title"] == "Run {pipeline} now?"
    assert table(st, "Pipelines")["actions"] == [{"form": "schedule", "title": "Run a pipeline…"}]


def test_a_gocd_that_asks_no_one_to_sign_in_is_read_without_a_token():
    gocd = FakeGocd(secured=False)
    st = shown(plugin(gocd, env={}))
    assert st["valid"] is True and st["signedIn"] == "not needed: this GoCD asks no one to sign in"
    assert len(gocd.asked) == 3 and all(r.header("authorization") == "" for r in gocd.asked)


def test_a_gocd_without_security_refuses_a_token_and_the_page_says_to_remove_it():
    gocd = FakeGocd(secured=False)
    st = shown(plugin(gocd))  # GOCD_TOKEN set (kept from a GoCD that had security, say)
    assert st["present"] is True and st["valid"] is True
    assert st["summary"] == f"GoCD 25.3.0 at {URL} has no security, and refuses the token: remove GOCD_TOKEN"
    assert st["note"] == (f"GoCD at {URL} has no security set up, so it takes no token and refuses GOCD_TOKEN (GET "
                         "/go/api/dashboard: HTTP 401: Bearer authentication credentials are not required, since "
                         "security has been disabled on this server): remove GOCD_TOKEN, and GoCD is read without one")
    assert "personal access token" not in st["note"]  # a GoCD without security has none to make
    assert st["signedIn"] == "no: this GoCD has no security, and refuses GOCD_TOKEN: remove it"
    assert table(st, "Pipelines")["empty"] == ("Not read: GoCD has no security set up, and refuses every token: remove "
                                               "GOCD_TOKEN")
    assert [(r.path, r.header("authorization")) for r in gocd.asked] == [("/go/api/version", ""),
                                                                         ("/go/api/dashboard", f"Bearer {TOKEN}")]


def test_a_refused_token_is_said_and_a_new_one_asked_for():
    st = shown(plugin(FakeGocd(token="another")))
    assert st["valid"] is True and st["summary"] == f"GoCD 25.3.0 at {URL} refused the token"
    assert st["note"] == ("GoCD refused the token: GET /go/api/dashboard: HTTP 401: Invalid Personal Access Token. Make "
                         "a new personal access token in GoCD and set GOCD_TOKEN to it, or, if this GoCD has no "
                         "security set up, remove GOCD_TOKEN")  # GoCD's full stop, and no second one
    assert st["signedIn"] == "no: GoCD refused GOCD_TOKEN"


def test_what_refuses_even_gocd_s_version_is_said_to_stand_before_gocd():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (401, {}, {"message": "Authentication required"})  # a proxy's, say
    st = shown(plugin(gocd))
    assert st["present"] is True and st["valid"] is True
    assert st["summary"] == f"what answers at {URL} asks who you are before GoCD can"
    assert st["note"] == (f"what answers at {URL} refuses even GoCD's version, which GoCD gives anyone: something "
                         "before GoCD (a proxy) asks who you are, and the plugin signs in to GoCD alone (GET "
                         "/go/api/version: HTTP 401: Authentication required)")
    assert [t["title"] for t in st["tables"]] == ["Pipelines", "Agents"]
    assert [r.header("authorization") for r in gocd.asked] == [""]  # the token sent nowhere


def test_an_api_this_gocd_lacks_at_the_version_asked_is_said_and_the_rest_drawn():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/dashboard")] = (404, {}, {"message": "The url you are trying to reach appears to be "
                                                                       "incorrect."})
    st = shown(plugin(gocd))
    assert st["valid"] is True and "may not have the v4 Dashboard API the plugin asks for" in st["problem"]
    assert table(st, "Pipelines")["empty"].startswith("Not read: GET /go/api/dashboard: HTTP 404: The url you are")
    assert len(table(st, "Agents")["rows"]) == 3 and st["forms"] == []


def test_a_dashboard_gocd_still_builds_is_said_in_its_words_and_read_again_asks_it_once_more():
    gocd, clock = FakeGocd(), Clock()
    gocd.answers[("GET", "/go/api/dashboard")] = (202, {}, BUILDING)  # GoCD's answer while it builds it, after a start
    p = plugin(gocd, clock=clock)
    st = shown(p)
    assert st["valid"] is True
    assert st["summary"] == f"GoCD 25.3.0 at {URL} · its dashboard still being built · 3 agents (1 building, 1 free)"
    words = ("GET /go/api/dashboard: HTTP 202: Dashboard is being processed, this may take a few seconds. Please check "
             "back later. (GoCD is still building its dashboard, as it does once after it starts: Read again asks it "
             "once more)")
    assert table(st, "Pipelines")["empty"] == f"Not read: {words}" and st["problem"] == words
    assert len(table(st, "Agents")["rows"]) == 3 and st["forms"] == []
    asked = len(gocd.asked)
    del gocd.answers[("GET", "/go/api/dashboard")]
    clock.now += 3600  # 0.2.1: no look asks again on its own, however long after (it did after 5 s)
    assert p.status() == st and len(gocd.asked) == asked
    st = shown(p)
    assert len(gocd.asked) == asked + 3 and len(table(st, "Pipelines")["rows"]) == 4


def dashboard_of(gocd: FakeGocd, count: int) -> None:
    """The stand-in's dashboard made `count` pipelines long, each like its first (liminal-libs), in one group."""
    embedded = gocd.data["/go/api/dashboard"]["_embedded"]
    names = [f"pipeline-{n:05d}" for n in range(count)]
    embedded["pipelines"] = [dict(embedded["pipelines"][0], name=name) for name in names]
    embedded["pipeline_groups"] = [{"name": "many", "pipelines": names}]


def test_a_table_shows_its_first_200_rows_and_says_how_many_there_are():
    gocd = FakeGocd()
    dashboard_of(gocd, 201)
    st = shown(plugin(gocd))
    pipelines = table(st, "Pipelines")
    assert len(pipelines["rows"]) == 200 and pipelines["note"].endswith(" · the first 200 of 201")
    assert text(pipelines["rows"][-1][0]) == "pipeline-00199" and st["pipelines"].startswith("201 pipelines")


def test_a_dashboard_of_thousands_of_pipelines_is_read():
    gocd = FakeGocd()
    one = len(json.dumps(gocd.data["/go/api/dashboard"]["_embedded"]["pipelines"][0]))
    count = (5 << 20) // one + 1
    dashboard_of(gocd, count)
    assert len(json.dumps(gocd.data["/go/api/dashboard"])) > 5 << 20  # past the library's 4 MB for one answer
    st = shown(plugin(gocd))
    assert st["valid"] is True and "problem" not in st
    assert table(st, "Pipelines")["note"].endswith(f" · the first 200 of {count:,}")


def test_a_dashboard_larger_than_the_plugin_reads_is_said_plainly():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/dashboard")] = (200, {"Content-Length": str(17 << 20)}, b"{}")
    st = shown(plugin(gocd))
    assert table(st, "Pipelines")["empty"] == ("Not read: GET /go/api/dashboard: its answer is 17.0 MB, and 16.0 MB is "
                                               "the most read of one: not read (this GoCD's dashboard is larger than "
                                               "the 16.0 MB the plugin reads of it: GoCD's own page shows it)")


def test_what_answers_is_no_gocd_s():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (200, {"Content-Type": "application/json"}, {"name": "something else"})
    st = shown(plugin(gocd))
    assert st["valid"] is True and st["present"] is False
    assert st["note"] == "GoCD is not read: what answered at /api/version says no version: it is no GoCD's answer"
    assert [r.header("authorization") for r in gocd.asked] == [""]  # what is no GoCD is sent no token
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (404, {}, {"message": "Not Found"})
    st = shown(plugin(gocd))
    assert "(no GoCD answers at this address: is GOCD_URL GoCD's own, with its /go?)" in st["note"]


def test_what_gocd_says_of_an_api_version_it_retires_is_kept_in_its_facts():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/agents")] = (200, {"X-GoCD-API-Deprecated-In": "v26.1.0",
                                                     "X-GoCD-API-Removal-In": "v26.4.0"}, gocd.data["/go/api/agents"])
    p = plugin(gocd)
    p.refresh()
    facts = p.api_facts()["GoCD API"]
    assert facts["agents: x-gocd-api-deprecated-in"] == "v26.1.0"
    assert facts["agents: x-gocd-api-removal-in"] == "v26.4.0"


# -- the changes ----------------------------------------------------------------------------------------------------
def posts(gocd: FakeGocd) -> list[Request]:
    return [r for r in gocd.asked if r.method == "POST"]


def test_a_run_is_scheduled_once_with_its_headers_and_gocd_is_read_anew():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.refresh()
    answer = p.schedule("liminal-libs")
    assert answer["said"] == "Request to schedule pipeline liminal-libs accepted" and answer["ok"] is True
    [post] = posts(gocd)
    assert post.url == f"{URL}/api/pipelines/liminal-libs/schedule" and post.body is None
    assert (post.header("accept"), post.header("x-gocd-confirm"), post.header("authorization")) == (
        V1, "true", f"Bearer {TOKEN}")
    assert post.header("content-type") == "" and gocd.scheduled == ["liminal-libs"]
    # 0.2.1: what was read before the change is not what GoCD shows now, and the page's status reads nothing: the
    # change read GoCD anew itself
    assert [r.method for r in gocd.asked[3:]] == ["POST", "GET", "GET", "GET"]
    assert p.status()["signedIn"] == "with GOCD_TOKEN" and len(gocd.asked) == 7


def test_a_change_reads_anew_only_what_was_read_before_it():
    """The page that showed GoCD asked the change, so the change reads GoCD anew for it, made or refused. A change
    asked where nothing was read reads nothing after it; and a read that fails after a change leaves GoCD not read,
    never shown as it was before the change, the change's own answer said all the same."""
    gocd = FakeGocd()
    p = plugin(gocd)
    assert p.pause("liminal-libs")["ok"] is True
    assert [r.method for r in gocd.asked] == ["POST"]  # nothing read before it: nothing read after it
    assert p.status()["summary"] == NOT_READ and len(gocd.asked) == 1
    p.refresh()
    with pytest.raises(GocdError, match="HTTP 409"):  # refused by GoCD (already paused): read anew all the same
        p.pause("liminal-libs")
    assert [r.method for r in gocd.asked[4:]] == ["POST", "GET", "GET", "GET"]
    libs = next(r for r in table(p.status(), "Pipelines")["rows"] if text(r[0]) == "liminal-libs")
    assert text(libs[3]) == "Paused" and len(gocd.asked) == 8
    p._ask = lambda config, install: 1 / 0  # the read after the change fails of its own
    assert p.unpause("liminal-libs")["said"] == "Pipeline 'liminal-libs' unpaused successfully."
    assert p.status()["summary"] == NOT_READ and gocd.asked[-1].method == "POST"


def test_a_pause_says_its_cause_and_an_unpause_confirms_itself():
    gocd = FakeGocd()
    p = plugin(gocd)
    paused = p.pause("liminal-libs", "  waiting on\nthe release ")
    assert paused["said"] == "Pipeline 'liminal-libs' paused successfully."
    assert p.pause("liminal-platform")["lines"] == ["its cause: paused from Liminal's platform"]
    assert p.unpause("website")["said"] == "Pipeline 'website' unpaused successfully."
    first, second, third = posts(gocd)
    assert first.path == "/go/api/pipelines/liminal-libs/pause"
    assert first.json == {"pause_cause": "waiting on the release"}
    assert first.header("content-type") == "application/json" and first.header("x-gocd-confirm") == "true"
    assert second.json == {"pause_cause": "paused from Liminal's platform"}
    assert third.path == "/go/api/pipelines/website/unpause" and third.body is None
    assert third.header("x-gocd-confirm") == "true" and third.header("accept") == V1
    assert gocd.paused == {"liminal-libs", "liminal-platform"}


def test_what_gocd_refuses_is_said_in_its_own_words():
    gocd = FakeGocd()
    p = plugin(gocd)
    with pytest.raises(GocdError) as e:
        p.schedule("website")
    assert e.value.status == 409 and e.value.kind == "conflict"
    assert str(e.value) == ("POST /go/api/pipelines/website/schedule: HTTP 409: Failed to trigger pipeline [website] { "
                            "Pipeline [website] is paused }")
    with pytest.raises(GocdError, match="HTTP 404: Pipeline 'nowhere' not found."):
        p.unpause("nowhere")
    assert len(posts(gocd)) == 2  # each sent once, never again


@pytest.mark.parametrize("name", ["", "   ", "../admin", ".hidden", "a b", "a/b", "x" * 256, "pipe\nline", None])
def test_a_name_that_is_no_pipeline_s_is_refused_before_anything_is_sent(name):
    gocd = FakeGocd()
    p = plugin(gocd)
    for change in (p.schedule, p.pause, p.unpause):
        with pytest.raises(ValueError, match="not a pipeline's name"):
            change(name)
    assert gocd.asked == []


def test_a_pipeline_s_name_followed_by_a_line_break_is_refused_before_anything_is_sent():
    """The hooks take a name's spaces off; a caller of Server.change does not: a name and a line break after it is no
    name (matched whole), refused in the plugin's words, not left to the library's refusal of the path."""
    gocd = FakeGocd()
    with pytest.raises(ValueError, match="not a pipeline's name"):
        Server(URL, TOKEN, transport=gocd).change("schedule", "liminal-libs\n")
    assert gocd.asked == []


def test_a_change_goes_nowhere_when_gocd_url_is_no_address_to_ask():
    gocd = FakeGocd()
    p = plugin(gocd, env={"GOCD_URL": "http://ci.example.com:8153/go", "GOCD_TOKEN": TOKEN})
    with pytest.raises(ValueError, match="GoCD is not asked: GOCD_URL is http://ci.example.com:8153/go: plain http"):
        p.schedule("liminal-libs")
    assert gocd.asked == []


# -- where it is asked ----------------------------------------------------------------------------------------------
def test_a_redirect_is_said_and_never_followed():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (302, {"Location": f"https://sso.example.com/login?next=/go&t={TOKEN}"},
                                                b"")
    st = shown(plugin(gocd))
    assert st["valid"] is True and st["present"] is False
    assert st["summary"] == f"GoCD at {URL} sends its asks elsewhere: not followed"
    assert st["note"] == ("GoCD is not read: GET /go/api/version: HTTP 302, sending it on to "
                         f"https://sso.example.com/login: not followed (GoCD is asked at {URL} alone)")
    assert [r.url for r in gocd.asked] == [f"{URL}/api/version"]  # the address it pointed to is never asked
    assert TOKEN not in said(st)


def test_a_redirect_carrying_the_token_is_said_without_any_of_it():
    """Where a redirect points is said cut at 200 characters: the token is taken out first, as given and in either
    case, so no part of it is left where the cut falls."""
    gocd = FakeGocd()
    pad = "a" * (200 - len("https://sso.example.com/") - 30)  # the token across the cut
    gocd.answers[("GET", "/go/api/dashboard")] = (302, {"Location": f"https://sso.example.com/{pad}{TOKEN}/x"}, b"")
    gocd.answers[("GET", "/go/api/agents")] = (302, {"Location": f"https://sso.example.com/{TOKEN.upper()}"}, b"")
    gocd.answers[("POST", "/go/api/pipelines/liminal-libs/schedule")] = (307, {"Location": f"https://sso.example.com/"
                                                                                           f"{pad}{TOKEN}/x"}, b"")
    p = plugin(gocd)
    st = shown(p)
    assert st["valid"] is True and st["summary"] == f"GoCD at {URL} sends its asks elsewhere: not followed"
    assert "•••" in table(st, "Pipelines")["empty"] and "•••" in table(st, "Agents")["empty"]
    with pytest.raises(GocdError) as e:
        p.schedule("liminal-libs")
    words = said(st, p.refresh(), p.api_facts(), str(e.value))
    assert TOKEN[:12] not in words and TOKEN.upper()[:12] not in words


def test_plain_http_to_another_machine_is_never_asked():
    gocd = FakeGocd()
    st = shown(plugin(gocd, env={"GOCD_URL": "ci.example.com", "GOCD_TOKEN": TOKEN}))
    assert gocd.asked == [] and st["valid"] is True
    assert st["summary"] == "GoCD is not asked: GOCD_URL is no address to ask"
    assert st["note"].startswith("nothing is asked: GOCD_URL is http://ci.example.com:8153/go: plain http to another")
    assert "give GoCD's https address" in st["note"] and st["url"] == "none asked: GOCD_URL is no address to ask"
    assert st["tables"] == []


@pytest.mark.parametrize("typed, url", [
    ("", URL), ("127.0.0.1", URL), ("localhost:9000", "http://localhost:9000/go"), ("http://127.0.0.1:8153/go/", URL),
    ("https://ci.example.com", "https://ci.example.com/go"), ("https://ci.example.com:8443/gocd/go",
                                                               "https://ci.example.com:8443/gocd/go"),
    ("http://[::1]:8153", "http://[::1]:8153/go")])
def test_gocd_url_is_read_as_typed(typed, url):
    assert settings.address(typed) == url


@pytest.mark.parametrize("typed, words", [
    ("http://ci.example.com", "plain http to another machine"), ("http://me:secret@127.0.0.1", "no user name"),
    ("ftp://127.0.0.1", "not over ftp"), ("http://127.0.0.1:99999", "its port is a whole number")])
def test_gocd_url_that_is_no_address_to_ask_is_refused_in_words(typed, words):
    with pytest.raises(ValueError, match=words):
        settings.address(typed)


def test_https_to_another_machine_is_asked_there_alone():
    gocd = FakeGocd()
    st = shown(plugin(gocd, env={"GOCD_URL": "https://ci.example.com", "GOCD_TOKEN": TOKEN}))
    assert st["valid"] is True and {r.host for r in gocd.asked} == {"ci.example.com"}
    assert [r.url for r in gocd.asked][0] == "https://ci.example.com/go/api/version"


# -- what is kept -----------------------------------------------------------------------------------------------------
def test_the_status_reads_nothing_and_read_again_reads():
    """F1 (0.2.1): the status read GoCD once its 30 s were over, for whoever asked it, and so did present where GoCD
    is not installed. Now they send nothing, before a read and after it, however long ago that was; Read again reads,
    and what was read with other settings is not shown as these settings' own."""
    gocd, clock = FakeGocd(), Clock()
    p = plugin(gocd, clock=clock)
    st = p.status()
    assert gocd.asked == [] and st["valid"] is True and st["summary"] == NOT_READ and st["present"] is False
    assert "note" not in st and "problem" not in st and "version" not in st and "pipelines" not in st
    assert (st["installed"], st["url"], st["signedIn"]) == ("no", URL, "not asked yet (GOCD_TOKEN set)")
    assert st["readAt"] == "not yet (Read again asks GoCD now)" and st["forms"] == []
    assert [(t["title"], t["rows"], t["empty"]) for t in st["tables"]] == [
        ("Pipelines", [], "Not read: Read again asks GoCD"), ("Agents", [], "Not read: Read again asks GoCD")]
    assert st["actions"] == [READ_AGAIN] and p.present() is False and gocd.asked == []
    assert p.refresh()["said"].startswith("GoCD 25.3.0 at ") and len(gocd.asked) == 3  # one GET of each
    for later in (1.0, 31.0, 86400.0):  # what was read is kept: no status reads again, a minute or a day after
        clock.now = 1000.0 + later
        st = p.status()
        assert len(gocd.asked) == 3 and st["signedIn"] == "with GOCD_TOKEN" and len(table(st, "Pipelines")["rows"]) == 4
        assert p.present() is True and len(gocd.asked) == 3
    assert st["readAt"].endswith(" (Read again asks GoCD now)") and not st["readAt"].startswith("not yet")
    assert p.refresh()["said"].startswith("GoCD 25.3.0 at ") and len(gocd.asked) == 6  # Read again asks now
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": "another-token-of-the-users"})  # a setting changed
    st = p.status()
    assert st["summary"] == NOT_READ and "pipelines" not in st and st["forms"] == [] and len(gocd.asked) == 6
    assert "Signed in" not in p.api_facts()["GoCD API"] and "GoCD's server on this machine" not in p.api_facts()
    assert p.present() is False and len(gocd.asked) == 6  # nor is it there by what another token's read found
    assert p.refresh()["ok"] is True and len(gocd.asked) == 8  # its version, then the dashboard refusing it
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": TOKEN})  # the first settings again: their reading was replaced
    assert p.status()["summary"] == NOT_READ and len(gocd.asked) == 8


def test_what_of_the_settings_was_not_taken_is_said_before_any_read():
    gocd = FakeGocd()
    st = plugin(gocd, env={"GOCD_TOKEN": "gocd-pat-1234\ngocd-pat-5678"}).status()
    assert gocd.asked == [] and st["summary"] == NOT_READ and st["signedIn"] == "not asked yet (GOCD_TOKEN not set)"
    assert st["note"] == "GOCD_TOKEN holds a space or a line break: enter it again, alone (nothing is sent with it)"


def test_a_read_under_way_while_a_change_is_made_is_kept_by_no_one():
    """A read holds the dashboard as it was before a pause (by order: the stand-in holds its answer until the pause is
    answered); what it read is not kept, so the page never shows the pipeline as it was before the pause: it says not
    read yet, and Read again shows it paused."""
    gocd = Held()
    p = plugin(gocd)
    reader = threading.Thread(target=p.refresh, daemon=True)
    reader.start()
    try:
        assert gocd.reached.wait(10)  # the read holds the dashboard from before the pause
        assert p.pause("liminal-libs", "a release")["ok"] is True  # sent, answered, what was read forgotten
    finally:
        gocd.released.set()
    reader.join(10)
    before = len(gocd.asked)
    assert p.status()["summary"] == NOT_READ and len(gocd.asked) == before  # the read under way kept nothing
    st = shown(p)
    assert len(gocd.asked) == before + 3
    libs = next(r for r in table(st, "Pipelines")["rows"] if text(r[0]) == "liminal-libs")
    assert libs[3] == {"text": "Paused", "sub": "by admin: a release"}


def test_a_read_under_way_holds_up_no_other_asker(monkeypatch):
    """A read GoCD is slow to answer (held, by order) holds the read's lock. The status waits for no read (0.2.1: it
    reads nothing) and says what was read last, or not read yet; a second Read again waits AWAIT_S at most, then is
    answered with what was read last, else told GoCD is being read, asking GoCD nothing."""
    monkeypatch.setattr(plugin_platform_gocd, "AWAIT_S", 0.05)
    gocd = Held(holding=False)
    p = plugin(gocd)
    first = shown(p)
    gocd.holding = True
    reader = threading.Thread(target=p.refresh, daemon=True)  # a Read again GoCD is slow to answer
    reader.start()
    try:
        assert gocd.reached.wait(10)
        asked = len(gocd.asked)
        assert aside(asking.handed(p.status)) == first  # at once, what was read last (its page's asker carried over)
        again = aside(p.refresh)
        assert again is not None and again["said"] == first["summary"]  # after AWAIT_S, what was read last
        assert len(gocd.asked) == asked
    finally:
        gocd.released.set()
        reader.join(10)
    fresh = Held()  # nothing read yet
    q = plugin(fresh)
    reader = threading.Thread(target=q.refresh, daemon=True)
    reader.start()
    try:
        assert fresh.reached.wait(10)
        asked = len(fresh.asked)
        st = aside(q.status)
        assert st is not None and st["summary"] == NOT_READ and st["valid"] is True
        assert [t["title"] for t in st["tables"]] == ["Pipelines", "Agents"]
        again = aside(q.refresh)  # a second Read again: told GoCD is being read
        assert again is not None
        assert again["said"] == f"GoCD at {URL} is being read: a read begun earlier has not ended"
        assert aside(q.status)["summary"] == NOT_READ and len(fresh.asked) == asked  # and nothing of the wait is kept
    finally:
        fresh.released.set()
        reader.join(10)


def test_a_copy_the_registry_hands_out_keeps_the_same_reading():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.refresh()
    copy = p.with_(origin="the plugin directory's checkout")
    assert copy._rt is p._rt
    assert copy.status()["signedIn"] == "with GOCD_TOKEN"
    assert len(gocd.asked) == 3


def test_detached_it_forgets_what_it_read():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.refresh()
    assert p.api_facts()
    p.detach()
    assert p.api_facts() == {} and p.login is None
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": TOKEN})
    assert p.status()["summary"] == NOT_READ and len(gocd.asked) == 3
    p.refresh()
    assert len(gocd.asked) == 6


def test_its_settings_are_asked_of_its_login_alone():
    class Recording(EnvironmentLogin):
        def __init__(self):
            super().__init__(env={"GOCD_TOKEN": TOKEN, "GOCD_URL": URL, "OTHER_TOKEN": "x"})
            self.asked = []

        def variables(self, wanted):
            self.asked.append(tuple(wanted))
            return super().variables(wanted)

    p = plugin()
    p.login = Recording()
    shown(p)
    assert set(p.login.asked) == {("GOCD_URL", "GOCD_USER", "GOCD_TOKEN"), ("GOCD_SERVICES",)}  # 0.2.0: its placement
    assert [k.name for k in GocdPlugin.keys] == ["GOCD_URL", "GOCD_USER", "GOCD_TOKEN"]
    assert [k.secret for k in GocdPlugin.keys] == [False, False, True]


def test_a_login_that_cannot_be_asked_asks_nothing_of_gocd():
    class Broken(EnvironmentLogin):
        def variables(self, wanted):
            raise RuntimeError(f"no store holds {TOKEN}")

    gocd = FakeGocd()
    p = plugin(gocd)
    p.login = Broken()
    for st in (p.status(), shown(p)):  # said without a read, and a Read again asks nothing either
        assert gocd.asked == [] and st["note"] == "nothing is asked: the settings could not be read from the login: " \
                                                 "RuntimeError"
        # the login is what could not be read, not GOCD_URL
        assert st["summary"] == "GoCD is not asked: its settings could not be read from the login"
        assert st["url"] == "none asked: its settings could not be read from the login"
        assert st["tables"] == []


# -- the token, said nowhere ------------------------------------------------------------------------------------------
def test_the_token_is_never_in_any_answer_table_or_error():
    gocd = FakeGocd(token="another")  # it refuses the plugin's token, and says it back
    gocd.answers[("GET", "/go/api/dashboard")] = (401, {}, {"message": f"the token {TOKEN} is not valid"})
    p = plugin(gocd)
    st = shown(p)
    assert "•••" in st["note"] and TOKEN not in said(st, p.api_facts(), p.refresh(), repr(p), repr(p._config()))
    echoed = FakeGocd()  # an ask sent without the token (its version), answered with it all the same
    echoed.answers[("GET", "/go/api/version")] = (401, {}, {"message": f"no {TOKEN.upper()} here"})
    q = plugin(echoed)
    st = shown(q)
    assert "•••" in st["note"] and TOKEN.upper() not in said(st, q.api_facts(), q.refresh())
    refusal = {"message": f"Bearer {TOKEN} may not"}
    gocd.answers[("POST", "/go/api/pipelines/liminal-libs/schedule")] = (403, {}, refusal)
    with pytest.raises(GocdError) as e:
        p.schedule("liminal-libs")
    assert TOKEN not in str(e.value) and TOKEN not in said(p.api_facts())
    signed = FakeGocd()
    p = plugin(signed)
    st = shown(p)
    p.schedule("liminal-libs")
    assert st["valid"] is True and TOKEN not in said(st, p.api_facts(), p.status(), p.refresh())
    assert all(TOKEN not in json.dumps(f) for f in st["forms"])


def test_a_token_pasted_with_a_line_break_is_never_sent():
    gocd = FakeGocd()
    st = shown(plugin(gocd, env={"GOCD_TOKEN": "gocd-pat-1234\ngocd-pat-5678"}))
    assert all(r.header("authorization") == "" for r in gocd.asked)
    assert "gocd-pat-1234" not in said(st) and st["signedIn"] == "no: GOCD_TOKEN is not set"
    assert st["note"].endswith("(GOCD_TOKEN holds a space or a line break: enter it again, alone (nothing is sent "
                              "with it))")
