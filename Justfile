# e2e — satu pintu untuk semua modul. `just` untuk daftar perintah.
#
#   just setup               pasang semua: program yang belum ada + dependensi tiap modul
#   just setup image www     hanya modul tertentu (wip, image, invoice, www)
#   just doctor              cek apa yang sudah / belum terpasang
#   just web                 buka web UI -> http://localhost:4321
#
#   just wip run kemarin     sama dengan `just run kemarin` di folder wip
#   just image               menu interaktif image
#
# Belum punya `just`? Jalankan skrip setup langsung, ia akan memasang `just` juga:
#   Windows:       powershell -ExecutionPolicy Bypass -File setup.ps1
#   macOS / Linux: bash setup.sh

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]

setup_cmd := if os_family() == "windows" { "& " + quote(justfile_directory() / "setup.ps1") } else { "bash " + quote(justfile_directory() / "setup.sh") }
check_flag := if os_family() == "windows" { "-Check" } else { "--check" }

# daftar perintah
@default:
    just --justfile {{quote(justfile())}} --list --unsorted

# pasang semua program & dependensi (atau sebagian: just setup image www)
setup *modul:
    {{setup_cmd}} {{modul}}

# cek apa yang sudah / belum terpasang, tanpa memasang apa pun
doctor:
    {{setup_cmd}} {{check_flag}}

# web UI (just web dev = rebuild otomatis)
web *args:
    just --justfile {{quote(justfile_directory() / "www" / "Justfile")}} {{args}}

# perintah modul wip, mis. just wip run kemarin
wip *args:
    just --justfile {{quote(justfile_directory() / "wip" / "Justfile")}} {{args}}

# perintah modul image, mis. just image compress D:/foto D:/hasil
[no-cd]
image *args:
    just --justfile {{quote(justfile_directory() / "image" / "Justfile")}} {{args}}

# aplikasi invoice (Streamlit)
invoice *args:
    just --justfile {{quote(justfile_directory() / "invoice" / "int" / "Justfile")}} {{args}}
