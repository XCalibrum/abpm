# Komponenty firm trzecich / Third-party notices

XBPM korzysta z poniższych bibliotek na ich własnych licencjach. Pełne teksty licencji są częścią
każdej paczki. Plik generuje `scripts/licenses.py`.

Claude CLI i OpenHands SDK nie są dołączane do XBPM, instaluje się je osobno.

Dodatek XBPM Voice (osobne repozytorium XCalibrum/xbpm-voice) pobiera model NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0, autor NVIDIA,
eksport ONNX: istupakov) oraz bibliotekę onnx-asr (MIT) z zależnościami (ONNX Runtime, MIT).

## Backend (Python)

| Pakiet | Wersja | Licencja |
|---|---|---|
| aio-pika | 10.2.3 | Apache-2.0 |
| aiokafka | 0.15.0 | Apache-2.0 |
| aiormq | 7.2.5 | Apache-2.0 |
| aiosqlite | 0.22.1 | MIT |
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| asyncpg | 0.32.0 | Apache-2.0 |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| defusedxml | 0.7.1 | PSF-2.0 |
| fastapi | 0.165.0 | MIT |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| mako | 1.4.3 | MIT |
| markdown-it-py | 4.4.0 | MIT |
| markupsafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| multidict | 7.2.1 | Apache-2.0 |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| pamqp | 5.0.0 | BSD-3-Clause |
| propcache | 0.5.4 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| pyjwt | 2.15.1 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pyyaml | 6.0.4 | MIT |
| sqlalchemy | 2.1.9 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| tinycss2 | 1.5.1 | BSD-3-Clause |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |
| webencodings | 0.6.1 | BSD-3-Clause |
| yarl | 1.25.1 | Apache-2.0 |

## Frontend (npm)

