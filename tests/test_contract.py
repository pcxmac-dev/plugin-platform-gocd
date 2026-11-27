"""The plugin conforms to the class contract (plugin API 2.2: liminal_libs.sources.conformance, read from the plugin
alone, nothing run): a machine plugin of the platform, drawn under its Continuous Integration plugins, its hooks the
machine kind's and its own, its settings declared as the login keeps them, its version, floor and entry point as
pyproject says them, and what it says of the interface it shares (the Internal API tab's words) sound by the tab's own
rules."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import liminal_libs
import plugin_platform_gocd as module
from liminal_libs.sources.conformance import assert_module_conforms
from liminal_libs.sources.keys import refusal
from liminal_libs.ui import STATIC

PYPROJECT = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")


def test_the_plugin_conforms_to_the_class_contract():
    found = assert_module_conforms(module)
    assert [p.name for p in found] == ["gocd"] and all(p.api == "2.2" and not p.is_record for p in found)
    p = found[0]
    assert (p.SYSTEM, p.KIND, p.title, p.order) == ("platform", "machine", "GoCD", 771)
    assert p.interface()["apis"] == [a.name for a in p.apis]


def test_it_is_drawn_under_the_platforms_continuous_integration_plugins():
    """Its section of the platform's list (the user, 2026-11-22: a Continuous Integration class of plugins): "ci"; a
    platform that does not draw it yet draws the plugin under Machine plugins."""
    assert {p.SECTION for p in assert_module_conforms(module)} == {"ci"}


def test_its_hooks_are_the_machine_kinds_and_its_own():
    p = module.MACHINE
    assert set(p.interface()["hooks"]) == {"present", "status", "refresh", "schedule", "pause", "unpause", "hosts",
                                           "service_install", "service_change", "service_carry", "service_log",
                                           "service_forget"}
    assert p.HOOKS[-4:] == ("refresh", "schedule", "pause", "unpause")
    assert p.STEPS == () and p.JOB_HOOKS == ("service_carry",)  # its containers' carry, the one job
    assert not p.gives("setup") and not p.gives("run") and not p.gives("instances")


def test_its_changes_are_asked_from_its_page_alone():
    """Its three changes are page-only (PAGE_ONLY_HOOKS, liminal-libs 1.66.0's apps/asking.py): another plugin's ask
    of one (an AI harness, a protocol plugin passing on an agent's call) is refused, the page's is taken. So is Read
    again since 0.2.1, the one that reads GoCD with your token (test_who_asks.py); its status and present, which ask
    GoCD nothing, are anyone's."""
    asking = pytest.importorskip("liminal_libs.apps.asking")
    p = module.MACHINE
    assert p.PAGE_ONLY_HOOKS == ("schedule", "pause", "unpause", "refresh")
    for change in p.PAGE_ONLY_HOOKS:
        assert asking.refusal(p, change, "a-harness") and asking.refusal(p, change, None)
        assert asking.refusal(p, change, asking.PAGE) == ""
    assert asking.refusal(p, "status", "a-harness") == asking.refusal(p, "present", "a-harness") == ""


def test_its_settings_are_declared_as_the_login_keeps_them():
    names = [k.name for k in module.MACHINE.keys]
    assert names == ["GOCD_URL", "GOCD_USER", "GOCD_TOKEN"] and all(refusal(n) is None for n in names)
    assert [k.pair for k in module.MACHINE.keys] == ["gocd-url", "gocd-user", "gocd-token"]
    token = module.MACHINE.keys[2]
    assert token.secret is True and "bearer" in token.hint and not token.hint.startswith("optional")
    assert all(k.hint.startswith("optional") and not k.secret for k in module.MACHINE.keys[:2])


def test_its_icon_is_one_the_platforms_page_draws():
    """The tray draws the icon by its name in the library's icons.js: a name it does not have draws nothing."""
    assert module.MACHINE.ICON == "gocd"
    drawn = set(re.findall(r"^\s*([a-z]+):\s*'", (STATIC / "icons.js").read_text(encoding="utf-8"), re.M))
    if "gocd" not in drawn:
        pytest.skip("the library's icons.js draws no gocd mark yet: the tray shows none for the plugin until it does")


def test_its_version_floor_and_entry_point_are_pyprojects():
    assert re.search(r'^version = "([^"]+)"', PYPROJECT, re.M).group(1) == module.__version__ == "0.2.1"
    assert re.search(r'"liminal-libs>=([0-9.]+)"', PYPROJECT).group(1) == "1.94.0"  # ContainedService
    assert tuple(int(x) for x in liminal_libs.__version__.split(".")[:2]) >= (1, 62)
    assert '[project.entry-points."liminal.providers"]\ngocd = "plugin_platform_gocd"' in PYPROJECT


def test_what_it_says_of_its_interface_is_sound():
    """The Internal API tab's rules (liminal-libs 1.63.0's internal.problems): its declarations name its own hooks, a
    read is no job and accepts no refusal, every hook it defines says what it is, its notes are short."""
    internal = pytest.importorskip("liminal_libs.internal")
    assert internal.problems(module.MACHINE) == []
    assert "refresh" not in internal.declared(module.MACHINE, "READ_HOOKS")  # 0.2.1: its page's alone
    assert {"present", "status", "hosts"} <= set(internal.declared(module.MACHINE, "READ_HOOKS"))  # its bases' reads
    assert 1 <= len(module.MACHINE.INTERNAL_NOTES) <= 40 and all(len(n) <= 400 for n in module.MACHINE.INTERNAL_NOTES)
