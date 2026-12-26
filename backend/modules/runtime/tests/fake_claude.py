# SPDX-License-Identifier: LicenseRef-ABPM
"""Atrapa Claude CLI dla testów A09: odtwarza nagrany strumień, zapisuje argumenty.

Sterowanie słowami w prompcie (stdin): ``SLEEP`` — czeka (przerwanie/limit czasu), ``FAIL`` —
wynik z błędem i kod 1, ``FILE`` — tworzy plik w katalogu roboczym (artefakty A17), ``INVOICES`` — woła narzędzie
faktur i podaje sumę bez dowodu, a po poleceniu poprawki dodaje blok ``abpm-proof``.
"""

import json
import os
import pathlib
import sys
import time

FIXTURES = pathlib.Path(__file__).with_name("fixtures")
# jak prawdziwe CLI (Node): stdin i stdout w UTF-8 niezależnie od strony kodowej konsoli
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
argv = sys.argv[1:]
prompt = sys.stdin.read()
cwd = pathlib.Path.cwd()


def arg(name):
    return argv[argv.index(name) + 1] if name in argv else None


cfg_path = arg("--mcp-config")
cfg = json.loads(pathlib.Path(cfg_path).read_text(encoding="utf-8")) if cfg_path else None
prompt_file = arg("--append-system-prompt-file")
system_prompt = (
    pathlib.Path(prompt_file).read_text(encoding="utf-8")
    if prompt_file
    else arg("--append-system-prompt")
)
(cwd / ".fake_call.json").write_text(
    json.dumps(
        {
            "argv": argv,
            "prompt": prompt,
            "system_prompt": system_prompt,
            "env": sorted(os.environ),
            "settings": json.loads(arg("--settings")) if arg("--settings") else None,
            "mcp_config_outside_workdir": bool(cfg_path)
            and cwd not in pathlib.Path(cfg_path).resolve().parents,
            "mcp": cfg,
        }
    ),
    encoding="utf-8",
)
session = arg("--session-id") or arg("--resume")
delay = float(os.environ.get("FAKE_DELAY", "0"))


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)
    if delay:
        time.sleep(delay)


emit(
    {
        "type": "system",
        "subtype": "init",
        "session_id": session,
        "model": arg("--model"),
        "tools": [],
        "mcp_servers": [],
    }
)
if "SLEEP" in prompt:
    time.sleep(60)
if "FAIL" in prompt:
    emit(
        {
            "type": "result",
            "subtype": "error_during_execution",
            "is_error": True,
            "result": "Brak dostępu do API (token=sk-tajne-123456789012)",
            "session_id": session,
        }
    )
    sys.exit(1)
if "FILE" in prompt:
    (cwd / "raport.md").write_text("# Raport\nhttps://example.com/wynik\n", encoding="utf-8")
fixing = prompt.startswith("[XBPM: sprawdzenie wyniku ze źródłami]")
if "INVOICES" in prompt or fixing:
    text = "Faktury na 1 240,50 zł i 2 479,50 zł, razem 3 720,00 zł."
    if fixing:
        claim = {"id": "c1", "kind": "calc", "from": ["t1:items[*].total"], "expr": "sum(s1)"}
        block = json.dumps({"claims": [{**claim, "value": "3 720,00 zł"}]}, ensure_ascii=False)
        text += f"\n```abpm-proof\n{block}\n```"
    else:
        rows = {"items": [{"total": 1240.5}, {"total": 2479.5}]}
        use = {"type": "tool_use", "id": "u1", "name": "mcp__abpm__faktury", "input": {}}
        emit({"type": "assistant", "message": {"content": [use]}})
        parts = [{"type": "text", "text": x} for x in ("[t1]\n", json.dumps({"data": rows}))]
        got = {"type": "tool_result", "tool_use_id": "u1", "content": parts}
        emit({"type": "user", "message": {"content": [got]}})
    usage = {"input_tokens": 100, "output_tokens": 20}
    done = {"type": "result", "subtype": "success", "is_error": False, "result": text}
    emit({**done, "session_id": session, "usage": usage, "num_turns": 1})
    sys.exit(0)
for line in (FIXTURES / "tool_call.jsonl").read_text(encoding="utf-8").splitlines():
    obj = json.loads(line)
    if obj.get("type") == "system" and obj.get("subtype") == "init":
        continue
    if "session_id" in obj:
        obj["session_id"] = session
    emit(obj)
