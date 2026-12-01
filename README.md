# plugin-platform-gocd

0.2.0 (liminal-libs 1.94.0's ContainedService): GoCD runs only as containers, each change a plan of the container
plugin's that you approve on the page. Install… puts GoCD's server and an agent in containers through the container
plugin you pick, its sign-in seeded as a hash of `GOCD_ADMIN_PASSWORD`, on this PC alone until that sign-in answers
(then Expose…). The native install steps below describe a GoCD of your own, which is still found and read; this plugin
installs nothing natively.

GoCD for Liminal: the GoCD server on this machine or at its address, its version, its pipelines with their last runs
and its agents with what each builds, and a pipeline run, paused or unpaused once the platform's page confirms it.

The user's ask (2026-11-22): a new class of platform plugins, Continuous Integration, with three of them: Jenkins, GoCD
and Buildbot. This is GoCD's.

## What it does

A machine plugin of the platform (`liminal_libs.machines.MachinePlugin`, plugin API 2.2), its `SECTION` "ci": a
platform that draws that section shows it under Continuous Integration plugins, an older one under Machine plugins. Its
icon is named `gocd`.

- **Whether GoCD is here** (`finders.py`), starting nothing to look: on Windows the service GoCD's installer makes,
  Go Server, asked of the service manager by its name or its display name (its state: running, stopped …), and the
  folder `%ProgramFiles%\Go Server`; on Linux systemd's `go-server.service` (its unit file in systemd's folders, the
  generators' among them, so an init script systemd runs is found as its unit; its state from systemd's control
  groups, so `systemctl` is never run), `/usr/share/go-server` and `/etc/init.d/go-server`. Elsewhere nothing is looked
  for: GoCD's address alone says whether it is there.