| Pakiet | Wersja | Licencja |
|---|---|---|
| @floating-ui/core | 1.8.0 | MIT |
| @floating-ui/dom | 1.8.0 | MIT |
| @floating-ui/utils | 0.2.12 | MIT |
| @radix-ui/primitive | 1.1.3 | MIT |
| @radix-ui/react-compose-refs | 1.1.2 | MIT |
| @radix-ui/react-context | 1.1.2 | MIT |
| @radix-ui/react-dialog | 1.1.15 | MIT |
| @radix-ui/react-dismissable-layer | 1.1.11 | MIT |
| @radix-ui/react-focus-guards | 1.1.3 | MIT |
| @radix-ui/react-focus-scope | 1.1.7 | MIT |
| @radix-ui/react-id | 1.1.1 | MIT |
| @radix-ui/react-portal | 1.1.9 | MIT |
| @radix-ui/react-presence | 1.1.5 | MIT |
| @radix-ui/react-primitive | 2.1.3 | MIT |
| @radix-ui/react-slot | 1.2.3 | MIT |
| @radix-ui/react-use-callback-ref | 1.1.1 | MIT |
| @radix-ui/react-use-controllable-state | 1.2.2 | MIT |
| @radix-ui/react-use-effect-event | 0.0.2 | MIT |
| @radix-ui/react-use-escape-keydown | 1.1.1 | MIT |
| @radix-ui/react-use-layout-effect | 1.1.1 | MIT |
| @remix-run/router | 1.23.0 | MIT |
| @tiptap/core | 3.32.0 | MIT |
| @tiptap/extension-blockquote | 3.32.0 | MIT |
| @tiptap/extension-bold | 3.32.0 | MIT |
| @tiptap/extension-bubble-menu | 3.32.0 | MIT |
| @tiptap/extension-bullet-list | 3.32.0 | MIT |
| @tiptap/extension-code | 3.32.0 | MIT |
| @tiptap/extension-code-block | 3.32.0 | MIT |
| @tiptap/extension-document | 3.32.0 | MIT |
| @tiptap/extension-dropcursor | 3.32.0 | MIT |
| @tiptap/extension-floating-menu | 3.32.0 | MIT |
| @tiptap/extension-gapcursor | 3.32.0 | MIT |
| @tiptap/extension-hard-break | 3.32.0 | MIT |
| @tiptap/extension-heading | 3.32.0 | MIT |
| @tiptap/extension-horizontal-rule | 3.32.0 | MIT |
| @tiptap/extension-italic | 3.32.0 | MIT |
| @tiptap/extension-link | 3.32.0 | MIT |
| @tiptap/extension-list | 3.32.0 | MIT |
| @tiptap/extension-list-item | 3.32.0 | MIT |
| @tiptap/extension-list-keymap | 3.32.0 | MIT |
| @tiptap/extension-ordered-list | 3.32.0 | MIT |
| @tiptap/extension-paragraph | 3.32.0 | MIT |
| @tiptap/extension-strike | 3.32.0 | MIT |
| @tiptap/extension-text | 3.32.0 | MIT |
| @tiptap/extension-underline | 3.32.0 | MIT |
| @tiptap/extensions | 3.32.0 | MIT |
| @tiptap/markdown | 3.32.0 | MIT |
| @tiptap/pm | 3.32.0 | MIT |
| @tiptap/react | 3.32.0 | MIT |
| @tiptap/starter-kit | 3.32.0 | MIT |
| @types/d3-color | 3.1.3 | MIT |
| @types/d3-drag | 3.0.7 | MIT |
| @types/d3-interpolate | 3.0.4 | MIT |
| @types/d3-selection | 3.0.12 | MIT |
| @types/d3-transition | 3.0.9 | MIT |
| @types/d3-zoom | 3.0.9 | MIT |
| @types/prop-types | 15.7.15 | MIT |
| @types/react | 18.3.12 | MIT |
| @types/react-dom | 18.3.1 | MIT |
| @types/use-sync-external-store | 0.0.6 | MIT |
| @xyflow/react | 12.3.5 | MIT |
| @xyflow/system | 0.0.46 | MIT |
| aria-hidden | 1.2.6 | MIT |
| classcat | 5.0.5 | MIT |
| clsx | 2.1.1 | MIT |
| csstype | 3.2.4 | MIT |
| d3-color | 3.1.1 | ISC |
| d3-dispatch | 3.0.2 | ISC |
| d3-drag | 3.0.1 | ISC |
| d3-ease | 3.0.2 | BSD-3-Clause |
| d3-interpolate | 3.0.2 | ISC |
| d3-selection | 3.0.1 | ISC |
| d3-timer | 3.0.2 | ISC |
| d3-transition | 3.0.2 | ISC |
| d3-zoom | 3.0.1 | ISC |
| detect-node-es | 1.1.0 | MIT |
| fast-equals | 5.4.5 | MIT |
| get-nonce | 1.0.1 | MIT |
| js-tokens | 4.0.0 | MIT |
| linkifyjs | 4.4.0 | MIT |
| loose-envify | 1.4.0 | MIT |
| lucide-react | 0.460.0 | ISC |
| marked | 17.0.6 | MIT |
| orderedmap | 2.1.1 | MIT |
| prosemirror-changeset | 2.4.6 | MIT |
| prosemirror-commands | 1.7.2 | MIT |
| prosemirror-dropcursor | 1.8.4 | MIT |
| prosemirror-gapcursor | 1.4.1 | MIT |
| prosemirror-history | 1.5.2 | MIT |
| prosemirror-inputrules | 1.7.0 | MIT |
| prosemirror-keymap | 1.2.3 | MIT |
| prosemirror-model | 1.25.13 | MIT |
| prosemirror-schema-list | 1.6.1 | MIT |
| prosemirror-state | 1.4.4 | MIT |
| prosemirror-tables | 1.8.5 | MIT |
| prosemirror-transform | 1.12.7 | MIT |
| prosemirror-view | 1.43.0 | MIT |
| react | 18.3.1 | MIT |
| react-dom | 18.3.1 | MIT |
| react-remove-scroll | 2.7.2 | MIT |
| react-remove-scroll-bar | 2.3.8 | MIT |
| react-router | 6.30.1 | MIT |
| react-router-dom | 6.30.1 | MIT |
| react-style-singleton | 2.2.3 | MIT |
| rope-sequence | 1.3.4 | MIT |
| scheduler | 0.23.2 | MIT |
| tailwind-merge | 2.5.4 | MIT |
| tslib | 2.9.1 | 0BSD |
| use-callback-ref | 1.3.3 | MIT |
| use-sidecar | 1.1.3 | MIT |
| use-sync-external-store | 1.7.0 | MIT |
| w3c-keyname | 2.2.8 | MIT |
| zustand | 4.5.7 | MIT |
