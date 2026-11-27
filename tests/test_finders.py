"""Where GoCD's server is installed, on each system, from the finder's stand-ins (nothing of this machine is looked at,
but for the service manager read for real on Windows): Windows' service Go Server and its folder, systemd's
go-server.service with its state from systemd's control groups, GoCD's Linux folder and init script, and another system,
where nothing is looked for; present() says so without asking GoCD anything."""
from __future__ import annotations

import ctypes
import os

import pytest

from plugin_platform_gocd import finders
from plugin_platform_gocd.finders import Finder, Install
from stand_ins import FakeGocd, finder, plugin

UNIT = "/usr/lib/systemd/system/go-server.service"
PROCS = "/sys/fs/cgroup/system.slice/go-server.service/cgroup.procs"


def test_on_windows_its_service_and_its_folder():
    asked = []
    f = finder(files={r"C:\Program Files\Go Server"}, service=lambda name: asked.append(name) or "running")
    i = f.find()
    assert asked == ["Go Server"]
    assert (i.installed, i.system, i.service, i.folder, i.state) == (True, "windows", "Go Server",
                                                                     r"C:\Program Files\Go Server", "running")
    assert i.how == "the Windows service Go Server"
    assert i.line() == r"yes: the Windows service Go Server (C:\Program Files\Go Server)"


def test_on_windows_its_folder_alone_under_any_program_files():
    env = {"ProgramFiles": r"C:\Program Files", "ProgramFiles(x86)": r"C:\Program Files (x86)"}
    i = finder(files={r"C:\Program Files (x86)\Go Server"}, env=env).find()
    assert (i.installed, i.service, i.folder, i.state) == (True, "", r"C:\Program Files (x86)\Go Server", "")
    assert i.line() == r"yes: the folder C:\Program Files (x86)\Go Server, with no service Go Server"


def test_on_windows_a_service_whose_state_is_not_this_users_to_read():
    i = finder(service=lambda name: "").find()
    assert (i.installed, i.service, i.state) == (True, "Go Server", "")


def test_on_windows_a_service_manager_that_cannot_be_asked_leaves_the_folder_to_say():
    def broken(name):
        raise OSError("the service manager could not be opened (error 5)")
    i = finder(service=broken).find()
    assert not i.installed and "could not be asked" in i.note and i.line().startswith("no (whether the service")
    i = finder(files={r"C:\Program Files\Go Server"}, service=broken).find()
    assert i.installed and i.how == r"the folder C:\Program Files\Go Server" and "with no service" not in i.line()


def test_on_windows_nothing_found():
    i = finder().find()
    assert i == Install(False, "windows") and i.line() == "no" and i.how == ""


def test_on_linux_its_unit_runs_while_its_control_group_holds_a_process():
    files = {UNIT, "/usr/share/go-server", "/run/systemd/system"}
    i = finder("linux", files, reads={PROCS: "1234\n1250\n"}).find()
    assert (i.installed, i.system, i.service, i.unit_file, i.folder, i.state) == (
        True, "linux", "go-server.service", UNIT, "/usr/share/go-server", "running")
    assert i.line() == f"yes: systemd's go-server.service ({UNIT}, /usr/share/go-server)"
    assert finder("linux", files, reads={PROCS: ""}).find().state == "stopped"  # a group with no process left in it
    assert finder("linux", files).find().state == "stopped"  # no group: systemd runs, and not it
    v1 = "/sys/fs/cgroup/systemd/system.slice/go-server.service/cgroup.procs"
    assert finder("linux", files, reads={v1: "4321\n"}).find().state == "running"  # cgroup v1's layout


def test_on_linux_the_user_s_own_unit_file_comes_first():
    files = {"/etc/systemd/system/go-server.service", UNIT, "/run/systemd/system"}
    assert finder("linux", files).find().unit_file == "/etc/systemd/system/go-server.service"


def test_on_linux_without_systemd_its_state_is_not_known():
    i = finder("linux", {UNIT}).find()
    assert i.installed and i.state == "" and "systemd does not run this system" in i.note


def test_on_linux_an_init_script_systemd_runs_is_the_unit_its_generator_made():
    """GoCD's install made only its init script (systemd not running yet, as in a WSL distribution before it is turned
    on); systemd now runs it as go-server.service, the unit its SysV generator writes to generator.late: found as that
    unit, its state read from its control group."""
    late = "/run/systemd/generator.late/go-server.service"
    files = {"/etc/init.d/go-server", "/usr/share/go-server", "/run/systemd/system", late}
    i = finder("linux", files, reads={PROCS: "812\n"}).find()
    assert (i.service, i.unit_file, i.init_script, i.state) == ("go-server.service", late, "/etc/init.d/go-server",
                                                                "running")
    assert i.line() == f"yes: systemd's go-server.service ({late}, /etc/init.d/go-server, /usr/share/go-server)"
    assert finder("linux", files).find().state == "stopped"
    # no unit made of it (a systemd that runs no init script, as from systemd 258): its state is not known
    i = finder("linux", {"/etc/init.d/go-server", "/run/systemd/system"}).find()
    assert (i.installed, i.service, i.state) == (True, "", "")


