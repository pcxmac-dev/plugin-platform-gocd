"""What the GoCD plugin attaches to (plugin API 2.2; the user, 2026-11-11: "each plugin should reflect the the API its
attached to, and present links that provide documentation ... it should also expose more of what the API is about"):
GoCD's REST API, which the plugin reads and changes pipelines through, and the parts of Windows and of systemd it finds
GoCD's server by. Each part of each is named with what the plugin does with it, each call it makes with what it makes
it for, and the notable calls it does not make.

Their facts were read from the makers' own pages on 2026-11-23 (VERIFIED): GoCD's API reference and its source
(gocd/api.go.cd: each API's Accept version, the dashboard's, the version's and the pipelines' calls; the server's own
for who may read its version and what a token sent to a GoCD without security is answered), GoCD's install guides,
Microsoft's service pages (the service manager's access rights, GetServiceKeyNameW) and systemd's (the unit load path,
its generators, sd_booted, control groups). `LIMINAL_VENDOR_PAGES=1 pytest tests/test_apis.py` asks every address on
them once."""
from __future__ import annotations

from liminal_libs.sources.apis import Api, Area, Call, Link

from . import finders
from .server import ACCEPT, VERSIONS

VERIFIED = "2026-11-23"
REST = "GoCD API"
HERE = "Windows' service manager and systemd"

_API = "https://api.gocd.org/current/"
_WIN = "https://learn.microsoft.com/en-us/windows/win32/"
_WINSVC = _WIN + "api/winsvc/"
_SYSTEMD = "https://www.freedesktop.org/software/systemd/man/latest/"


def _accept(api: str) -> str:
    return ACCEPT.format(VERSIONS[api])


