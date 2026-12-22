# SPDX-License-Identifier: LicenseRef-ABPM
"""Sprzątanie procesów potomnych CLI agenta po końcu przebiegu.

Agent z powłoką może zostawić proces w tle (``start serwer``, ``nohup … &``). Po zwykłym końcu CLI taki proces
żyłby dalej z uprawnieniami serwera. Na Windows CLI trafia do Job Object z ``KILL_ON_JOB_CLOSE``: zamknięcie uchwytu
po przebiegu (albo śmierć procesu API) kończy wszystkie procesy zadania, także osierocone, których ``taskkill /T``
już nie widzi. Na innych systemach CLI ma własną grupę procesów (``start_new_session``), a ``killpg`` zamyka resztę.
"""

from __future__ import annotations

import contextlib
import ctypes
import logging
import os
import signal
import subprocess
import sys
from typing import Any

log = logging.getLogger(__name__)

_JOB_EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation
_KILL_ON_JOB_CLOSE = 0x2000


def _windows_structures() -> tuple[Any, Any]:
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", Basic),
            ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    return Basic, Extended


class ProcessJob:
    """Opiekun drzewa procesów jednego uruchomienia CLI. ``close()`` kończy wszystko, co po nim zostało."""

    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = proc
        self._job: int | None = None
        if sys.platform == "win32":
            self._job = self._attach(proc)

    @staticmethod
    def _attach(proc: subprocess.Popen[str]) -> int | None:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined,unused-ignore]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        kernel32.SetInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        )
        kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            log.warning("Nie udało się utworzyć Job Object dla CLI agenta.")
            return None
        _basic, extended = _windows_structures()
        info = extended()
        info.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job, _JOB_EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info)
        ) and kernel32.AssignProcessToJobObject(job, int(proc._handle))  # type: ignore[attr-defined]
        if not ok:
            log.warning(
                "Nie udało się objąć CLI agenta Job Object (błąd %s).",
                ctypes.get_last_error(),  # type: ignore[attr-defined,unused-ignore]
            )
            kernel32.CloseHandle(job)
            return None
        return int(job)

    def close(self) -> None:
        """Kończy procesy, które zostały po CLI (wywołać po ``proc.wait()``)."""
        if sys.platform == "win32":
            if self._job is not None:
                ctypes.WinDLL("kernel32").CloseHandle(self._job)  # type: ignore[attr-defined,unused-ignore]
                self._job = None
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.proc.pid, signal.SIGKILL)
