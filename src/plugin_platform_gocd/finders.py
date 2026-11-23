"""GoCD's server on this machine: whether it is installed, how and where, and its service's state, read without
starting anything (no process, no window, nothing sent); and how to install it where it is not.

- Windows: the service GoCD's installer makes (Go Server), asked of the service manager by its name or its display
  name (advapi32's OpenSCManagerW, OpenServiceW, GetServiceKeyNameW and QueryServiceStatus, which a user signed in
  here may ask, by a service's default security),
  and the folder it installs into (%ProgramFiles%\\Go Server).
- Linux: systemd's unit go-server.service (its unit file in one of systemd's folders, its generators' among them: an
  init script systemd runs, through its SysV generator before systemd 258, is a unit in /run/systemd/generator.late),
  the folder GoCD's packages install into (/usr/share/go-server) and their init script (/etc/init.d/go-server). The
  unit's state is read from systemd's control groups, so systemctl is never run: while systemd runs this system
  (/run/systemd/system is there, sd_booted's own test), a service that runs has its group under system.slice, holding
  its processes, and one that does not has none. An init script no unit stands for has no state read.
- Anywhere else nothing is looked for: GoCD's address alone says whether it is there.

`Finder` takes stand-ins for all of it (a test's): the system, the environment, whether a path is there, a small
file's text, and the service manager's answer."""
from __future__ import annotations

import ctypes
import functools
import ntpath
import os
import posixpath
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass

SERVICE = "Go Server"  # the Windows service GoCD's installer makes, by its name or its display name
FOLDER = "Go Server"  # the folder it installs into, under Program Files
PROGRAM_FILES = ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")  # Windows' variables naming Program Files
UNIT = "go-server.service"  # systemd's unit GoCD's Linux packages run the server as
# where systemd reads a system unit's file, in its own order (systemd.unit: an earlier one wins), its generators'
# folders among them: /run/systemd/generator.late holds the unit its SysV generator makes of an init script
UNIT_DIRS = ("/run/systemd/generator.early", "/etc/systemd/system", "/run/systemd/system", "/run/systemd/generator",
             "/usr/local/lib/systemd/system", "/usr/lib/systemd/system", "/run/systemd/generator.late",
             "/lib/systemd/system")
LINUX_FOLDER = "/usr/share/go-server"  # where GoCD's deb and rpm packages install the server
INIT_SCRIPT = "/etc/init.d/go-server"
SYSTEMD = "/run/systemd/system"  # there while systemd runs this system
SLICES = ("/sys/fs/cgroup/system.slice", "/sys/fs/cgroup/unified/system.slice",
          "/sys/fs/cgroup/systemd/system.slice")  # a system service's control group: cgroup v2, hybrid, v1
READ_MOST = 1 << 16  # bytes of a control group's list of processes read at most

# the service manager's words for a service's state (SERVICE_STATUS.dwCurrentState), as the page says them
STATES = {1: "stopped", 2: "starting", 3: "stopping", 4: "running", 5: "resuming", 6: "pausing", 7: "paused"}
SC_MANAGER_CONNECT, SERVICE_QUERY_STATUS = 0x0001, 0x0004
ERROR_ACCESS_DENIED, ERROR_SERVICE_DOES_NOT_EXIST = 5, 1060
KEY_CHARS = 512  # a service's name, in characters (Windows allows 256)


def this_system() -> str:
    """This machine's system as the finder names it: windows, linux, or Python's own word for another (darwin)."""
    if sys.platform.startswith("win"):
        return "windows"
    return "linux" if sys.platform.startswith("linux") else sys.platform


