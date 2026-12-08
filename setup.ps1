<#
  e2e - setup satu perintah untuk mesin Windows (aman diulang).

      powershell -ExecutionPolicy Bypass -File setup.ps1            semua modul
      powershell -ExecutionPolicy Bypass -File setup.ps1 image www  modul tertentu
      powershell -ExecutionPolicy Bypass -File setup.ps1 -Check     cek saja, tidak memasang apa pun

  Kalau `just` sudah ada:  just setup | just setup image www | just doctor

  1. Program yang belum ada dipasang otomatis lewat winget:
     just, Python 3.10+, Node.js LTS, pnpm, Google Chrome (untuk wip)
  2. Dependensi tiap modul:
     wip      .venv + library, .env (ditanya), chromedriver   -> wip/scripts/setup.ps1
     image    .venv + Pillow
     invoice  .venv + Streamlit, pandas, openpyxl
     www      node_modules (pnpm)

  Satu modul gagal tidak menghentikan modul lain; ringkasan ada di akhir.
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Modules,
    [switch]$Check
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$AllModules = @("wip", "image", "invoice", "www")

if (-not $Modules -or $Modules.Count -eq 0) { $Modules = $AllModules }
$Modules = @($Modules | ForEach-Object { $_.ToLower() })
$unknown = @($Modules | Where-Object { $AllModules -notcontains $_ })
if ($unknown.Count -gt 0) {
    Write-Host "Modul tidak dikenal: $($unknown -join ', '). Pilihan: $($AllModules -join ', ')" -ForegroundColor Red
    exit 2
}

# --- tampilan ---------------------------------------------------------------

function Section($text) { Write-Host "`n$text" -ForegroundColor White }
function Step($text)    { Write-Host "  -> $text" -ForegroundColor Cyan }
function Ok($text)      { Write-Host "     OK   $text" -ForegroundColor Green }
function Warn($text)    { Write-Host "     !!   $text" -ForegroundColor Yellow }
function Bad($text)     { Write-Host "     XX   $text" -ForegroundColor Red }

$Results = New-Object System.Collections.Generic.List[object]

function Invoke-Step($name, [scriptblock]$body) {
    Step $name
    try {
        $detail = & $body
        $Results.Add([pscustomobject]@{ Langkah = $name; Status = "OK"; Keterangan = "$detail" })
        Ok "$detail"
    } catch {
        $msg = $_.Exception.Message
        $Results.Add([pscustomobject]@{ Langkah = $name; Status = "GAGAL"; Keterangan = $msg })
        Bad $msg
    }
}

# --- deteksi & instalasi program -----------------------------------------------

function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

function Install-Winget($id, $name) {
    if (-not (Has winget)) {
        throw "$name belum terpasang dan winget tidak tersedia. Pasang 'App Installer' dari Microsoft Store, lalu ulangi."
    }
    Write-Host "     memasang $name lewat winget (mungkin muncul jendela izin admin)..." -ForegroundColor DarkGray
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host
    # 0x8A15002B: sudah terpasang / tidak ada versi yang lebih baru
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) {
        throw "winget gagal memasang $name (kode $LASTEXITCODE)"
    }
    Refresh-Path
}

function Find-Python {
    foreach ($candidate in @(@("py", "-3"), @("python"), @("python3"))) {
        if (-not (Has $candidate[0])) { continue }
        $pyArgs = @($candidate | Select-Object -Skip 1) + @("-c", "import sys; print(sys.version_info >= (3, 10))")
        # python.exe di WindowsApps hanya pintasan ke Microsoft Store dan tidak mencetak apa pun
        $out = & $candidate[0] @pyArgs 2>$null
        if ($out -eq "True") { return ,$candidate }
    }
    return $null
}

function Python-Version($py) {
    $pyArgs = @($py | Select-Object -Skip 1) + @("-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])")
    return (& $py[0] @pyArgs)
}

function Node-Major {
    if (-not (Has node)) { return 0 }
    $v = (node -v) -replace "^v", ""
    return [int]($v.Split(".")[0])
}

function Find-Chrome {
    @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LocalAppData\Google\Chrome\Application\chrome.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
}

function Ensure-Just {
    if (-not (Has just)) { Install-Winget "Casey.Just" "just" }
    if (-not (Has just)) { throw "just terpasang tapi belum terbaca; buka terminal baru lalu ulangi" }
    return (just --version)
}

function Ensure-Python {
    $py = Find-Python
    if (-not $py) { Install-Winget "Python.Python.3.13" "Python 3.13"; $py = Find-Python }
    if (-not $py) { throw "Python terpasang tapi belum terbaca; buka terminal baru lalu ulangi" }
    $script:Python = $py
    return "Python $(Python-Version $py)  ($($py -join ' '))"
}

function Ensure-Node {
    if ((Node-Major) -lt 18) { Install-Winget "OpenJS.NodeJS.LTS" "Node.js LTS" }
    if ((Node-Major) -lt 18) { throw "Node.js 18+ belum terbaca; buka terminal baru lalu ulangi" }
    return "Node $(node -v)"
}

function Ensure-Pnpm {
    if (-not (Has pnpm)) { Install-Winget "pnpm.pnpm" "pnpm" }
    if (-not (Has pnpm) -and (Has npm)) {
        Write-Host "     memasang pnpm lewat npm..." -ForegroundColor DarkGray
        npm install -g pnpm | Out-Host
        Refresh-Path
    }
    if (-not (Has pnpm)) { throw "pnpm belum terbaca; buka terminal baru lalu ulangi" }
    return "pnpm $(pnpm --version)"
}

