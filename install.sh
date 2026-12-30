#!/bin/sh
# SPDX-License-Identifier: LicenseRef-ABPM
# Linux i macOS: przygotowuje Node.js i Pythona bez uprawnień administratora (gdy ich brak, pobiera wersje
# przenośne do katalogu runtime ze sprawdzeniem sum SHA-256), potem otwiera kreator instalacji.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
runtime="$root/runtime"
downloads="$runtime/download"

case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in pl*) polish=1 ;; *) polish=0 ;; esac
if [ -t 1 ]; then cyan=$(printf '\033[36m'); green=$(printf '\033[32m'); red=$(printf '\033[31m'); yellow=$(printf '\033[33m'); blue=$(printf '\033[34m'); reset=$(printf '\033[0m')
else cyan=""; green=""; red=""; yellow=""; blue=""; reset=""; fi

say() { if [ "$polish" = 1 ]; then printf '  %s%s%s\n' "${3:-}" "$1" "$reset"; else printf '  %s%s%s\n' "${3:-}" "$2" "$reset"; fi; }
step() { echo; say "[$1/3] $2" "[$1/3] $3" "$cyan"; }
fail() {
  echo
  say "Nie udało się przygotować komputera: $1" "Could not prepare the computer: $1" "$red"
  say "Sprawdź połączenie z internetem i uruchom instalator ponownie." "Check the internet connection and run the installer again."
  exit 1
}

case "$(uname -s)" in
  Darwin) os=darwin; uv_os=apple-darwin ;;
  Linux) os=linux; uv_os=unknown-linux-gnu ;;
  *) fail "$(uname -s)" ;;
esac
case "$(uname -m)" in
  x86_64 | amd64) arch=x64; uv_arch=x86_64 ;;
  arm64 | aarch64) arch=arm64; uv_arch=aarch64 ;;
  *) fail "$(uname -m)" ;;
esac

