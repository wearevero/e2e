#!/usr/bin/env bash
# e2e - setup satu perintah untuk macOS / Linux (aman diulang).
#
#   bash setup.sh                semua modul yang bisa jalan di OS ini
#   bash setup.sh image www      modul tertentu
#   bash setup.sh --check        cek saja, tidak memasang apa pun
#
# Kalau `just` sudah ada:  just setup | just setup image www | just doctor
#
# Program yang belum ada dipasang otomatis (Homebrew di macOS; apt/dnf/pacman di Linux):
#   just, Python 3.10+, Node.js 18+, pnpm
# Modul wip hanya untuk Windows (butuh Microsoft Excel), jadi dilewati di sini.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ALL=(image invoice www)
CHECK=0
MODULES=()

for arg in "$@"; do
  case "$arg" in
    --check|-c) CHECK=1 ;;
    wip) echo "!! modul wip hanya untuk Windows (butuh Microsoft Excel), dilewati" ;;
    image|invoice|www) MODULES+=("$arg") ;;
    *) echo "Modul tidak dikenal: $arg. Pilihan: ${ALL[*]}"; exit 2 ;;
  esac
done
[ ${#MODULES[@]} -eq 0 ] && MODULES=("${ALL[@]}")

c_cyan=$'\e[36m'; c_green=$'\e[32m'; c_yellow=$'\e[33m'; c_red=$'\e[31m'; c_off=$'\e[0m'
section() { printf '\n%s\n' "$1"; }
step()    { printf '  %s-> %s%s\n' "$c_cyan" "$1" "$c_off"; }
ok()      { printf '     %sOK   %s%s\n' "$c_green" "$1" "$c_off"; }
warn()    { printf '     %s!!   %s%s\n' "$c_yellow" "$1" "$c_off"; }
bad()     { printf '     %sXX   %s%s\n' "$c_red" "$1" "$c_off"; }

has() { command -v "$1" >/dev/null 2>&1; }
want() { local m; for m in "${MODULES[@]}"; do [ "$m" = "$1" ] && return 0; done; return 1; }

RESULTS=()
FAILED=0
MSG=""
# Steps run in this shell (not a subshell) so PATH changes carry over to the next step.
# Each step sets MSG to a one-line result and returns non-zero on failure.
run_step() { # name, function
  step "$1"
  MSG=""
  if "$2"; then
    ok "$MSG"; RESULTS+=("OK     $1")
  else
    bad "${MSG:-lihat pesan di atas}"; RESULTS+=("GAGAL  $1  (${MSG:-lihat pesan di atas})"); FAILED=$((FAILED + 1))
  fi
}

# --- package manager ---------------------------------------------------------

SUDO=""
[ "$(id -u)" -ne 0 ] && has sudo && SUDO="sudo"

pkg_install() { # brew-name apt-name dnf-name pacman-name
  if [ "$(uname)" = "Darwin" ]; then
    if ! has brew; then
      echo "memasang Homebrew..."
      /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || return 1
      eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv)"
    fi
    brew install "$1"
  elif has apt-get; then $SUDO apt-get update -qq && $SUDO apt-get install -y "$2"
  elif has dnf;     then $SUDO dnf install -y "$3"
  elif has pacman;  then $SUDO pacman -S --noconfirm "$4"
  else MSG="package manager tidak dikenal; pasang manual"; return 1
  fi
}

python_ok() { has python3 && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; }
node_major() { has node && node -v | sed 's/^v//; s/\..*//' || echo 0; }

ensure_just() {
  if ! has just; then
    pkg_install just just just just || {
      # paket just tidak ada di distro lama: pakai installer resmi ke ~/.local/bin
      mkdir -p "$HOME/.local/bin"
      curl -fsSL https://just.systems/install.sh | bash -s -- --to "$HOME/.local/bin" || return 1
      export PATH="$HOME/.local/bin:$PATH"
    }
  fi
  has just || { MSG="just belum terbaca"; return 1; }
  MSG="$(just --version)"
}

ensure_python() {
  python_ok || pkg_install python@3.13 "python3 python3-venv python3-pip" python3 python
  python_ok || { MSG="Python 3.10+ belum terbaca"; return 1; }
  python3 -c 'import venv' 2>/dev/null || pkg_install python@3.13 python3-venv python3 python
  MSG="Python $(python3 -c 'import platform; print(platform.python_version())')"
}

ensure_node() {
  [ "$(node_major)" -ge 18 ] || pkg_install node nodejs nodejs nodejs
  [ "$(node_major)" -ge 18 ] || { MSG="Node.js 18+ belum terbaca (versi distro terlalu lama? pasang dari nodejs.org)"; return 1; }
  MSG="Node $(node -v)"
}

ensure_pnpm() {
  if ! has pnpm; then
    if has corepack; then corepack enable pnpm 2>/dev/null || $SUDO corepack enable pnpm; fi
    has pnpm || npm install -g pnpm || $SUDO npm install -g pnpm
  fi
  has pnpm || { MSG="pnpm belum terbaca"; return 1; }
  MSG="pnpm $(pnpm --version)"
}

setup_venv() { # dir
  local dir="$ROOT/$1"
  [ -x "$dir/.venv/bin/python" ] || python3 -m venv "$dir/.venv" || { MSG="gagal membuat .venv di $1"; return 1; }
  "$dir/.venv/bin/python" -m pip install --upgrade pip --quiet --disable-pip-version-check &&
    (cd "$dir" && .venv/bin/python -m pip install -r requirements.txt --quiet --disable-pip-version-check) ||
    { MSG="pip install gagal di $1"; return 1; }
  MSG="$1/.venv siap"
}
setup_image()   { setup_venv image; }
setup_invoice() { setup_venv invoice/int; }
setup_www()     { (cd "$ROOT/www" && pnpm install) || { MSG="pnpm install gagal"; return 1; }; MSG="www/node_modules siap"; }

# --- cek ---------------------------------------------------------------------------

if [ "$CHECK" -eq 1 ]; then
  section "Program"
  has just && ok "just: $(just --version)" || warn "just: belum ada"
  python_ok && ok "Python: $(python3 --version)" || warn "Python 3.10+: belum ada"
  [ "$(node_major)" -ge 18 ] && ok "Node: $(node -v)" || warn "Node.js 18+: belum ada"
  has pnpm && ok "pnpm: $(pnpm --version)" || warn "pnpm: belum ada"
  section "Modul"
  [ -x "$ROOT/image/.venv/bin/python" ] && ok "image .venv" || warn "image .venv: belum ada"
  [ -x "$ROOT/invoice/int/.venv/bin/python" ] && ok "invoice .venv" || warn "invoice .venv: belum ada"
  [ -d "$ROOT/www/node_modules/@11ty" ] && ok "www node_modules" || warn "www node_modules: belum ada"
  exit 0
fi

# --- jalankan ------------------------------------------------------------------------

echo "e2e setup  -  modul: ${MODULES[*]}"

section "Program"
run_step "just" ensure_just
if want image || want invoice; then run_step "Python" ensure_python; fi
if want www; then run_step "Node.js" ensure_node; run_step "pnpm" ensure_pnpm; fi

section "Modul"
want image   && run_step "image" setup_image
want invoice && run_step "invoice" setup_invoice
want www     && run_step "www" setup_www

section "Ringkasan"
printf '  %s\n' "${RESULTS[@]}"
if [ "$FAILED" -gt 0 ]; then
  printf '\n%s%d langkah gagal. Perbaiki pesan di atas lalu ulangi.%s\n' "$c_yellow" "$FAILED" "$c_off"
  exit 1
fi
printf '\n%sSemua siap. Coba:  just web   (buka http://localhost:4321)%s\n' "$c_green" "$c_off"
