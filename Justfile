# e2e: satu pintu untuk semua modul. Ketik `just` untuk daftar perintah.
#
#   just dev                      web UI (rebuild otomatis) -> http://localhost:4321
#   just run kemarin              WIP: tarik + proses semua laporan
#   just lanjut kemarin           WIP: ulangi run, data mentah yang sudah ada tidak ditarik lagi
#   just proses kemarin komponen  WIP: proses ulang tanpa tarik
#   just compress D:/foto D:/webp gambar -> WebP
#
# tanggal: 2026-12-04 | 04-12-2026 | kemarin | hari-ini  (kosong = hari ini)
# jenis  : filling | loss | komponen                      (kosong = semua)
# opsi WIP: --inv-seg2 X --inv-pnr Y   --klasik
#
# Belum punya `just`? Jalankan skrip setup langsung, ia akan memasang `just` juga:
#   Windows:       powershell -ExecutionPolicy Bypass -File setup.ps1
#   macOS / Linux: bash setup.sh

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]

root := justfile_directory()
setup_cmd := if os_family() == "windows" { "& " + quote(root / "setup.ps1") } else { "bash " + quote(root / "setup.sh") }
check_flag := if os_family() == "windows" { "-Check" } else { "--check" }
www := "just --justfile " + quote(root / "www" / "Justfile")
wipj := "just --justfile " + quote(root / "wip" / "Justfile")
wipx := "& " + quote(root / "wip" / ".venv" / "Scripts" / "wip.exe")
imgj := "just --justfile " + quote(root / "image" / "Justfile")
opener := if os_family() == "windows" { "Start-Process" } else if os() == "macos" { "open" } else { "xdg-open" }

# daftar perintah
[group('umum')]
@default:
    just --justfile {{quote(justfile())}} --list --unsorted

# pasang semua program & dependensi (atau sebagian: just setup image www)
[group('umum')]
setup *modul:
    {{setup_cmd}} {{modul}}

# cek apa yang sudah / belum terpasang, tanpa memasang apa pun
[group('umum')]
doctor:
    {{setup_cmd}} {{check_flag}}

# ---------------------------------------------------------------- web

# web UI, halaman & server dimuat ulang otomatis
[group('web')]
dev:
    {{www}} dev

# web UI biasa (tanpa rebuild otomatis)
[group('web')]
start:
    {{www}} start

# buka web UI di browser (server harus sudah jalan)
[group('web')]
buka:
    {{opener}} http://localhost:4321

# ---------------------------------------------------------------- wip

# tarik + proses jadi file TRX     (just run kemarin loss --inv-seg2 X)
[group('wip')]
run tanggal="" *opsi:
    {{wipx}} run {{tanggal}} {{opsi}}

# ulangi run, pakai data mentah yang sudah ada (hanya tarik yang belum ada)
[group('wip')]
lanjut tanggal="" *opsi:
    {{wipx}} run {{tanggal}} {{opsi}} --lanjut

# hanya tarik data mentah
[group('wip')]
tarik tanggal="" *opsi:
    {{wipx}} tarik {{tanggal}} {{opsi}}

# proses ulang data mentah yang sudah ada (kosong = folder terbaru)
[group('wip')]
proses tanggal="" *opsi:
    {{wipx}} proses {{tanggal}} {{opsi}}

# isi folder tanggal (kosong = terbaru)
[group('wip')]
status tanggal="":
    {{wipx}} status {{tanggal}}

# buka folder hasil WIP
[group('wip')]
data:
    {{opener}} {{quote(root / "wip" / "data")}}

# cek / update chromedriver  (just driver --latest)
[group('wip')]
driver *opsi:
    {{wipx}} driver {{opsi}}

# ---------------------------------------------------------------- image

# gambar -> WebP                  (just compress D:/foto D:/webp --kualitas 70)
[group('image')]
[no-cd]
compress sumber tujuan *opsi:
    {{imgj}} compress {{quote(sumber)}} {{quote(tujuan)}} {{opsi}}

# ubah ukuran gambar              (--lebar 1280 | --tinggi 720 | --skala 0.5)
[group('image')]
[no-cd]
resize sumber tujuan *opsi:
    {{imgj}} resize {{quote(sumber)}} {{quote(tujuan)}} {{opsi}}

# salin dengan nama bernomor      (--pola Comp_%n)
[group('image')]
[no-cd]
rename sumber tujuan *opsi:
    {{imgj}} rename {{quote(sumber)}} {{quote(tujuan)}} {{opsi}}

# cari file baru per rentang waktu (just compare D:/foto kemarin --tujuan E:/arsip)
[group('image')]
[no-cd]
compare *opsi:
    {{imgj}} compare {{opsi}}

# ---------------------------------------------------------------- modul lengkap

# semua perintah web, mis. just web build
[group('modul')]
web *args:
    {{www}} {{args}}

# semua perintah wip, mis. just wip komponen kemarin
[group('modul')]
wip *args:
    {{wipj}} {{args}}

# semua perintah image (tanpa argumen = menu interaktif)
[group('modul')]
[no-cd]
image *args:
    {{imgj}} {{args}}

# aplikasi invoice (Streamlit)
[group('modul')]
invoice *args:
    just --justfile {{quote(root / "invoice" / "int" / "Justfile")}} {{args}}
