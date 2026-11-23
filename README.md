# plugin-platform-gocd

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
  folder `%ProgramFiles%\Go Server`; on Linux systemd's `go-server.service` (its unit file in systemd's folders, its
  state from systemd's control groups, so `systemctl` is never run), `/usr/share/go-server` and
  `/etc/init.d/go-server`. Elsewhere nothing is looked for: GoCD's address alone says whether it is there.
- **GoCD at its address** (`server.py`, through the library's `Endpoint`): its version (`GET /go/api/version`), then,
  once GoCD lets the plugin in (with the token, or asking for none: a GoCD without security), its pipelines (`GET
  /go/api/dashboard`: each one's group, its latest run and that run's stages, paused or locked) and its agents (`GET
  /go/api/agents`: host, system, state, free or building and what). One GET of each, each with GoCD's versioned Accept
  header, a short wait and no retry; what was read is kept 30 s (the page asks every few seconds; a change reads again
  at once; Read again asks now). Plain http goes to this machine alone (https to another), no redirect is followed (one
  is said, with where it pointed, and that address never asked), and a failure is said in words on the page.
- **The changes**, each through a form the page confirms first: a pipeline run now (`POST
  /go/api/pipelines/{name}/schedule`), paused with a cause (`…/pause`) or unpaused (`…/unpause`), each sent once with
  `X-GoCD-Confirm: true`; GoCD's refusal (a paused pipeline, one already paused) is said in its own words. A button
  GoCD gives the user no right to is drawn disabled, saying so.
- **How to install it**, where GoCD is not here and nothing answers: the Windows installer from GoCD's downloads (it
  bundles the Java it runs on), GoCD's apt or rpm repository on Linux, each with its page. This release installs,
  starts and stops nothing.

It is valid when GoCD answers and lets it in. Otherwise the page says why: not installed (and how to install it), its
service stopped (and how to start it), GoCD asking who you are (set `GOCD_TOKEN`), a token refused, an API this GoCD
does not have at the version asked, a redirect not followed.

## Its settings

Read through the login the platform lends it, never kept in a file; the token is never said, logged or returned.

- `GOCD_URL` (optional): GoCD's address with its `/go`, `http://127.0.0.1:8153/go` unless set. Typed without a scheme
  it is http at port 8153; without a path, `/go` is added. Plain http to another machine is refused: give its https
  address (a reverse proxy before it).
- `GOCD_USER` (optional): the GoCD user the token was made for, said on the page.
- `GOCD_TOKEN`: a personal access token made in GoCD (your user menu: Personal Access Tokens), sent as
  `Authorization: Bearer`. A GoCD without security asks for none.

## Its API

What it attaches to, as its page shows it (plugin API 2.2: `apis.py`):

- **GoCD API**: GoCD's REST API, its [reference](https://api.gocd.org/current/) and
  [documentation](https://docs.gocd.org/current/): its parts (version, dashboard, agents, pipelines and authentication
  used; pipeline and stage instances, jobs, materials, configuration, users, backups and the rest not), the calls it
  makes with the Accept header each is sent with, and the notable ones it does not make.
- **Windows' service manager and systemd**: the service manager's calls that find Go Server, and systemd's unit files
  and control groups.

The cards were written without their pages being read again (the plugin was built reaching no network):
`LIMINAL_VENDOR_PAGES=1 pytest tests/test_apis.py` asks every address once. `api_facts()` says what it learned while
it ran, asking nothing: GoCD's version and address, whether and how it let the plugin in, the requests made and the last
answer, what GoCD said of an API version it retires (its `X-GoCD-API-*` headers), where GoCD was found here.

## Its hooks

`present` (installed here, or answering at its address), `status` (the summary, the facts, `tables`, `forms`,
`actions`), `refresh()` (GoCD asked again now), `schedule(pipeline)`, `pause(pipeline, reason)` and
`unpause(pipeline)`.

## Its tests

`python -m pytest -q`: GoCD is a stand-in (`tests/stand_ins.py`, answering as GoCD's API reference documents, at the
versions the plugin asks for), and so is this machine (the finder's stand-ins); a process, a connection or a name's
lookup is refused. On Windows one test reads the real service manager (a service's state, read only).