- **GoCD at its address** (`server.py`, through the library's `Endpoint`): its version (`GET /go/api/version`), which
  GoCD gives anyone, so it is asked without the token and the token goes nowhere before GoCD has answered as GoCD;
  then its pipelines (`GET /go/api/dashboard`: those of the user's Default dashboard view, a pipeline hidden from it in
  GoCD not listed; each one's group, its latest run and that run's stages, paused or locked), the first read that
  needs a user, so its answer says whether GoCD lets the plugin in (with the token, or asking for none: a GoCD without
  security); and its agents (`GET /go/api/agents`: host, system, state, free or building and what). One GET of each,
  each with GoCD's versioned Accept header, a short wait and no retry, when you ask Read again on its page and after a
  change asked there (0.2.1: Who may ask, below); a read begun before a change is kept by no one. While GoCD still
  builds its dashboard after it starts (its 202, said in its words), Read again asks it once more. A second read
  waits 5 s at most for one under way, then is answered with what was read last. The dashboard is read up to 16 MB
  (some four thousand pipelines; a table shows its first 200 rows), and a larger one is said so. Plain http goes to
  this machine alone (https to another), no redirect is followed (one is said, with where it pointed, the token taken
  out of it, and that address never asked), and a failure is said in words on the page.
- **The changes**, each through a form the page confirms first, and asked from that page alone (`PAGE_ONLY_HOOKS`:
  another plugin's ask is refused): a pipeline run now (`POST /go/api/pipelines/{name}/schedule`), paused with a cause
  (`…/pause`) or unpaused (`…/unpause`), each sent once with `X-GoCD-Confirm: true`; GoCD's refusal (a paused pipeline,
  one already paused) is said in its own words. A button GoCD gives the user no right to is drawn disabled, saying so.
- **How to install it**, where GoCD is not here and nothing answers at this machine's address: the Windows installer
  from GoCD's downloads (it bundles the Java it runs on), GoCD's apt or rpm repository on Linux with the guide's own
  commands (`apt-get install --install-recommends go-server`, `dnf install -y --setopt=install_weak_deps=true
  go-server`: what brings the Java), each with its page. For an address on another machine the page says why nothing
  answers there instead (a certificate this machine does not trust, a name it does not find, no answer in time). This
  release installs, starts and stops nothing.

It is valid when GoCD answers and lets it in. Otherwise the page says why: not installed (and how to install it), its
service stopped (and how to start it), GoCD asking who you are (set `GOCD_TOKEN`), a token refused, a GoCD without
security refusing any token (remove `GOCD_TOKEN`), something before GoCD refusing even its version, an API this GoCD
does not have at the version asked, a redirect not followed.

## Who may ask

Since 0.2.1 (the review of 2026-11-26, F1; the user's "Page-only" for reads made with a key): **Read again**
(`refresh`) is the one hook that reads GoCD, beside its three changes, each of which reads anew what was read before
it. All four are asked only from the plugin's page (`PAGE_ONLY_HOOKS`): another plugin's ask and an ask that names no
one are refused, and liminal-platform asks its login whether you are at the page. A read sends your token, and what
comes back is what GoCD shows to you: its pipelines, their runs, its agents. `present` and `status`, which anyone on
this machine may ask, send GoCD nothing: the status says what was read last, and when, or that GoCD was not read yet.

What follows from it:

- Nothing is read until you ask: the plugin reads nothing on its own, and what its page shows is as old as its "read
  at" says. (Before 0.2.1 the status read again once 30 s were over, 5 s while GoCD still built its dashboard, for
  whoever asked it; and where GoCD is not installed here, `present` read too.)
- Before any read the page still says whether GoCD's server is installed here and its service's state (`finders.py`:
  no key and no rights are needed, and nothing is started), where GoCD would be asked, and what of the settings could
  not be taken.
- After a change asked on the page, made or refused, GoCD is read anew by the change itself, so the page shows the
  pipeline as it is then; when that read cannot be made, the page says not read yet rather than what it showed before
  the change.
- A reading is dropped once the settings name another address, user or token (the login is asked, never GoCD), and
  forgotten after each step of its container.
- What was read is its page's alone (the user, 2026-11-27: "Their read tables are shown only to the signed-in page").
  Once something of GoCD's answered, the status carries its version, how you are signed in, the pipelines and agents,
  the changes' forms and GoCD's own words only when it is asked as the page: liminal-platform 0.42.2 asks so for a
  person its login shows signed in. Anyone else (another plugin, a program on this machine, a browser no one is signed
  in at) is given the plain view: its address, GoCD's server as found here, when it read, `present`, `valid` and `why`
  as the page's, its containers' own tables and forms, and nothing GoCD answered (the two tables without rows, a
  problem said without GoCD's words); its API facts the same (its requests and the last answer's status and time, no
  version). Before a read, and where nothing of GoCD's answered, the two are one.
- Its page reads GoCD as you open it (the user, 2026-11-27: "read when you open their page, signed in (the page asks
  once)"): the status names Read again as its `onOpen`, which liminal-platform 0.42.2 asks once each time a person
  signed in opens the page or loads it again.
- On a platform before 0.42.2 every status is asked as no one: its page shows the plain view, and nothing is read as
  it opens; Read again reads, and what it found shows once the platform is 0.42.2.

## Its settings

Read through the login the platform lends it, never kept in a file; the token is never said, logged or returned.

- `GOCD_URL` (optional): GoCD's address with its `/go`, `http://127.0.0.1:8153/go` unless set. Typed without a scheme
  it is http at port 8153; without a path, `/go` is added. Plain http to another machine is refused: give its https
  address (a reverse proxy before it).
- `GOCD_USER` (optional): the GoCD user the token was made for, said on the page.
- `GOCD_TOKEN`: a personal access token made in GoCD (your user menu: Personal Access Tokens), sent as
  `Authorization: Bearer` with the asks that need a user. A GoCD without security asks for none, and refuses one
  (401): leave it unset there.

## Its API

What it attaches to, as its page shows it (plugin API 2.2: `apis.py`):

- **GoCD API**: GoCD's REST API, its [reference](https://api.gocd.org/current/) and
  [documentation](https://docs.gocd.org/current/): its parts (version, dashboard, agents, pipelines and authentication
  used; pipeline and stage instances, jobs, materials, configuration, users, backups and the rest not), the calls it
  makes with the Accept header each is sent with (the version without the token, the dashboard as what says whether
  GoCD lets the plugin in), and the notable ones it does not make.
- **Windows' service manager and systemd**: the service manager's calls that find Go Server, and systemd's unit files
  and control groups.

Their facts were read from the makers' own pages on 2026-11-23 (GoCD's API reference and its source, its install
guides, Microsoft's service pages, systemd's): `LIMINAL_VENDOR_PAGES=1 pytest tests/test_apis.py` asks every address
once. `api_facts()` says what it learned while it ran, asking nothing: GoCD's version and address, whether and how it
let the plugin in, the requests made and the last answer, what GoCD said of an API version it retires (its
`X-GoCD-API-*` headers), where GoCD was found here.

## Its hooks

`present` (placed in a container, installed here, or answering when it was last read) and `status` (the summary, the
facts, `tables`, `forms`, `actions`, as last read), which ask GoCD nothing; `refresh()` (GoCD asked now),
`schedule(pipeline)`, `pause(pipeline, reason)` and `unpause(pipeline)`, the four asked from its page alone
(`PAGE_ONLY_HOOKS`, read by liminal-libs 1.66.0 and later; `refresh` since 0.2.1).

## Its tests

`python -m pytest -q`: GoCD is a stand-in (`tests/stand_ins.py`, answering as GoCD's API reference documents, at the
versions the plugin asks for, and letting in whom GoCD's own filters let in), and so is this machine (the finder's
stand-ins). While a test runs an audit hook refuses a process started, a connection made or a name looked up, by any
of Python's ways to: its refusal is a BaseException no `except Exception` swallows, and the test fails at its end
whatever caught it (`tests/test_guard.py`). On Windows one test reads the real service manager (a service's state, by
its name and its display name, read only).