fetch() {
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1"
  elif command -v wget >/dev/null 2>&1; then wget -qO- "$1"
  else fail "curl / wget"; fi
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

# pobiera adres $1 do pliku $2 i sprawdza sumę $3
get_verified() {
  mkdir -p "$downloads"
  fetch "$1" >"$2" || fail "$1"
  [ "$(sha256 "$2")" = "$3" ] || { rm -f "$2"; fail "SHA-256 $1"; }
}

node_setting() { sed -n "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"\([0-9.]*\)\".*/\1/p" "$root/installer/node.json"; }
node_min=$(node_setting min)
node_line=$(node_setting download)

# czy program $1 to Node w wystarczającej wersji
node_ok() {
  "$1" -e 'const [a, b] = process.versions.node.split(".").map(Number); const [x, y = 0] = process.argv[1].split(".").map(Number); process.exit(a > x || (a === x && b >= y) ? 0 : 1)' "$node_min" 2>/dev/null
}

have_node() { command -v node >/dev/null 2>&1 && node_ok node; }

# Node z katalogu aplikacji w wystarczającej wersji (najnowszy katalog wygrywa)
own_node() {
  # sortowanie po numerach: node-v22.11.0 przed node-v22.9.0
  for name in $(ls -1 "$runtime" 2>/dev/null | grep '^node-v' | sort -t. -k1.7,1nr -k2,2nr -k3,3nr) node; do
    if [ -x "$runtime/$name/bin/node" ] && node_ok "$runtime/$name/bin/node"; then echo "$runtime/$name/bin/node"; return 0; fi
  done
  return 1
}

install_node() {
  base="https://nodejs.org/dist/latest-v$node_line.x"
  line=$(fetch "$base/SHASUMS256.txt" | grep -E "  node-v[0-9.]+-$os-$arch\.tar\.gz\$" | head -n 1) || true
  [ -n "$line" ] || fail "Node.js $os-$arch"
  hash=${line%% *}
  name=${line##* }
  get_verified "$base/$name" "$downloads/$name" "$hash"
  tar -xzf "$downloads/$name" -C "$downloads"
  # osobny katalog na wersję: starego Node może właśnie używać działająca aplikacja
  version=${name%-$os-$arch.tar.gz}
  rm -rf "$runtime/$version"
  mv "$downloads/${name%.tar.gz}" "$runtime/$version"
  node="$runtime/$version/bin/node"
}

# Python z katalogu aplikacji (najnowszy katalog wygrywa)
own_python() {
  [ -d "$runtime/python" ] || return 1
  for dir in $(ls -1 "$runtime/python" | sort -r); do
    if [ -x "$runtime/python/$dir/bin/python3" ]; then echo "$runtime/python/$dir/bin/python3"; return 0; fi
  done
  return 1
}

# Python z systemu: wersja $1 (dokładnie) albo 3.12+, z modułem venv (Debian i Ubuntu trzymają go osobno)
system_python() {
  for py in python3.14 python3.13 python3.12 python3 python; do
    command -v "$py" >/dev/null 2>&1 || continue
    exe=$("$py" -c "import sys, ensurepip, venv; v = '%d.%d' % sys.version_info[:2]; print(sys.executable if ('$1' and v == '$1') or (not '$1' and sys.version_info >= (3, 12)) else '')" 2>/dev/null) || continue
    if [ -n "$exe" ]; then echo "$exe"; return 0; fi
  done
  return 1
}

install_python() {
  name="uv-$uv_arch-$uv_os.tar.gz"
  url="https://github.com/astral-sh/uv/releases/latest/download/$name"
  hash=$(fetch "$url.sha256" | cut -d' ' -f1)
  get_verified "$url" "$downloads/$name" "$hash"
  mkdir -p "$runtime/uv"
  tar -xzf "$downloads/$name" -C "$runtime/uv"
  # bez skrótów w ~/.local/bin: Python zostaje tylko w katalogu aplikacji
  UV_PYTHON_INSTALL_DIR="$runtime/python" UV_PYTHON_INSTALL_BIN=0 UV_CACHE_DIR="$runtime/uv/cache" \
    "$runtime/uv/uv-$uv_arch-$uv_os/uv" python install "$1" --quiet || fail "Python $1"
}

echo
printf '  %s┌──────────────────────────────────────┐%s\n' "$blue" "$reset"
printf '  %s│              X B P M                 │%s\n' "$blue" "$reset"
printf '  %s└──────────────────────────────────────┘%s\n' "$blue" "$reset"
say "Nie zamykaj tego okna, dopóki instalacja trwa." "Keep this window open while the installation runs." "$yellow"

step 1 "Node.js" "Node.js"
if node=$(own_node); then
  say "gotowe (katalog aplikacji)" "ready (application folder)" "$green"
elif have_node; then
  node=node
  say "gotowe (zainstalowane w systemie)" "ready (installed on this computer)" "$green"
else
  say "Pobieram wersję przenośną, około 40 MB..." "Downloading the portable version, about 40 MB..."
  install_node
  say "gotowe" "ready" "$green"
fi

step 2 "Python" "Python"
# paczka offline ma koła dla jednej wersji Pythona: wtedy potrzebna jest dokładnie ta
wanted=""
if [ -f "$root/offline/manifest.json" ]; then
  wanted=$(sed -n 's/.*"python"[[:space:]]*:[[:space:]]*"\([0-9.]*\)".*/\1/p' "$root/offline/manifest.json" | head -n 1)
fi
if python=$(own_python); then
  say "gotowe (katalog aplikacji)" "ready (application folder)" "$green"
elif python=$(system_python "$wanted"); then
  say "gotowe (zainstalowane w systemie)" "ready (installed on this computer)" "$green"
else
  say "Pobieram Pythona ${wanted:-3.13}, około 25 MB..." "Downloading Python ${wanted:-3.13}, about 25 MB..."
  install_python "${wanted:-3.13}"
  python=$(own_python) || fail "Python ${wanted:-3.13}"
  say "gotowe" "ready" "$green"
fi
rm -rf "$downloads"
export XBPM_PYTHON="$python"

step 3 "Kreator instalacji otwiera się w przeglądarce" "The installation wizard opens in your browser"
[ "$node" = node ] || export PATH="$(dirname "$node"):$PATH"
exec "$node" "$root/installer/install.mjs" "$@"
