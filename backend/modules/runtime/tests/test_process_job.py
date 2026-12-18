# SPDX-License-Identifier: LicenseRef-ABPM
"""Proces zostawiony w tle przez agenta ginie razem z przebiegiem (audyt bezpieczeństwa, P2)."""

from __future__ import annotations

import ctypes
import os
import sys
import time

from modules.runtime.cli import _spawn
from modules.runtime.jobs import ProcessJob

#: rodzic uruchamia „serwer w tle” (osobny proces) i od razu kończy pracę, wypisując jego numer
PARENT = (
    "import subprocess, sys\n"
    "flags = getattr(subprocess, 'DETACHED_PROCESS', 0)\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], creationflags=flags,"
    " stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "print(child.pid, flush=True)\n"
)


def _alive(pid: int) -> bool:
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined,unused-ignore]
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = ctypes.c_ulong()
    kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel32.CloseHandle(handle)
    return code.value == 259  # STILL_ACTIVE


def test_background_process_dies_with_the_run(tmp_path):
    env = {
        k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP")
    }
    proc = _spawn([sys.executable, "-c", PARENT], tmp_path, env)
    job = ProcessJob(proc)
    out, _err = proc.communicate(timeout=30)
    child = int(out.strip())
    assert _alive(child)
    job.close()
    deadline = time.monotonic() + 10
    while _alive(child) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _alive(child)
