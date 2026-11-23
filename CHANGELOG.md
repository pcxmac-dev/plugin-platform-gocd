# Changelog

## 0.1.0 (2026-11-23)

The first release: GoCD for the platform's Continuous Integration plugins (the user, 2026-11-22: a new class of
platform plugins, Continuous Integration, with Jenkins, GoCD and Buildbot). Needs liminal-libs>=1.62.0 (its
machines/endpoint.py).

- `SECTION = "ci"`: drawn under the platform's Continuous Integration plugins once the platform draws that section,
  under Machine plugins before. `ICON = "gocd"`, which the library's icons.js does not draw yet.
- Whether GoCD's server is installed here and its service's state, starting nothing (`finders.py`): Windows' service
  Go Server (the service manager asked by its name or display name) and `%ProgramFiles%\Go Server`; on Linux
  systemd's `go-server.service` (its state from systemd's control groups), `/usr/share/go-server` and
  `/etc/init.d/go-server`.
- GoCD at `GOCD_URL` (`http://127.0.0.1:8153/go` unless set; `server.py`): its version (Accept v1), then, once it lets
  the plugin in with `GOCD_TOKEN` as a bearer token or asks for none, its pipelines from the dashboard (v4: group,
  latest run, stages, paused or locked) and its agents (v7: host, system, state, free or building). One GET of each,
  kept 30 s; plain http to this machine alone; no redirect followed; every failure said on the page.
- A pipeline run, paused with a cause, or unpaused (v1, `X-GoCD-Confirm: true`), each once the page confirms it.
- Where GoCD is not here: how to install it (the Windows installer, GoCD's apt or rpm repository), with its pages.
  Nothing is installed, started or stopped in this release.
- `apis.py`: the GoCD API's card (its parts and calls, those used and the rest, the Accept header of each) and the
  card of the service manager's calls and systemd's files it finds GoCD by; `api_facts()` asking nothing.
- Tests: present() on Windows, Linux and elsewhere; the page offline, stopped, reachable without a token, signed in,
  and with a GoCD that asks no one to sign in; the versioned Accept headers; the changes and their headers; a redirect
  refused; plain http to another machine refused; the token in no answer, table or error; the cards naming every call
  made and no other; the contract and the Internal API's rules.
