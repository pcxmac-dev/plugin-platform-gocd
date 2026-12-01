# Changelog

## 0.2.1 (2026-11-27)

One finding of the review of 2026-11-26 (item 14; plugins-services F1), a P2: GoCD was read with your token for anyone
who asked. The user's decision of 2026-11-26 for reads made with a key: "Page-only".

- **Read again is asked only from its page**: `refresh` is in `PAGE_ONLY_HOOKS` (beside its three changes), no longer
  a read anyone here could ask (`READ_HOOKS`). Another plugin's ask and an ask that names no one are refused, and
  liminal-platform asks its login whether you are at the page. It is the one hook that reads, beside a change.
- **The status reads nothing**: `status` and `present`, which anyone on this machine may ask, send GoCD nothing. The
  status says what was read last and when, or "GoCD at … : not read yet (Read again asks it)", with GoCD's server as
  found here (finders.py's look, which needs no key and no rights). Before, the status itself read once its 30 s were
  over (5 s while GoCD still built its dashboard), and `present` read where GoCD is not installed here, so any program
  on this machine could have GoCD asked with your token and be handed its pipelines, their runs and its agents.
- **A change reads anew itself**: asked on the page where GoCD was read, a run, a pause or an unpause reads GoCD again
  once it is answered, made or refused (it used to forget what was read, for the status to read anew); a read that
  cannot be made then leaves GoCD not read, never as it was before the change. A change asked where nothing was read
  reads nothing after it.
- **A reading is its settings' own**, as before by their fingerprint: dropped once they name another address, user or
  token (the login is asked, never GoCD). `api_facts` drops it the same way now.
- Gone with the status's own read: `READ_S` and `SOON_S`, a status waiting for another's read under way, and its "is
  being read" page (a second Read again still waits 5 s at most, then says what was read last, or that GoCD is being
  read). A dashboard GoCD still builds says "Read again asks it once more" where it said "asked again at the next
  look".
- Tests: `tests/test_who_asks.py` through the library's App (Read again and a change refused to another plugin and to
  no one, and read from the page; status and present asked by each of them before a read and after: nothing sent; no
  hook left undeclared); the status reading nothing a minute or a day after a read; a reading dropped for other
  settings; a read under way while a change is made kept by no one. Each part taken out once fails one of them.
- Then the user's answers of 2026-11-27 (the review's second pass, 2026-11-30). **What was read is the page's
  alone** ("Their read tables are shown only to the signed-in page"; until then what was read last was part of every
  status): once something of GoCD's answered, the status carries its version, how you are signed in, the pipelines and
  agents, the changes' forms and GoCD's words only when it is asked as the page, which liminal-platform 0.42.2 does for
  a person its login shows signed in. Any other asker is given the plain view: its address, GoCD's server as found
  here, when it read, `present`, `valid` and `why` as the page's (the platform attaches and lets go by the last status
  it read, whoever asked), its containers' own tables and forms, the two tables without rows, a problem said without
  GoCD's words; its API facts the same (no version, no sign-in, no notes or trouble in GoCD's words). Before a read,
  and where nothing of GoCD's answered, the two are one. **Its page reads GoCD as you open it** ("read when you open
  their page, signed in (the page asks once)"): the status names Read again as its `onOpen`. On a platform before
  0.42.2 every status is asked as no one: its page shows the plain view and reads nothing as it opens. Tests:
  `tests/test_who_asks.py` (the page's view and the plain one, before a read and after, by each asker; a refused
  token; nothing answering; its onOpen), and `tests/test_plugin.py` reads as the page; each part taken out once fails
  one of them (13 of 13).

## 0.2.0 (2026-11-25)

GoCD in containers (Monday list item 34; service-containers-design §5.3, with the user's answers of 2026-11-25:
"Containers only", "Containers too", "Seeded, PC-only first", reporting to the makers off, images pinned by digest).
Needs liminal-libs>=1.94.0 (ContainedService).

- **Built on ContainedService**: GoCD's server and an agent beside it are installed, started, stopped, updated,
  removed and their data deleted only as containers, through the container plugin you pick, each a plan of that
  plugin's you approve on the page; its page lists where it can run and why a target is not offered.
- **Its recipe** (recipe.py): the server (port 8153 under /go, /godata and /home/go in volumes, at most 2 GB) and an
  agent (`GO_SERVER_URL` on the service's own network; GoCD lists it as pending until you enable it). Linux images
  alone (no Windows image from its makers: not yet, decision 14), each by tag and digest; the digests are not read yet
  (UNREAD), and Install… refuses until a release reads them from Docker Hub.
- **Its sign-in, seeded**: before the first start, into the new /godata volume alone, a `cruise-config.xml` naming the
  password-file authorization with `admin` as its administrator, and a password file holding base64 of the SHA-1 of
  `GOCD_ADMIN_PASSWORD` (12 characters at least, through the login): the password is never written. Install… refuses
  without it. It is installed on this PC alone (127.0.0.1:8153): Install… offers no "your network", and Expose…
  opens it only once its dashboard is refused to a request without a sign-in.
- **Its data sharing** with its makers switched off once it answers (`PATCH /api/data_sharing/settings`, as admin, to
  127.0.0.1 alone).
- Its address: `GOCD_URL` when set, else its container's port. A GoCD you installed yourself is found and read as
  before; the native install table is gone (a line says where to get it). Valid while it can be placed: not answering
  is a note.
- To check when the pins are read: the schema version the seed names (115, migrated upward by GoCD), the agent image's
  name, and whether GoCD's file sign-in should take a PBKDF2 hash instead of SHA-1.
- CI: the workflow is plugin-platform-sqlite's.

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
