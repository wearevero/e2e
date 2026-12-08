<#
  WIP Automation - setup mesin baru (sekali jalan, aman diulang)

      powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

  1. Cek / install Python 3 dan just (winget)
  2. Buat .venv dan install project (perintah `wip`)
  3. Buat .env (tanya URL, email, password) kalau belum ada
  4. Unduh chromedriver yang cocok dengan Chrome
  5. Cek Microsoft Excel, Google Chrome, templates
#>

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Ok($text)   { Write-Host "    OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "    !!  $text" -ForegroundColor Yellow }

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

function Install-WithWinget($id, $name) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "$name belum terpasang dan winget tidak tersedia. Install $name manual lalu ulangi."
    }
    Write-Host "    menginstall $name lewat winget..."
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Refresh-Path
}

function Find-Python {
    foreach ($candidate in @(@("py", "-3"), @("python"))) {
        if (Get-Command $candidate[0] -ErrorAction SilentlyContinue) {
            $checkArgs = @($candidate | Select-Object -Skip 1) + @("-c", "import sys; print(sys.version_info >= (3, 10))")
            if ((& $candidate[0] @checkArgs 2>$null) -eq "True") { return ,$candidate }
        }
    }
    return $null
}

# 1. tools ---------------------------------------------------------------------
Step "Python & just"
$py = Find-Python
if (-not $py) { Install-WithWinget "Python.Python.3.13" "Python 3"; $py = Find-Python }
if (-not $py) { throw "Python 3.10+ tidak ditemukan. Buka terminal baru lalu ulangi." }
Ok "python: $($py -join ' ')"

if (-not (Get-Command just -ErrorAction SilentlyContinue)) { Install-WithWinget "Casey.Just" "just" }
if (Get-Command just -ErrorAction SilentlyContinue) { Ok "just: $(just --version)" }
else { Warn "just belum terbaca; buka terminal baru setelah setup selesai" }

# 2. venv ----------------------------------------------------------------------
Step "Virtualenv & library"
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    $pyArgs = @($py | Select-Object -Skip 1) + @("-m", "venv", ".venv")
    & $py[0] @pyArgs
}
& $venvPy -m pip install --upgrade pip --quiet
& $venvPy -m pip install -e . --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install gagal" }
Ok ".venv siap (perintah: wip)"

# 3. .env ----------------------------------------------------------------------
Step "Login sistem (.env)"
$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
    Ok ".env sudah ada (tidak diubah)"
} else {
    $url   = Read-Host "    WEB_URL (mis. http://server/aplikasi)"
    $email = Read-Host "    EMAIL"
    $sec   = Read-Host "    PASSWORD" -AsSecureString
    $bstr  = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    $pass  = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    @(
        "WEB_URL=`"$url`""
        "EMAIL=`"$email`""
        "PASSWORD=`"$pass`""
        "CHROMEDRIVER_PATH=`"`""
    ) | Set-Content -Path $envFile -Encoding UTF8
    $pass = $null
    Ok ".env dibuat (tidak ikut ke git)"
}

# 4. chromedriver ----------------------------------------------------------------
Step "Chromedriver"
& (Join-Path $Root ".venv\Scripts\wip.exe") driver
if ($LASTEXITCODE -ne 0) { Warn "update chromedriver gagal; ulangi nanti: just driver" }

# 5. cek aplikasi ------------------------------------------------------------------
Step "Aplikasi pendukung"
try {
    $xl = New-Object -ComObject Excel.Application
    Ok "Microsoft Excel $($xl.Version)"
    $xl.Quit(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($xl)
} catch { Warn "Microsoft Excel tidak ditemukan - proses butuh Excel" }

$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LocalAppData\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($chrome) { Ok "Google Chrome" } else { Warn "Google Chrome tidak ditemukan - scraper butuh Chrome" }

if (Get-ChildItem (Join-Path $Root "templates") -Recurse -File -ErrorAction SilentlyContinue) { Ok "templates ada" }
else { Warn "folder templates kosong - salin file template Excel ke sana (lihat README)" }

Write-Host "`nSetup selesai. Coba:  just run kemarin" -ForegroundColor Green