GOCD_API = Api(
    name=REST, maker="The GoCD project (open source; begun at Thoughtworks)", kind="rest",
    about=("GoCD's REST API, which its server answers under /go/api: its pipelines and their runs, stages and jobs, "
           "its agents, materials, environments and configuration, its users and roles, its plugins, backups and "
           "the server itself. Each API is versioned by its Accept header (application/vnd.go.cd.vN+json). The "
           "plugin reads the server's version, the dashboard (the pipelines of the user's Default view, each with "
           "its latest run) and the agents, and schedules, pauses and unpauses a pipeline once the platform's page "
           "confirms it."),
    base="GOCD_URL: http://127.0.0.1:8153/go unless set (plain http to this machine alone, https to another)",
    version=(f"the versioned Accept headers the plugin sends: {_accept('version')} for the version and the pipelines' "
             f"changes, {_accept('dashboard')} for the dashboard, {_accept('agents')} for the agents; a GoCD without "
             "one answers 404, said on the page"),
    auth=("a personal access token (GOCD_TOKEN, made in GoCD's user menu: Personal Access Tokens) sent as "
          "Authorization: Bearer with the asks that need a user; the version, which GoCD gives anyone, is asked "
          "without it. None where GoCD has no security set up: such a GoCD refuses any token (401, \"security has "
          "been disabled on this server\"). GoCD also takes a user's name and password (basic authentication), which "
          "the plugin never asks for. Every POST carries X-GoCD-Confirm: true"),
    limits=("none published: the server is the user's own; the plugin asks only when Read again does on its page, "
            "and after a change asked there"),
    costs="nothing: GoCD is free and open source (Apache License 2.0)",
    links=(
        Link("GoCD API reference", _API, "reference"),
        Link("GoCD documentation", "https://docs.gocd.org/current/", "docs"),
        Link("Install the GoCD server on Windows", finders.WINDOWS_GUIDE, "guide"),
        Link("Install the GoCD server on Linux", finders.LINUX_GUIDE, "guide"),
        Link("Authentication (basic and access tokens)", _API + "#authentication", "auth"),
        Link("GoCD releases", "https://www.gocd.org/releases/", "changelog"),
        Link("Download GoCD", finders.DOWNLOADS, "tool"),
        Link("gocd/gocd", "https://github.com/gocd/gocd", "source"),
        Link("gocd/api.go.cd (the API reference's source)", "https://github.com/gocd/api.go.cd", "source"),
    ),
    areas=(
        Area("Version", "the server's version, build and commit, given to anyone (no sign-in)", _API + "#version",
             covered="the server's version on the page, and whether GoCD answers at its address"),
        Area("Dashboard", "the pipelines of the user's Default dashboard view (one hidden from it in GoCD is left "
                          "out), by group, each with its pause, its lock and its latest runs with their stages",
             _API + "#dashboard",
             covered=("the Pipelines table: each pipeline's group, latest run, stages and state; and whether GoCD "
                      "lets the plugin in (the first ask that needs a user)")),
        Area("Agents", "the agents: their hosts, systems, states, resources and environments; each enabled, disabled "
                       "or removed", _API + "#agents",
             covered="the Agents table: each agent's host, system, state and what it builds"),
        Area("Pipelines", "a pipeline scheduled, paused, unpaused or unlocked, or its status read", _API + "#pipelines",
             covered="Run…, Pause… and Unpause… a pipeline, once the page confirms each"),
        Area("Authentication", "basic authentication and personal access tokens", _API + "#authentication",
             covered="GOCD_TOKEN, a personal access token, sent as a bearer token"),
        Area("Access tokens", "a user's personal access tokens made, listed and revoked"),
        Area("Pipeline instances", "a pipeline's runs: its history, one run, two runs compared"),
        Area("Stage instances", "a stage's run and history; a stage cancelled, its failed or chosen jobs run again"),
        Area("Jobs", "a job's history and runs, the jobs scheduled"),
        Area("Materials", "the materials (repositories, packages, other pipelines) and their changes"),
        Area("Pipeline config", "a pipeline's configuration made, read, changed and removed"),
        Area("Pipeline group config", "the pipeline groups and who may see and change them"),
        Area("Templates", "the pipeline templates"),
        Area("Environment config", "the environments: their pipelines, agents and variables"),
        Area("Config repos", "the repositories that hold pipelines as code"),
        Area("Elastic agent and cluster profiles", "what elastic agents are started with, and where"),
        Area("Artifact stores", "where artifacts are kept beyond the server"),
        Area("Package repositories and packages", "the package materials' repositories"),
        Area("Pluggable SCMs", "the materials of an SCM plugin"),
        Area("Users, roles and system admins", "the users, their roles and who administers the server"),
        Area("Authorization configuration", "the authorization plugins' configurations: how users sign in"),
        Area("Secret configs", "where the secrets the pipelines use are kept"),
        Area("Plugin info and settings", "the plugins installed and their settings"),
        Area("Server configuration", "the site's addresses, its mail server, the artifacts' folder, the job timeout"),
        Area("Backups", "the server's configuration and database backed up"),
        Area("Maintenance mode", "the server's maintenance mode, in which nothing new is scheduled"),
        Area("Server health messages", "the server's warnings and errors"),
        Area("Current user", "the signed-in user"),
        Area("Encryption", "a value encrypted with the server's key"),
        Area("Feeds", "the pipelines' and stages' feeds, as Atom XML"),
    ),
    calls=(
        Call("GET /go/api/version", f"the server's version ({_accept('version')}), given to anyone", "Version",
             used="the server's version, and whether GoCD answers at its address: asked without the token",
             docs=_API + "#version"),
        Call("GET /go/api/dashboard",
             (f"the pipelines of the user's Default dashboard view with their latest runs and their stages "
              f"({_accept('dashboard')}); 202 while GoCD still builds it, after it starts"),
             "Dashboard", used="the Pipelines table, and whether GoCD lets the plugin in", docs=_API + "#dashboard"),
        Call("GET /go/api/agents", f"every agent ({_accept('agents')})", "Agents", used="the Agents table",
             docs=_API + "#agents"),
        Call("POST /go/api/pipelines/{pipeline_name}/schedule",
             f"a run of the pipeline now ({_accept('pipelines')}, X-GoCD-Confirm: true, no body)", "Pipelines",
             used="Run… a pipeline", docs=_API + "#pipelines", writes=True),
        Call("POST /go/api/pipelines/{pipeline_name}/pause",
             f"the pipeline paused, its cause the body's pause_cause ({_accept('pipelines')})", "Pipelines",
             used="Pause… a pipeline", docs=_API + "#pipelines", writes=True),
        Call("POST /go/api/pipelines/{pipeline_name}/unpause",
             f"the pipeline unpaused ({_accept('pipelines')}, X-GoCD-Confirm: true, no body)", "Pipelines",
             used="Unpause… a pipeline", docs=_API + "#pipelines", writes=True),
        Call("GET /go/api/pipelines/{pipeline_name}/status", "whether a pipeline is paused, locked and schedulable",
             "Pipelines", docs=_API + "#pipelines"),
        Call("POST /go/api/pipelines/{pipeline_name}/unlock", "a locked pipeline unlocked", "Pipelines",
             docs=_API + "#pipelines", writes=True),
        Call("GET /go/api/pipelines/{pipeline_name}/history", "a pipeline's runs, newest first", "Pipeline instances"),
        Call("GET /go/api/pipelines/{pipeline_name}/{pipeline_counter}", "one run of a pipeline", "Pipeline instances"),
        Call("POST /go/api/stages/{pipeline_name}/{pipeline_counter}/{stage_name}/{stage_counter}/cancel",
             "a stage's run cancelled", "Stage instances", writes=True),
        Call("GET /go/api/agents/{agent_uuid}", "one agent", "Agents", docs=_API + "#agents"),
        Call("PATCH /go/api/agents/{agent_uuid}",
             "an agent enabled or disabled, its resources and environments changed", "Agents", docs=_API + "#agents",
             writes=True),
        Call("DELETE /go/api/agents/{agent_uuid}", "an agent removed", "Agents", docs=_API + "#agents", writes=True),
        Call("GET /go/api/current_user", "the signed-in user", "Current user"),
        Call("GET /go/api/server_health_messages", "the server's warnings and errors", "Server health messages"),
        Call("GET /go/api/admin/pipelines/{pipeline_name}", "a pipeline's configuration", "Pipeline config"),
        Call("POST /go/api/backups", "a backup of the server begun", "Backups", writes=True),
    ),
    verified=VERIFIED)