def test_on_linux_its_folder_or_its_init_script_alone():
    i = finder("linux", {"/usr/share/go-server"}).find()
    assert (i.installed, i.service, i.state, i.how) == (True, "", "", "the folder /usr/share/go-server")
    i = finder("linux", {"/etc/init.d/go-server", "/usr/share/go-server"}).find()
    assert i.how == "the init script /etc/init.d/go-server"
    assert i.line() == "yes: the init script /etc/init.d/go-server (/usr/share/go-server)"
    assert finder("linux").find() == Install(False, "linux")


def test_elsewhere_nothing_is_looked_for():
    looked = []
    f = Finder(system="darwin", env={}, exists=lambda p: looked.append(p) or True, read=lambda p: looked.append(p),
               service=lambda n: looked.append(n))
    i = f.find()
    assert i == Install(False, "darwin") and looked == []
    assert i.line() == "not looked for on darwin: its address alone says whether GoCD is there"


def test_present_by_its_service_asks_nothing_of_gocd():
    gocd = FakeGocd()
    p = plugin(gocd, found=finder(service=lambda name: "stopped"))
    assert p.present() is True and gocd.asked == []


def test_present_when_not_installed_is_whether_gocd_answered_when_it_was_last_read():
    gocd = FakeGocd()
    p = plugin(gocd)
    assert p.present() is False and gocd.asked == []  # 0.2.1: present asks GoCD nothing, and nothing was read yet
    p.refresh()
    assert p.present() is True
    assert {r.host for r in gocd.asked} == {"127.0.0.1:8153"} and gocd.asked[0].path == "/go/api/version"
    refused = FakeGocd(token="another")  # it answers, and refuses the token: GoCD is there
    q = plugin(refused)
    q.refresh()
    assert q.present() is True and [r.path for r in refused.asked] == ["/go/api/version", "/go/api/dashboard"]
    offline = FakeGocd(offline=True)
    o = plugin(offline)
    o.refresh()
    assert o.present() is False and len(offline.asked) == 1


def test_a_finder_that_fails_is_said_and_nothing_found():
    class Broken(Finder):
        def find(self):
            raise RuntimeError("no")
    p = plugin(FakeGocd(offline=True), found=Broken())
    st = p.status()
    assert st["present"] is False and "could not be read: RuntimeError: no" in st["installed"]


def _display_name(service: str) -> str:
    """A service's display name as this Windows says it, in its own language (GetServiceDisplayNameW: read only)."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.OpenSCManagerW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    adv.OpenSCManagerW.restype = ctypes.c_void_p
    adv.GetServiceDisplayNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                           ctypes.POINTER(ctypes.c_uint32)]
    adv.CloseServiceHandle.argtypes = [ctypes.c_void_p]
    manager = adv.OpenSCManagerW(None, None, finders.SC_MANAGER_CONNECT)
    assert manager, ctypes.get_last_error()
    try:
        size = ctypes.c_uint32(finders.KEY_CHARS)
        name = ctypes.create_unicode_buffer(finders.KEY_CHARS)
        assert adv.GetServiceDisplayNameW(manager, service, name, ctypes.byref(size)), ctypes.get_last_error()
        return name.value
    finally:
        adv.CloseServiceHandle(manager)


@pytest.mark.skipif(os.name != "nt", reason="Windows' service manager")
def test_the_service_manager_is_read_for_real():
    """Read only: the service manager says a service's state (RpcSs runs on every Windows), by its name and by its
    display name ("Remote Procedure Call (RPC)" in English: GoCD's installer names its service by one or the other),
    and that a name is no service's; nothing is started, nothing changed."""
    assert finders.windows_service("RpcSs") == "running"
    display = _display_name("RpcSs")
    assert display and display != "RpcSs" and finders.windows_service(display) == "running"
    assert finders.windows_service("Liminal no such service 4f1c") is None


@pytest.mark.skipif(os.name == "nt", reason="off Windows")
def test_off_windows_there_is_no_service_manager_to_ask():
    with pytest.raises(OSError):
        finders.windows_service("Go Server")
