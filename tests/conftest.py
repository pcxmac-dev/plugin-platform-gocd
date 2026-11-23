"""Nothing in these tests asks a real GoCD, starts a process or reaches the network: GoCD is a stand-in's (stand_ins.py:
the Endpoint's transport, answering as GoCD's API reference documents), and so is where it is installed (the finder's
stand-ins); a process started, a connection made or a name looked up is refused, and no program is found on PATH. GoCD's
variables are taken out of this process's environment, so a test reads only the settings its own login gives."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess

import pytest


@pytest.fixture(autouse=True)
def nothing_runs(monkeypatch):
    def refused(*a, **k):
        __tracebackhide__ = True  # its arguments (a request's headers, with the token) never printed
        raise AssertionError("a test started a process or reached for the network")
    monkeypatch.setattr(subprocess, "run", refused)
    monkeypatch.setattr(subprocess, "Popen", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket, "getaddrinfo", refused)
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None)
    for name in list(os.environ):
        if name.upper().startswith("GOCD_"):
            monkeypatch.delenv(name, raising=False)