@dataclass(frozen=True)
class Install:
    """GoCD's server as found here: installed or not, on which system, its service (the Windows service's name, the
    systemd unit's) with its unit file, its folder, its init script, the service's state ("" when the system cannot
    say, or there is no service), and why something could not be looked at ("" when all could)."""

    installed: bool
    system: str
    service: str = ""
    unit_file: str = ""
    folder: str = ""
    init_script: str = ""
    state: str = ""
    note: str = ""

    @property
    def how(self) -> str:
        """How it is installed, in words: its service, else its init script, else its folder ("" when it is not)."""
        if self.service:
            return f"the Windows service {self.service}" if self.system == "windows" else f"systemd's {self.service}"
        if self.init_script:
            return f"the init script {self.init_script}"
        return f"the folder {self.folder}" if self.folder else ""

    def line(self) -> str:
        """Whether it is installed, in one line, as the page's facts say it."""
        if not self.installed:
            if self.system not in ("windows", "linux"):
                return f"not looked for on {self.system}: its address alone says whether GoCD is there"
            return "no" + (f" ({self.note})" if self.note else "")
        where = [x for x in (self.unit_file, self.init_script if self.service else "",
                             self.folder if self.service or self.init_script else "") if x]
        said = f"yes: {self.how}" + (f" ({', '.join(where)})" if where else "")
        if self.system == "windows" and not self.service and not self.note:
            said += f", with no service {SERVICE}"
        return said + (f"; {self.note}" if self.note else "")


def read_small(path: str) -> str | None:
    """A small file's text (READ_MOST bytes at most): None when it is not there or cannot be read."""
    try:
        with open(path, "rb") as f:
            return f.read(READ_MOST).decode("utf-8", "replace")
    except OSError:
        return None


class _Status(ctypes.Structure):  # SERVICE_STATUS, seven DWORDs
    _fields_ = [("type", ctypes.c_uint32), ("state", ctypes.c_uint32), ("accepted", ctypes.c_uint32),
                ("exit_code", ctypes.c_uint32), ("own_exit_code", ctypes.c_uint32), ("checkpoint", ctypes.c_uint32),
                ("wait_hint", ctypes.c_uint32)]


@functools.lru_cache(maxsize=1)
def _advapi32():
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.OpenSCManagerW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    adv.OpenSCManagerW.restype = ctypes.c_void_p
    adv.OpenServiceW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32]
    adv.OpenServiceW.restype = ctypes.c_void_p
    adv.GetServiceKeyNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                       ctypes.POINTER(ctypes.c_uint32)]
    adv.GetServiceKeyNameW.restype = ctypes.c_int
    adv.QueryServiceStatus.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Status)]
    adv.QueryServiceStatus.restype = ctypes.c_int
    adv.CloseServiceHandle.argtypes = [ctypes.c_void_p]
    adv.CloseServiceHandle.restype = ctypes.c_int
    return adv


def windows_service(name: str) -> str | None:
    """A Windows service's state by its name or its display name (STATES' words): None when there is no such service,
    "" when there is one whose state Windows does not let this user read; OSError when the service manager cannot be
    asked (or this is not Windows). Asked of the service manager, which starts nothing and changes nothing."""
    if os.name != "nt":
        raise OSError("there is no Windows service manager on this system")
    adv = _advapi32()
    manager = adv.OpenSCManagerW(None, None, SC_MANAGER_CONNECT)
    if not manager:
        raise OSError(f"the service manager could not be opened (error {ctypes.get_last_error()})")
    try:
        handle = adv.OpenServiceW(manager, name, SERVICE_QUERY_STATUS)
        error = 0 if handle else ctypes.get_last_error()
        if not handle and error == ERROR_SERVICE_DOES_NOT_EXIST:  # not a service's name: perhaps its display name
            size = ctypes.c_uint32(KEY_CHARS)
            key = ctypes.create_unicode_buffer(KEY_CHARS)
            if not adv.GetServiceKeyNameW(manager, name, key, ctypes.byref(size)) or not key.value:
                return None  # no service has that name, nor that display name
            handle = adv.OpenServiceW(manager, key.value, SERVICE_QUERY_STATUS)
            error = 0 if handle else ctypes.get_last_error()
        if not handle:
            if error == ERROR_SERVICE_DOES_NOT_EXIST:
                return None
            if error == ERROR_ACCESS_DENIED:
                return ""  # it is there; its state is not this user's to read
            raise OSError(f"the service manager could not open {name} (error {error})")
        try:
            status = _Status()
            if not adv.QueryServiceStatus(handle, ctypes.byref(status)):
                return ""
            return STATES.get(int(status.state), "")
        finally:
            adv.CloseServiceHandle(handle)
    finally:
        adv.CloseServiceHandle(manager)


