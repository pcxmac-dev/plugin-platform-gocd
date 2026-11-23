"""GoCD read at its address (a stand-in GoCD: stand_ins.FakeGocd) and drawn on the platform's page: offline and not
installed (how to install it), installed and stopped, reachable without a token, signed in (its pipelines and its
agents), a GoCD that asks no one to sign in; its version read with its versioned Accept header; the changes once
confirmed and the headers they go with; a redirect said and not followed; plain http to another machine never asked;
what was read kept and read again; the token said nowhere."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from liminal_libs.apps import EnvironmentLogin
from plugin_platform_gocd import READ_S, GocdPlugin, local, settings
from plugin_platform_gocd.server import GocdError
from stand_ins import TOKEN, URL, Clock, FakeGocd, Request, finder, plugin

V1, V4, V7 = (f"application/vnd.go.cd.v{n}+json" for n in (1, 4, 7))


def said(*answers) -> str:
    return json.dumps(answers, default=str)


def table(st: dict, title: str) -> dict:
    return next(t for t in st["tables"] if t["title"] == title)


def text(c) -> str:
    return c["text"] if isinstance(c, dict) and "text" in c else c


# -- offline, stopped, and how to install it ------------------------------------------------------------------------
def test_offline_and_not_installed_the_page_says_how_to_install_it():
    gocd = FakeGocd(offline=True)
    st = plugin(gocd).status()
    assert st["present"] is False and st["valid"] is False
    assert st["summary"] == f"GoCD is not installed here, and nothing answers at {URL}"
    assert st["why"].startswith(f"GoCD is not installed here, and nothing answers at {URL}: the table Install GoCD")
    assert (st["installed"], st["url"], st["signedIn"]) == ("no", URL, "not known: GoCD did not say (GOCD_TOKEN set)")
    [install] = st["tables"]
    assert install["title"] == "Install GoCD" and [r[0] for r in install["rows"]] == ["Windows", "Debian, Ubuntu",
                                                                                     "Fedora, RHEL"]
    assert "https://www.gocd.org/download/" in install["rows"][0][2] and "bundles the Java" in install["rows"][0][1]
    assert all(r[2].startswith("https://") for r in install["rows"])
    assert "installs and starts nothing" in install["note"]
    assert st["forms"] == [] and [a["hook"] for a in st["actions"]] == ["refresh"]
    [asked] = gocd.asked  # its version alone: nothing answered it
    assert (asked.method, asked.url) == ("GET", f"{URL}/api/version")
    assert asked.header("accept") == V1 and asked.header("authorization") == f"Bearer {TOKEN}"


def test_installed_and_stopped_the_page_says_to_start_it_and_starts_nothing():
    gocd = FakeGocd(offline=True)
    st = plugin(gocd, found=finder(files={r"C:\Program Files\Go Server"}, service=lambda n: "stopped")).status()
    assert st["present"] is True and st["valid"] is False
    assert st["summary"] == f"GoCD is installed here (its service Go Server is stopped), and nothing answers at {URL}"
    assert st["why"] == (f'the Windows service Go Server is stopped, and nothing answers at {URL}: start it (from '
                         'Windows\' Services, or sc start "Go Server" as an administrator); this plugin starts nothing')
    assert st["service"] == "Go Server: stopped"
    assert [t["title"] for t in st["tables"]] == ["Pipelines", "Agents"]
    assert table(st, "Pipelines")["empty"] == "Not read: GET /go/api/version: nothing listens at 127.0.0.1:8153"
    assert len(gocd.asked) == 1


def test_installed_on_linux_and_starting_the_page_says_it_takes_a_while():
    files = {"/usr/lib/systemd/system/go-server.service", "/run/systemd/system"}
    procs = {"/sys/fs/cgroup/system.slice/go-server.service/cgroup.procs": "812\n"}
    st = plugin(FakeGocd(offline=True), found=finder("linux", files, reads=procs)).status()
    assert st["why"].startswith(f"systemd's go-server.service is running, yet nothing answers at {URL}: GoCD takes")
    stopped = plugin(FakeGocd(offline=True), found=finder("linux", files)).status()
    assert "start it (sudo systemctl start go-server)" in stopped["why"]


# -- reachable, and signed in ---------------------------------------------------------------------------------------
def test_reachable_without_a_token_it_asks_for_one_and_reads_nothing_more():
    gocd = FakeGocd()
    st = plugin(gocd, env={}).status()
    assert st["present"] is True and st["valid"] is False
    assert st["summary"] == f"GoCD answers at {URL} and asks who you are: set GOCD_TOKEN"
    assert "set GOCD_TOKEN to a personal access token made in GoCD" in st["why"]
    assert st["signedIn"] == "no: GOCD_TOKEN is not set" and "version" not in st
    assert table(st, "Pipelines")["empty"] == table(st, "Agents")["empty"] == "Not read: GoCD asks who you are: set " \
                                                                              "GOCD_TOKEN"
    [asked] = gocd.asked  # the version, refused: neither the dashboard nor the agents asked
    assert asked.path == "/go/api/version" and asked.header("authorization") == "" and st["forms"] == []


def test_signed_in_it_reads_the_version_the_pipelines_and_the_agents_once_each():
    gocd = FakeGocd()
    st = plugin(gocd, env={"GOCD_TOKEN": TOKEN, "GOCD_USER": "ciara"}).status()
    assert [(r.method, r.path, r.header("accept")) for r in gocd.asked] == [
        ("GET", "/go/api/version", V1), ("GET", "/go/api/dashboard", V4), ("GET", "/go/api/agents", V7)]
    assert all(r.header("authorization") == f"Bearer {TOKEN}" and r.host == "127.0.0.1:8153" for r in gocd.asked)
    assert all(r.body is None and r.header("x-gocd-confirm") == "" for r in gocd.asked)  # reads: nothing to confirm
    assert st["present"] is True and st["valid"] is True and st["why"] == "" and "problem" not in st
    assert st["summary"] == (f"GoCD 25.3.0 at {URL} · 4 pipelines (1 building, 1 failed, 1 paused) · 3 agents "
                             "(1 building, 1 free)")
    assert st["version"] == "25.3.0 (build 20532, 1f2e3d4c5b6a)" and st["signedIn"] == "with GOCD_TOKEN as ciara"
    assert st["pipelines"] == "4 pipelines (1 building, 1 failed, 1 paused)"
    assert st["installed"] == "no, yet GoCD answers at its address (in WSL, a container or another machine)"


def test_the_pipelines_table_says_each_one_s_last_run_and_state():
    pipelines = table(plugin().status(), "Pipelines")
    assert [c["title"] for c in pipelines["columns"]] == ["Pipeline", "Last run", "Stages", "State", "Run", "Pause"]
    rows = {text(r[0]): r for r in pipelines["rows"]}
    assert list(rows) == ["liminal-libs", "liminal-platform", "nightly-backup", "website"]  # by group, then name
    libs = rows["liminal-libs"]
    assert libs[0] == {"text": "liminal-libs", "sub": "liminal"}
    scheduled = local(datetime(2026, 11, 22, 20, 58, 11, 539000, tzinfo=timezone.utc))  # this machine's time
    assert libs[1] == {"text": "41", "sub": f"by changes · {scheduled}"}  # its latest run: 41, not 40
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


def test_the_agents_table_says_each_one_s_system_state_and_work():
    agents = table(plugin().status(), "Agents")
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
    st = plugin().status()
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
    st = plugin(gocd, env={}).status()
    assert st["valid"] is True and st["signedIn"] == "not needed: this GoCD asks no one to sign in"
    assert len(gocd.asked) == 3 and all(r.header("authorization") == "" for r in gocd.asked)


def test_a_refused_token_is_said_and_a_new_one_asked_for():
    st = plugin(FakeGocd(token="another")).status()
    assert st["valid"] is False and st["summary"] == f"GoCD at {URL} refused the token"
    assert st["why"].startswith("GoCD refused the token: GET /go/api/version: HTTP 401: You are not authenticated!")
    assert st["signedIn"] == "no: GoCD refused GOCD_TOKEN"


def test_an_api_this_gocd_lacks_at_the_version_asked_is_said_and_the_rest_drawn():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/dashboard")] = (404, {}, {"message": "The url you are trying to reach appears to be "
                                                                       "incorrect."})
    st = plugin(gocd).status()
    assert st["valid"] is True and "may not have the v4 Dashboard API the plugin asks for" in st["problem"]
    assert table(st, "Pipelines")["empty"].startswith("Not read: GET /go/api/dashboard: HTTP 404: The url you are")
    assert len(table(st, "Agents")["rows"]) == 3 and st["forms"] == []


def test_what_answers_is_no_gocd_s():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (200, {"Content-Type": "application/json"}, {"name": "something else"})
    st = plugin(gocd).status()
    assert st["valid"] is False and st["present"] is False
    assert st["why"] == "GoCD is not read: what answered at /api/version says no version: it is no GoCD's answer"
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/version")] = (404, {}, {"message": "Not Found"})
    st = plugin(gocd).status()
    assert "(no GoCD answers at this address: is GOCD_URL GoCD's own, with its /go?)" in st["why"]


def test_what_gocd_says_of_an_api_version_it_retires_is_kept_in_its_facts():
    gocd = FakeGocd()
    gocd.answers[("GET", "/go/api/agents")] = (200, {"X-GoCD-API-Deprecated-In": "v26.1.0",
                                                     "X-GoCD-API-Removal-In": "v26.4.0"}, gocd.data["/go/api/agents"])
    p = plugin(gocd)
    p.status()
    facts = p.api_facts()["GoCD API"]
    assert facts["agents: x-gocd-api-deprecated-in"] == "v26.1.0"
    assert facts["agents: x-gocd-api-removal-in"] == "v26.4.0"


# -- the changes ----------------------------------------------------------------------------------------------------
def posts(gocd: FakeGocd) -> list[Request]:
    return [r for r in gocd.asked if r.method == "POST"]


def test_a_run_is_scheduled_once_with_its_headers_and_the_page_reads_again():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.status()
    answer = p.schedule("liminal-libs")
    assert answer["said"] == "Request to schedule pipeline liminal-libs accepted" and answer["ok"] is True
    [post] = posts(gocd)
    assert post.url == f"{URL}/api/pipelines/liminal-libs/schedule" and post.body is None
    assert (post.header("accept"), post.header("x-gocd-confirm"), post.header("authorization")) == (
        V1, "true", f"Bearer {TOKEN}")
    assert post.header("content-type") == "" and gocd.scheduled == ["liminal-libs"]
    before = len(gocd.asked)
    p.status()  # what was read was forgotten: GoCD asked again
    assert len(gocd.asked) == before + 3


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
    st = plugin(gocd).status()
    assert st["valid"] is False and st["present"] is False
    assert st["summary"] == f"GoCD at {URL} sends its asks elsewhere: not followed"
    assert st["why"] == ("GoCD is not read: GET /go/api/version: HTTP 302, sending it on to "
                         f"https://sso.example.com/login: not followed (GoCD is asked at {URL} alone)")
    assert [r.url for r in gocd.asked] == [f"{URL}/api/version"]  # the address it pointed to is never asked
    assert TOKEN not in said(st)


def test_plain_http_to_another_machine_is_never_asked():
    gocd = FakeGocd()
    st = plugin(gocd, env={"GOCD_URL": "ci.example.com", "GOCD_TOKEN": TOKEN}).status()
    assert gocd.asked == [] and st["valid"] is False
    assert st["summary"] == "GoCD is not asked: GOCD_URL is no address to ask"
    assert st["why"].startswith("nothing is asked: GOCD_URL is http://ci.example.com:8153/go: plain http to another")
    assert "give GoCD's https address" in st["why"] and st["url"] == "none asked: GOCD_URL is no address to ask"
    assert [t["title"] for t in st["tables"]] == ["Install GoCD"]
    assert table(st, "Install GoCD")["note"].startswith("GoCD's server is not installed here, and GOCD_URL is no")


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
    st = plugin(gocd, env={"GOCD_URL": "https://ci.example.com", "GOCD_TOKEN": TOKEN}).status()
    assert st["valid"] is True and {r.host for r in gocd.asked} == {"ci.example.com"}
    assert [r.url for r in gocd.asked][0] == "https://ci.example.com/go/api/version"


# -- what is kept -----------------------------------------------------------------------------------------------------
def test_what_was_read_is_kept_then_read_again():
    gocd, clock = FakeGocd(), Clock()
    p = plugin(gocd, clock=clock)
    p.status()
    p.status()
    p.present()
    assert len(gocd.asked) == 3  # one GET of each, kept READ_S
    clock.now += READ_S + 1
    p.status()
    assert len(gocd.asked) == 6
    assert p.refresh()["said"].startswith("GoCD 25.3.0 at ") and len(gocd.asked) == 9  # Read again asks now
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": "another-token-of-the-users"})  # a setting changed: asked at once
    assert p.status()["valid"] is False and len(gocd.asked) == 10


def test_a_copy_the_registry_hands_out_keeps_the_same_reading():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.status()
    copy = p.with_(origin="the plugin directory's checkout")
    assert copy._rt is p._rt
    copy.status()
    assert len(gocd.asked) == 3


def test_detached_it_forgets_what_it_read():
    gocd = FakeGocd()
    p = plugin(gocd)
    p.status()
    assert p.api_facts()
    p.detach()
    assert p.api_facts() == {} and p.login is None
    p.login = EnvironmentLogin(env={"GOCD_TOKEN": TOKEN})
    p.status()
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
    p.status()
    assert set(p.login.asked) == {("GOCD_URL", "GOCD_USER", "GOCD_TOKEN")}
    assert [k.name for k in GocdPlugin.keys] == ["GOCD_URL", "GOCD_USER", "GOCD_TOKEN"]
    assert [k.secret for k in GocdPlugin.keys] == [False, False, True]


def test_a_login_that_cannot_be_asked_asks_nothing_of_gocd():
    class Broken(EnvironmentLogin):
        def variables(self, wanted):
            raise RuntimeError(f"no store holds {TOKEN}")

    gocd = FakeGocd()
    p = plugin(gocd)
    p.login = Broken()
    st = p.status()
    assert gocd.asked == [] and st["why"] == "nothing is asked: the settings could not be read from the login: " \
                                             "RuntimeError"


# -- the token, said nowhere ------------------------------------------------------------------------------------------
def test_the_token_is_never_in_any_answer_table_or_error():
    gocd = FakeGocd(token="another")  # it refuses the plugin's token, and says it back
    gocd.answers[("GET", "/go/api/version")] = (401, {}, {"message": f"the token {TOKEN} is not valid"})
    p = plugin(gocd)
    st = p.status()
    assert "•••" in st["why"] and TOKEN not in said(st, p.api_facts(), p.refresh(), repr(p), repr(p._config()))
    refusal = {"message": f"Bearer {TOKEN} may not"}
    gocd.answers[("POST", "/go/api/pipelines/liminal-libs/schedule")] = (403, {}, refusal)
    with pytest.raises(GocdError) as e:
        p.schedule("liminal-libs")
    assert TOKEN not in str(e.value) and TOKEN not in said(p.api_facts())
    signed = FakeGocd()
    p = plugin(signed)
    st = p.status()
    p.schedule("liminal-libs")
    assert st["valid"] is True and TOKEN not in said(st, p.api_facts(), p.status(), p.refresh())
    assert all(TOKEN not in json.dumps(f) for f in st["forms"])


def test_a_token_pasted_with_a_line_break_is_never_sent():
    gocd = FakeGocd()
    st = plugin(gocd, env={"GOCD_TOKEN": "gocd-pat-1234\ngocd-pat-5678"}).status()
    assert all(r.header("authorization") == "" for r in gocd.asked)
    assert "gocd-pat-1234" not in said(st) and st["signedIn"] == "no: GOCD_TOKEN is not set"
    assert st["why"].endswith("(GOCD_TOKEN holds a space or a line break: enter it again, alone (nothing is sent "
                              "with it))")
