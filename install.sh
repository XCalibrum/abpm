#!/bin/sh
# SPDX-License-Identifier: LicenseRef-ABPM
# Linux i macOS: sprawdza Node.js i Pythona (proponuje instalacje), potem uruchamia kreator.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

have_node() {
  command -v node >/dev/null 2>&1 && node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)'
}

have_python() {
  for py in python3.14 python3.13 python3.12 python3 python; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
      # Debian i Ubuntu trzymają moduł venv w osobnym pakiecie
      "$py" -c 'import ensurepip, venv' 2>/dev/null && return 0
    fi
  done
  return 1
}

install_command() {
  if command -v brew >/dev/null 2>&1; then echo "brew install node python@3.13"
  elif command -v apt-get >/dev/null 2>&1; then echo "sudo apt-get install -y nodejs npm python3 python3-venv"
  elif command -v dnf >/dev/null 2>&1; then echo "sudo dnf install -y nodejs npm python3"
  elif command -v zypper >/dev/null 2>&1; then echo "sudo zypper install -y nodejs22 npm22 python313"
  fi
}

if ! have_node || ! have_python; then
  echo "Potrzebne: Node.js 20+ i Python 3.12+ (z modułem venv). / Required: Node.js 20+ and Python 3.12+ (with venv)."
  command=$(install_command)
  if [ -n "$command" ] && [ -t 0 ]; then
    printf "Uruchomić / Run: %s ? [t/N] " "$command"
    read -r answer
    case "$answer" in [tTyY]*) sh -c "$command" ;; *) exit 1 ;; esac
  fi
  if ! have_node || ! have_python; then
    echo "Nadal brakuje właściwych wersji (pakiety dystrybucji bywają starsze). Zainstaluj je z nodejs.org i python.org."
    echo "Versions are still missing or too old. Install them from nodejs.org and python.org."
    exit 1
  fi
fi

exec node "$root/installer/install.mjs" "$@"
