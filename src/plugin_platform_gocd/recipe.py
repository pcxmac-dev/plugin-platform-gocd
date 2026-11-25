"""GoCD's recipe for a container (0.2.0; service-containers-design §5.3, with the user's answers of 2026-11-25:
"Containers only", an agent container beside each server, "Seeded, PC-only first", reporting to its makers off,
images pinned by digest).

Two parts on the service's one network: `server` (GoCD's server, its pages and API on 8153 under /go, its data in
/godata: pipelines, history and configuration; /home/go its own) and `agent` (a GoCD agent, registering with the server
over the same network: GoCD lists it as pending until you enable it on its Agents page; no secret is needed). Its
sign-in is seeded before the first start, into the new /godata volume only: a cruise-config.xml naming GoCD's
password-file authorization, its admin `admin`, and a password file holding base64 of the SHA-1 of the password you set
(GOCD_ADMIN_PASSWORD, through the login): the only hash GoCD's file sign-in reads that the standard library makes; the
password itself is never written. GoCD is installed on this PC alone (127.0.0.1:8153); Expose… opens it to your network
once a request without a sign-in is refused (lan_ready).

The pins: each image by its tag and its digest; a digest still UNREAD is refused before any plan."""
from __future__ import annotations

from collections.abc import Mapping

from liminal_libs.instances import Refusal
from liminal_libs.machines.containedservice import UNREAD, sha1_b64
from liminal_libs.machines.containers import ServiceSpec

OWNER = "gocd"
ADMIN = "admin"
ADMIN_PASSWORD = "GOCD_ADMIN_PASSWORD"  # the password you set, a pair through the login: only its hash is seeded
PASSWORD_LEAST = 12
WEB_PORT = 8153
MEMORY_MB = 2048
AGENT_MEMORY_MB = 1024
HUB = "https://hub.docker.com/r/"
PASSWD = "config/liminal.passwd"  # inside /godata
CONFIG = "config/cruise-config.xml"
PINS = {
    "linux": {
        "server": dict(ref="docker.io/gocd/gocd-server:v26.2.0", digest="sha256:a82aa7f1ab23305bb44a94dd87f4f8223900c63029f16414b475e177d3c1f20e", size=254683821, system="linux",
                       platforms=["linux/amd64", "linux/arm64"], version="26.2.0", licence="Apache-2.0",
                       page=HUB + "gocd/gocd-server", tar=True),
        "agent": dict(ref="docker.io/gocd/gocd-agent-ubuntu-24.04:v26.2.0", digest="sha256:6e74790f0d35b61c3dc8963eaf99f36ac71c49c864abe074423fb58f77a17687", size=145683649, system="linux",
                      platforms=["linux/amd64", "linux/arm64"], version="26.2.0", licence="Apache-2.0",
                      page=HUB + "gocd/gocd-agent-ubuntu-24.04", tar=True),
    },
}


def cruise_config() -> str:
    """The configuration seeded before GoCD's first start: its password-file sign-in and its admin. GoCD fills in its
    server id and keys, and migrates the schema to its own, at that start."""
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!-- seeded by Liminal (plugin-platform-gocd 0.2.0) into a new volume, once: yours from then on -->\n'
            '<cruise xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xsi:noNamespaceSchemaLocation="cruise-config.xsd" schemaVersion="115">\n'
            '  <server>\n'
            '    <security>\n'
            '      <authConfigs>\n'
            '        <authConfig id="liminal-passwords" pluginId="cd.go.authentication.passwordfile">\n'
            '          <property>\n'
            '            <key>PasswordFilePath</key>\n'
            f'            <value>/godata/{PASSWD}</value>\n'
            '          </property>\n'
            '        </authConfig>\n'
            '      </authConfigs>\n'
            '      <admins>\n'
            f'        <user>{ADMIN}</user>\n'
            '      </admins>\n'
            '    </security>\n'
            '  </server>\n'
            '</cruise>\n')


def spec(system: str, name: str, options: Mapping, password: str, pins: Mapping | None = None) -> ServiceSpec:
    """GoCD's spec for a system (Linux alone: its makers publish no Windows image, decision 14). `password`: the admin's,
    hashed into the seed ("" only for reading a fit, with no seed)."""
    pins = pins if pins is not None else PINS
    if system not in pins:
        raise Refusal(f"GoCD has no {system} image (its makers publish none: not yet, decision 14)")
    fit = bool(options.get("fit"))
    if not fit and len(password) < PASSWORD_LEAST:
        raise Refusal(f"set {ADMIN_PASSWORD} ({PASSWORD_LEAST} characters at least) in its settings first: GoCD's "
                      "sign-in is seeded with its hash before its first start, so it never runs open")
    ports = list(options.get("ports") or [])
    host = int(ports[0]) if ports else WEB_PORT
    memory = int(options.get("memory_mb") or 0) or MEMORY_MB
    seeds = [] if fit else [
        {"volume": "godata", "path": CONFIG, "text": cruise_config(), "mode": 0o640},
        {"volume": "godata", "path": PASSWD, "text": f"{ADMIN}:{sha1_b64(password)}\n", "mode": 0o600}]
    server = {
        "name": "server", "image": dict(pins[system]["server"]),
        "ports": [{"name": "web", "container": WEB_PORT, "host": host, "lan": bool(options.get("lan")),
                   "about": "GoCD's pages and its API"}],
        "volumes": [{"name": "godata", "path": "/godata", "holds": "its pipelines, their history and its configuration",
                     "owner": 1000},
                    {"name": "home", "path": "/home/go", "holds": "its user's own files", "owner": 1000}],
        "seeds": seeds,
        "memory": memory << 20, "health": {"port": "web", "path": "/go/api/v1/health", "ready_s": 600},
        "stop_s": 60}
    agent = {
        "name": "agent", "image": dict(pins[system]["agent"]),
        "env": {"GO_SERVER_URL": f"http://liminal-{OWNER}-{name}-server:{WEB_PORT}/go"},
        "memory": AGENT_MEMORY_MB << 20, "stop_s": 30}
    return ServiceSpec.of({"owner": OWNER, "name": name, "title": "GoCD", "system": system, "parts": [server, agent]})
