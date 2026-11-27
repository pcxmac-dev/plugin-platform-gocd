"""The tests' own guard (conftest.py): while a test runs, every way out (a process started, a connection made, a name
looked up) is refused with `Reached`, a BaseException that no `except Exception` of the plugin's or the library's turns
into an answer, and a test that reached for one fails at its end, whatever caught it. Nothing here starts a process or
makes a connection: each refused event is raised by hand (sys.audit), and the one real path tried, the library's own
transport where a test gives no stand-in, would meet nothing even past the guard (port 1 of this machine, no token)."""
from __future__ import annotations

import sys

import pytest

from conftest import REFUSED, Reached
from liminal_libs.apps import EnvironmentLogin
from plugin_platform_gocd import GocdPlugin
from stand_ins import finder


@pytest.mark.parametrize("event", sorted(REFUSED))
def test_every_way_out_is_refused_while_a_test_runs(event, nothing_runs):
    with pytest.raises(Reached):
        sys.audit(event, "a stand-in's argument")
    assert nothing_runs == [event]  # kept, so the test would fail at its end had anything caught it
    nothing_runs.clear()  # this test's own refusal: its end does not fail it


def test_a_plugin_given_no_stand_in_is_refused_whatever_the_endpoint_catches(nothing_runs):
    """A GocdPlugin made without transport= sends through the library's requests transport: the guard refuses its name
    lookup with a BaseException, which the Endpoint's `except Exception` cannot turn into "no answer" (a page whose
    words a test would pass)."""
    p = GocdPlugin(finder=finder(), transport=None)
    p.login = EnvironmentLogin(env={"GOCD_URL": "http://127.0.0.1:1/go"})
    assert p.status()["signedIn"].startswith("not asked yet") and nothing_runs == []  # 0.2.1: a status reaches nothing
    with pytest.raises(Reached):
        p.refresh()
    assert nothing_runs == ["socket.getaddrinfo"]
    nothing_runs.clear()