function Ensure-Chrome {
    if (-not (Find-Chrome)) { Install-Winget "Google.Chrome" "Google Chrome" }
    if (-not (Find-Chrome)) { throw "Google Chrome tidak ditemukan" }
    return "Google Chrome"
}

# --- modul -----------------------------------------------------------------------

function Setup-Venv($dir, [string[]]$installArgs) {
    if (-not $script:Python) { throw "Python belum siap" }
    $path = Join-Path $Root $dir
    $venvPy = Join-Path $path ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPy)) {
        $pyArgs = @($script:Python | Select-Object -Skip 1) + @("-m", "venv", (Join-Path $path ".venv"))
        & $script:Python[0] @pyArgs | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "gagal membuat .venv di $dir" }
    }
    Push-Location $path
    try {
        & $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check | Out-Host
        & $venvPy -m pip install @installArgs --quiet --disable-pip-version-check | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "pip install gagal di $dir" }
    } finally { Pop-Location }
    return "$dir\.venv siap"
}

function Setup-Wip {
    # wip punya setup sendiri: .venv, .env (login ditanya), chromedriver, cek Excel
    # proses terpisah tanpa pipe, supaya pertanyaan login (Read-Host) tampil normal
    $wipSetup = Join-Path $Root "wip\scripts\setup.ps1"
    $proc = Start-Process powershell.exe -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$wipSetup`"") -NoNewWindow -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "wip/scripts/setup.ps1 gagal (kode $($proc.ExitCode))" }
    return "wip siap"
}

function Setup-Www {
    Push-Location (Join-Path $Root "www")
    try {
        pnpm install | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "pnpm install gagal" }
    } finally { Pop-Location }
    return "www\node_modules siap"
}

# --- mode cek ----------------------------------------------------------------------

function Show-Check {
    Section "Program"
    $py = Find-Python
    $items = @(
        @("just",          $(if (Has just) { just --version } else { $null })),
        @("Python 3.10+",  $(if ($py) { "Python $(Python-Version $py)" } else { $null })),
        @("Node.js 18+",   $(if ((Node-Major) -ge 18) { "Node $(node -v)" } else { $null })),
        @("pnpm",          $(if (Has pnpm) { "pnpm $(pnpm --version)" } else { $null })),
        @("Google Chrome", $(if (Find-Chrome) { "terpasang" } else { $null })),
        @("winget",        $(if (Has winget) { "tersedia" } else { $null }))
    )
    foreach ($i in $items) { if ($i[1]) { Ok "$($i[0]): $($i[1])" } else { Warn "$($i[0]): belum ada" } }

    Section "Modul"
    $mods = @(
        @("wip .venv",           (Test-Path (Join-Path $Root "wip\.venv\Scripts\python.exe"))),
        @("wip .env",            (Test-Path (Join-Path $Root "wip\.env"))),
        @("image .venv",         (Test-Path (Join-Path $Root "image\.venv\Scripts\python.exe"))),
        @("invoice .venv",       (Test-Path (Join-Path $Root "invoice\int\.venv\Scripts\python.exe"))),
        @("www node_modules",    (Test-Path (Join-Path $Root "www\node_modules\@11ty")))
    )
    $missing = 0
    foreach ($m in $mods) { if ($m[1]) { Ok $m[0] } else { Warn "$($m[0]): belum ada"; $missing++ } }
    if ($missing -gt 0) { Write-Host "`nJalankan: just setup   (atau: powershell -ExecutionPolicy Bypass -File setup.ps1)" -ForegroundColor Yellow }
    else { Write-Host "`nSemua siap." -ForegroundColor Green }
}

if ($Check) { Show-Check; exit 0 }

# --- jalankan ------------------------------------------------------------------------

$needPython = @($Modules | Where-Object { @("wip", "image", "invoice") -contains $_ }).Count -gt 0
$needNode   = $Modules -contains "www"

Write-Host "e2e setup  -  modul: $($Modules -join ', ')" -ForegroundColor White

Section "Program"
Invoke-Step "just" { Ensure-Just }
if ($needPython) { Invoke-Step "Python" { Ensure-Python } }
if ($needNode) {
    Invoke-Step "Node.js" { Ensure-Node }
    Invoke-Step "pnpm" { Ensure-Pnpm }
}
if ($Modules -contains "wip") { Invoke-Step "Google Chrome" { Ensure-Chrome } }

Section "Modul"
if ($Modules -contains "image")   { Invoke-Step "image"   { Setup-Venv "image" @("-r", "requirements.txt") } }
if ($Modules -contains "invoice") { Invoke-Step "invoice" { Setup-Venv "invoice\int" @("-r", "requirements.txt") } }
if ($Modules -contains "www")     { Invoke-Step "www"     { Setup-Www } }
if ($Modules -contains "wip")     { Invoke-Step "wip"     { Setup-Wip } }

Section "Ringkasan"
$Results | Format-Table -AutoSize | Out-Host
$failed = @($Results | Where-Object { $_.Status -ne "OK" })
if ($failed.Count -gt 0) {
    Write-Host "$($failed.Count) langkah gagal. Perbaiki pesan di atas lalu ulangi; langkah yang sudah OK akan cepat dilewati." -ForegroundColor Yellow
    Write-Host "Kalau ada program yang baru terpasang, buka terminal baru dulu." -ForegroundColor Yellow
    exit 1
}
Write-Host "Semua siap. Coba:  just web   (buka http://localhost:4321)" -ForegroundColor Green