class Finder:
    """Where GoCD's server is installed on this machine (the module's docstring), each part a stand-in's when given:
    `system` (windows, linux or another), `env` (the variables naming Program Files), `exists(path)`, `read(path)` (a
    small file's text, None when it is not there) and `service(name)` (a Windows service's state: windows_service's
    answers)."""

    def __init__(self, system: str | None = None, env: Mapping[str, str] | None = None,
                 exists: Callable[[str], bool] | None = None, read: Callable[[str], str | None] | None = None,
                 service: Callable[[str], str | None] | None = None):
        self.system = system or this_system()
        self.env = os.environ if env is None else env
        self.exists = exists or os.path.exists
        self.read = read or read_small
        self.service = service or windows_service

    def find(self) -> Install:
        """GoCD's server as found here, nothing started to look."""
        if self.system == "windows":
            return self._windows()
        if self.system == "linux":
            return self._linux()
        return Install(False, self.system)

    def _windows(self) -> Install:
        note = ""
        try:
            state = self.service(SERVICE)
        except Exception as e:  # noqa: BLE001 - a service manager that cannot be asked: the folder alone says
            state, note = None, f"whether the service {SERVICE} is there could not be asked: {e}"[:200]
        bases = dict.fromkeys(str(self.env.get(v) or "").strip() for v in PROGRAM_FILES)
        folders = [ntpath.join(b, FOLDER) for b in bases if b]
        folder = next((f for f in folders if self.exists(f)), "")
        if state is None and not folder:
            return Install(False, "windows", note=note)
        return Install(True, "windows", service=SERVICE if state is not None else "", folder=folder,
                       state=state or "", note=note)

    def _linux(self) -> Install:
        unit_file = next((p for p in (posixpath.join(d, UNIT) for d in UNIT_DIRS) if self.exists(p)), "")
        folder = LINUX_FOLDER if self.exists(LINUX_FOLDER) else ""
        init_script = INIT_SCRIPT if self.exists(INIT_SCRIPT) else ""
        if not (unit_file or folder or init_script):
            return Install(False, "linux")
        state, note = self._unit_state() if unit_file else ("", "")
        return Install(True, "linux", service=UNIT if unit_file else "", unit_file=unit_file, folder=folder,
                       init_script=init_script, state=state, note=note)

    def _unit_state(self) -> tuple[str, str]:
        """The unit's state from systemd's control groups: running while its group holds a process, stopped while
        systemd runs and holds none of it; "" with why when systemd does not run this system."""
        if not self.exists(SYSTEMD):
            return "", "systemd does not run this system, so its unit's state is not known"
        for slice_dir in SLICES:
            text = self.read(posixpath.join(slice_dir, UNIT, "cgroup.procs"))
            if text is not None:
                return ("running" if text.strip() else "stopped"), ""
        return "stopped", ""


# How to install GoCD's server (said on the page where it is not here; nothing is installed by this plugin): each
# system's way, as GoCD's downloads and its install guides give it, and the page where it is told whole.
DOWNLOADS = "https://www.gocd.org/download/"
WINDOWS_GUIDE = "https://docs.gocd.org/current/installation/install/server/windows.html"
LINUX_GUIDE = "https://docs.gocd.org/current/installation/install/server/linux.html"
HOW = (
    ("Windows", ("GoCD's server installer for Windows, from its downloads; it bundles the Java it runs on, makes the "
                 "service Go Server in %ProgramFiles%\\Go Server, and answers at http://127.0.0.1:8153/go"),
     f"{DOWNLOADS} · {WINDOWS_GUIDE}"),
    ("Debian, Ubuntu", ("GoCD's apt repository, then its go-server package (sudo apt-get install --install-recommends "
                        "go-server: the recommends bring the Java it runs on), which runs as go-server.service; the "
                        "guide gives the repository's line and its signing key"), LINUX_GUIDE),
    ("Fedora, RHEL", ("GoCD's rpm repository, then its go-server package (sudo dnf install -y "
                      "--setopt=install_weak_deps=true go-server: its weak dependencies bring the Java it runs on), "
                      "which runs as go-server.service; the same guide gives the repository"), LINUX_GUIDE),
)