HERE_API = Api(
    name=HERE, maker="Microsoft (Windows) and the systemd project", kind="system",
    about=("How the plugin finds GoCD's server on this machine, starting nothing: on Windows, the service manager "
           f"asked for the service {finders.SERVICE} (by its name or its display name) and its state, and the folder "
           f"%ProgramFiles%\\{finders.FOLDER}; on Linux, systemd's unit files for {finders.UNIT}, that unit's control "
           f"group (processes in it: the service runs), {finders.LINUX_FOLDER} and {finders.INIT_SCRIPT}."),
    base="advapi32.dll (Windows); systemd's unit folders and /sys/fs/cgroup (Linux)",
    version="the Win32 service API; systemd's unit search path and its control groups' layout (cgroup v2, hybrid, v1)",
    auth=("none: a user signed in here may connect to the service manager and, by a service's default security, read "
          "its state (a service that does not let them is said so), and read these files"),
    limits="", costs="",
    links=(
        Link("Services (Win32)", _WIN + "services/services", "docs"),
        Link("QueryServiceStatus", _WINSVC + "nf-winsvc-queryservicestatus", "reference"),
        Link("systemd's manual pages", _SYSTEMD, "docs"),
        Link("systemd.unit: the unit search path", _SYSTEMD + "systemd.unit.html", "reference"),
        Link("sd_booted: whether systemd runs the system", _SYSTEMD + "sd_booted.html", "reference"),
        Link("Control group APIs and delegation", "https://systemd.io/CGROUP_DELEGATION/", "guide"),
        Link("Control group v2", "https://docs.kernel.org/admin-guide/cgroup-v2.html", "reference"),
    ),
    areas=(
        Area("Services", "the Windows services: their names, display names and states", _WIN + "services/services",
             covered=f"whether the service {finders.SERVICE} is there, and its state"),
        Area("Service control", "a Windows service started, stopped or paused, its configuration changed"),
        Area("Unit files", "systemd's units, each by its file in systemd's search path (its generators' folders among "
                           "them: an init script systemd runs is a unit there)", _SYSTEMD + "systemd.unit.html",
             covered=f"whether {finders.UNIT} is installed, or made of GoCD's init script"),
        Area("Control groups", "each running unit's processes, in its group under system.slice",
             "https://systemd.io/CGROUP_DELEGATION/",
             covered=f"whether {finders.UNIT} runs: its group holds a process"),
        Area("Install folders", "the folders GoCD's installers write: %ProgramFiles%, /usr/share, /etc/init.d",
             covered="whether GoCD's server is installed where no service says so"),
        Area("Unit control", "a unit started, stopped or enabled (systemctl, as root)", _SYSTEMD + "systemctl.html"),
    ),
    calls=(
        Call("OpenSCManagerW", "the service manager opened, to connect", "Services",
             used="each look for GoCD's service", docs=_WINSVC + "nf-winsvc-openscmanagerw"),
        Call("OpenServiceW", "a service opened by its name, to read its state", "Services",
             used=f"the service {finders.SERVICE}", docs=_WINSVC + "nf-winsvc-openservicew"),
        Call("GetServiceKeyNameW", "a service's name from its display name", "Services",
             used=f"the service whose display name is {finders.SERVICE}",
             docs=_WINSVC + "nf-winsvc-getservicekeynamew"),
        Call("QueryServiceStatus", "a service's state", "Services", used="its state: running, stopped …",
             docs=_WINSVC + "nf-winsvc-queryservicestatus"),
        Call("CloseServiceHandle", "a handle of the service manager's closed", "Services", used="after each look",
             docs=_WINSVC + "nf-winsvc-closeservicehandle"),
        Call("StartServiceW", "a service started", "Service control", docs=_WINSVC + "nf-winsvc-startservicew",
             writes=True),
        Call("ControlService", "a service stopped or paused", "Service control",
             docs=_WINSVC + "nf-winsvc-controlservice", writes=True),
        Call(f"stat <systemd's unit folders>/{finders.UNIT}", "whether the unit's file is there", "Unit files",
             used=f"whether {finders.UNIT} is installed", docs=_SYSTEMD + "systemd.unit.html"),
        Call(f"read /sys/fs/cgroup/…/system.slice/{finders.UNIT}/cgroup.procs", "the processes in the unit's group",
             "Control groups", used=f"whether {finders.UNIT} runs",
             docs="https://docs.kernel.org/admin-guide/cgroup-v2.html"),
        Call(f"stat {finders.SYSTEMD}", "whether systemd runs this system (sd_booted's test)", "Control groups",
             used="whether the unit's state can be read at all", docs=_SYSTEMD + "sd_booted.html"),
        Call(f"stat %ProgramFiles%\\{finders.FOLDER}, {finders.LINUX_FOLDER}, {finders.INIT_SCRIPT}",
             "whether GoCD's installers wrote their folders", "Install folders",
             used="whether GoCD's server is installed where no service says so"),
        Call("systemctl start go-server", "the unit started (as root)", "Unit control",
             docs=_SYSTEMD + "systemctl.html", writes=True),
    ),
    verified=VERIFIED)

APIS = (GOCD_API, HERE_API)
