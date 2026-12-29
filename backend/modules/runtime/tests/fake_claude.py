# SPDX-License-Identifier: LicenseRef-ABPM
"""Atrapa Claude CLI dla testów A09: odtwarza nagrany strumień, zapisuje argumenty.

Sterowanie słowami w prompcie (stdin): ``SLEEP`` — czeka (przerwanie/limit czasu), ``FAIL`` —
wynik z błędem i kod 1, ``FILE`` — tworzy plik w katalogu roboczym (artefakty A17).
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
if "agentem od stylów" in (system_prompt or ""):
    # agent od stylów stron: stała odpowiedź, a przy ``ATAK`` w poleceniu także rzeczy do usunięcia
    css = ".xp-card { border-radius: 16px; }"
    if "ATAK" in prompt:
        css += (
            '\n@import url("http://zly.example/a.css");'
            "\n.xp-card { position: fixed; background: u\\72l(http://zly.example/x) }"
            "\n</style><script>alert(1)</script>"
        )
    text = "To zwykły tekst bez stylów." if "BEZ_STYLU" in prompt else f"```css\n{css}\n```"
    emit({"type": "result", "subtype": "success", "result": text, "session_id": session})
    sys.exit(0)
if "FILE" in prompt:
    (cwd / "raport.md").write_text("# Raport\nhttps://example.com/wynik\n", encoding="utf-8")
for line in (FIXTURES / "tool_call.jsonl").read_text(encoding="utf-8").splitlines():
    obj = json.loads(line)
    if obj.get("type") == "system" and obj.get("subtype") == "init":
        continue
    if "session_id" in obj:
        obj["session_id"] = session
    emit(obj)
