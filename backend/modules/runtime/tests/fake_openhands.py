# SPDX-License-Identifier: LicenseRef-ABPM
"""Atrapa procesu roboczego OpenHands (``openhands_worker/worker.py``) dla testów runtime.

Czyta plik zadania (argv[1]) i prompt (stdin), zapisuje je w ``.fake_call.json`` katalogu roboczego,
wypisuje linie ``{"kind", "data"}``. Sterowanie słowami w prompcie: ``SLEEP`` czeka (przerwanie),
``FAIL`` daje wynik z błędem i kod 1. Pamięć rozmowy: ``<sessions_dir>/<session>.txt``.
"""

import json
import pathlib
import sys
import time

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
job_path = pathlib.Path(sys.argv[1])
job = json.loads(job_path.read_text(encoding="utf-8"))
prompt = sys.stdin.read()
workdir = pathlib.Path(job["workdir"])
workdir.mkdir(parents=True, exist_ok=True)
(workdir / ".fake_call.json").write_text(
    json.dumps(
        {
            "argv": sys.argv[1:],
            "prompt": prompt,
            "job": job,
            "job_outside_workdir": workdir.resolve() not in job_path.resolve().parents,
        }
    ),
    encoding="utf-8",
)
memory = pathlib.Path(job["sessions_dir"]) / f"{job['session_id']}.txt"
memory.parent.mkdir(parents=True, exist_ok=True)
before = memory.read_text(encoding="utf-8") if job.get("resume") and memory.exists() else ""
memory.write_text(before + prompt + "\n", encoding="utf-8")


def emit(kind, data):
    print(json.dumps({"kind": kind, "data": data}, ensure_ascii=False), flush=True)


print("log SDK, nie JSON", flush=True)
emit("session", {"session_id": job["session_id"], "model": job["model"], "tools": job["tools"]})
if "SLEEP" in prompt:
    time.sleep(60)
emit("text_delta", {"text": "Wyk"})
emit("tool_use", {"id": "c1", "name": "terminal", "input": {"command": "echo 42"}})
emit("tool_result", {"tool_use_id": "c1", "is_error": False, "text": "42"})
text = f"Wynik 42. Wcześniej: {before.strip() or 'nic'}"
emit("text", {"text": text})
failed = "FAIL" in prompt
emit(
    "result",
    {
        "subtype": "error" if failed else "success",
        "is_error": failed,
        "result": "Brak połączenia z dostawcą modelu." if failed else text,
        "session_id": job["session_id"],
        "cost_usd": None,
        "num_turns": 2,
        "usage": {"input_tokens": 10, "output_tokens": 5},
        "permission_denials": [],
    },
)
sys.exit(1 if failed else 0)
