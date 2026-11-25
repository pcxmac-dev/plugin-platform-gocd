"""0.2.0: GoCD's server and agent in containers, through a container plugin's plans (the library's ContainedService,
1.94.0), on the library's stand-ins alone (machines/servicestandins.py) and GoCD as FakeGocd: no docker, no process, no
socket. Its sign-in is seeded as a hash, it runs on this PC alone until that sign-in answers, and its data sharing is
switched off once it answers."""
from __future__ import annotations

import base64
import time

import re

import pytest

from liminal_libs.instances import Refusal
from liminal_libs.machines.containedservice import UNREAD, Pace, sha1_b64
from liminal_libs.machines.servicestandins import ServiceWorld

from plugin_platform_gocd import GocdPlugin, recipe
from stand_ins import FakeGocd, finder

DIG = "sha256:" + "c" * 64
PASSWORD = "correct-horse-battery-9"
SHARING = ("PATCH", "/go/api/data_sharing/settings")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s
        time.sleep(0.002)


def pins(digest=DIG):
    return {system: {part: {**pin, "digest": digest} for part, pin in parts.items()}
            for system, parts in recipe.PINS.items()}


def world(tmp_path, pairs=None, gocd=None, digest=DIG):
    c = Clock()
    g = gocd or FakeGocd()
    g.answers[SHARING] = (200, {}, {"_embedded": {"allow": False}})
    p = GocdPlugin(finder=finder(), transport=g, clock=c, pace=Pace(clock=c, sleep=c.sleep), pins=pins(digest))
    w = ServiceWorld(p, pairs={"GOCD_ADMIN_PASSWORD": PASSWORD} if pairs is None else pairs, folder=tmp_path)
    return w, p, g


def test_its_shipped_pins_are_read_and_an_unread_one_is_refused(tmp_path):
    # read from Docker Hub on 2026-11-25 (manifests only); an unread pin is still refused
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", pin["digest"]) and pin["digest"] != UNREAD and pin["size"] > 0 for parts in recipe.PINS.values() for pin in parts.values())
    w, p, _ = world(tmp_path, digest=UNREAD)
    w.grant()
    with pytest.raises(Refusal, match="not pinned by digest yet"):
        w.ask("service_install", w.HOST, w.TARGET, "ci", "no")


def test_it_is_never_installed_open_its_password_is_needed_first(tmp_path):
    w, p, _ = world(tmp_path, pairs={})
    w.grant()
    with pytest.raises(Refusal, match="set GOCD_ADMIN_PASSWORD"):
        w.ask("service_install", w.HOST, w.TARGET, "ci", "no")
    w.login.env["GOCD_ADMIN_PASSWORD"] = "short"
    with pytest.raises(Refusal, match="12 characters at least"):
        w.ask("service_install", w.HOST, w.TARGET, "ci", "no")


def test_it_is_installed_on_this_pc_alone_first(tmp_path):
    w, p, _ = world(tmp_path)
    w.grant()
    with pytest.raises(Refusal, match="this PC alone first"):
        w.ask("service_install", w.HOST, w.TARGET, "ci", "yes")
    assert p.LAN_FIRST is False and [c["value"] for c in next(
        f for f in p.status()["forms"] if f["id"] == "install")["fields"][3]["choices"]] == ["no"]


def test_its_install_seeds_a_hash_never_the_password_and_runs_an_agent_beside_it(tmp_path):
    w, p, g = world(tmp_path)
    end = w.install("ci", "no")
    assert end["ok"], end
    files = w.fake.volumes["liminal-gocd-ci-godata"]["files"]
    assert files[recipe.PASSWD].decode() == f"admin:{sha1_b64(PASSWORD)}\n"
    assert b"cd.go.authentication.passwordfile" in files[recipe.CONFIG]
    assert all(PASSWORD not in " ".join(c["argv"]) for c in w.fake.calls)
    assert all(PASSWORD.encode() not in v for v in files.values())
    made = w.fake.argv_of("create")
    assert [a[a.index("--name") + 1] for a in made] == ["liminal-gocd-ci-server", "liminal-gocd-ci-agent"]
    assert "-p 127.0.0.1:8153:8153/tcp" in " ".join(made[0])
    assert "GO_SERVER_URL=http://liminal-gocd-ci-server:8153/go" in " ".join(made[1])
    assert PASSWORD not in str(p.placements()) and PASSWORD not in str(end)


def test_its_data_sharing_is_switched_off_as_its_admin_at_its_here_alone(tmp_path):
    w, p, g = world(tmp_path)
    assert w.install("ci", "no")["ok"]
    [patch] = [r for r in g.asked if (r.method, r.path) == SHARING]
    assert patch.url.startswith("http://127.0.0.1:8153/go/") and patch.json == {"allow": False}
    assert patch.header("authorization") == "Basic " + base64.b64encode(f"admin:{PASSWORD}".encode()).decode()


def test_expose_opens_it_only_once_its_sign_in_answers(tmp_path):
    open_gocd = FakeGocd(secured=False)
    w, p, _ = world(tmp_path, gocd=open_gocd)
    assert w.install("ci", "no")["ok"]
    with pytest.raises(Refusal, match="its sign-in is not on"):
        w.ask("service_change", "expose", "ci", "on")
    open_gocd.secured = True
    assert w.through(w.ask("service_change", "expose", "ci", "on"))["ok"]
    assert "-p 8153:8153/tcp" in " ".join(w.fake.argv_of("create")[-2]) and p.placement("ci")["lan"] is True


def test_its_address_is_its_containers_port_unless_gocd_url_is_set(tmp_path):
    w, p, _ = world(tmp_path)
    assert w.install("ci", "no", "no", 2048, 8154)["ok"]
    assert p._config().url == "http://127.0.0.1:8154/go"


def test_on_windows_containers_it_is_not_yet(tmp_path):
    with pytest.raises(Refusal, match="not yet, decision 14"):
        recipe.spec("windows", "ci", {}, PASSWORD, pins())
