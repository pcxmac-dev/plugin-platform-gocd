# Changelog

## 0.1.0 (2026-11-23)

The first release: GoCD for the platform's Continuous Integration plugins (the user, 2026-11-22: a new class of
platform plugins, Continuous Integration, with Jenkins, GoCD and Buildbot). Needs liminal-libs>=1.62.0 (its
machines/endpoint.py). Made on 2026-11-22 and finished on 2026-11-23 with its review's fixes.

- `SECTION = "ci"`: drawn under the platform's Continuous Integration plugins once the platform draws that section,
  under Machine plugins before. `ICON = "gocd"`, which the library's icons.js does not draw yet.
- Whether GoCD's server is installed here and its service's state, starting nothing (`finders.py`): Windows' service
  Go Server (the service manager asked by its name or display name) and `%ProgramFiles%\Go Server`; on Linux
  systemd's `go-server.service` (in systemd's unit folders, its generators' among them, so an init script systemd runs
  is found as its unit; its state from systemd's control groups), `/usr/share/go-server` and `/etc/init.d/go-server`.
- GoCD at `GOCD_URL` (`http://127.0.0.1:8153/go` unless set; `server.py`): its version (Accept v1), which GoCD gives
  anyone, asked without the token, so the token goes nowhere before GoCD has answered as GoCD; then its pipelines from
  the dashboard (v4: the user's Default view; group, latest run, stages, paused or locked), the first read that needs
  a user, whose answer says whether GoCD lets the plugin in with `GOCD_TOKEN` as a bearer token or asks for none; then
  its agents (v7: host, system, state, free or building). One GET of each, kept 30 s (5 s while GoCD still builds its
  dashboard, its 202 said in its words); a second asker waits 5 s at most for a read under way; a read begun before a
  change is not kept; the dashboard read up to 16 MB, a larger one said so; plain http to this machine alone; no
  redirect followed, where it pointed said with the token taken out first; every failure said on the page: a GoCD
  without security refusing a token (remove `GOCD_TOKEN`), why nothing answers at another machine (no offer to install
  GoCD here), a login that could not be read.
- A pipeline run, paused with a cause, or unpaused (v1, `X-GoCD-Confirm: true`), each once the page confirms it, and
  asked from the page alone (`PAGE_ONLY_HOOKS`, liminal-libs 1.66.0).
- Where GoCD is not here: how to install it (the Windows installer, GoCD's apt or rpm repository with the guide's own
  commands, `--install-recommends` and `install_weak_deps=true` bringing the Java it runs on), with its pages.
  Nothing is installed, started or stopped in this release.
- `apis.py`: the GoCD API's card (its parts and calls, those used and the rest, the Accept header of each) and the
  card of the service manager's calls and systemd's files it finds GoCD by, their facts read from the makers' pages on
  2026-11-23; `api_facts()` asking nothing.
- Tests: present() on Windows, Linux and elsewhere; the page offline, stopped, reachable without a token, signed in,
  with a GoCD that asks no one to sign in and one without security; the versioned Accept headers, and the token with
  the asks that need a user alone; a dashboard still built, of thousands of pipelines, too large; the changes and their
  headers; a redirect refused, the token in none of its words; plain http to another machine refused; the token in no
  answer, table or error; a read under way holding up no one, and a change made during one read again (by order); the
  cards naming every call made and no other; the contract and the Internal API's rules; the guard, an audit hook whose
  refusal no `except Exception` swallows and which fails the test at its end.
