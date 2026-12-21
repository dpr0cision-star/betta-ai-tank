# ===================================================================
#  Finley the AI betta fish - launcher (run by "Start Finley.bat")
#
#  1. Auto-update: compares version.txt with the newest GitHub release
#     and installs it if newer. Files you edited (plugins, voxel models)
#     are kept; your save file lives in %APPDATA%\BettaTank and is never touched.
#  2. Makes sure Ollama is installed and running, and the AI model is downloaded.
#  3. Starts BettaTank.exe.
#
#  To change the AI model, edit model.txt in this folder (default qwen3:8b).
# ===================================================================
$ErrorActionPreference = "Stop"
$Repo = "dpr0cision-star/betta-ai-tank"
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $App
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"     # makes downloads much faster in Windows PowerShell

function Get-LocalVersion {
    $f = Join-Path $App "version.txt"
    if (Test-Path $f) { return (Get-Content $f -Raw).Trim() } else { return "0.0.0" }
}

function Read-Manifest($path) {
    $table = @{}
    if (Test-Path $path) {
        $json = Get-Content $path -Raw | ConvertFrom-Json
        foreach ($p in $json.PSObject.Properties) { $table[$p.Name] = $p.Value }
    }
    return $table
}

# ---------------------------------------------------------------- 1. update
function Update-Finley {
    $local = Get-LocalVersion
    try {
        $latest = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Headers @{"User-Agent" = "BettaTank-Updater"} `
            "https://github.com/$Repo/releases/latest/download/version.txt").Content
        if ($latest -is [byte[]]) { $latest = [Text.Encoding]::UTF8.GetString($latest) }
        $latest = $latest.Trim()
    } catch {
        Write-Host "(Could not check for updates - offline? Starting version $local.)"
        return
    }
    if ([version]$latest -le [version]$local) {
        Write-Host "Finley $local is up to date."
        return
    }

    Write-Host "Updating Finley $local -> $latest ..."
    $tmp = Join-Path $env:TEMP "BettaTank-update"
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    New-Item -ItemType Directory $tmp | Out-Null
    $zip = Join-Path $tmp "BettaTank-Windows.zip"
    Invoke-WebRequest -UseBasicParsing -Headers @{"User-Agent" = "BettaTank-Updater"} `
        "https://github.com/$Repo/releases/latest/download/BettaTank-Windows.zip" -OutFile $zip
    Expand-Archive $zip -DestinationPath $tmp -Force
    $new = Join-Path $tmp "BettaTank"

    $oldManifest = Read-Manifest (Join-Path $App "manifest.json")
    $newManifest = Read-Manifest (Join-Path $new "manifest.json")

    # The program itself (BettaTank.exe + _internal) is always replaced wholesale.
    $internal = Join-Path $App "_internal"
    if (Test-Path $internal) { Remove-Item -Recurse -Force $internal }

    $kept = @()
    foreach ($rel in $newManifest.Keys) {
        if ($rel -eq "Start Finley.bat") { continue }          # this window is running it
        $src = Join-Path $new $rel
        $dst = Join-Path $App $rel
        if ((Test-Path $dst) -and -not $rel.StartsWith("_internal")) {
            $current = (Get-FileHash $dst -Algorithm SHA256).Hash
            $shipped = $oldManifest[$rel]
            if ($shipped -and $current -ne $shipped -and $current -ne $newManifest[$rel]) {
                $kept += $rel                                   # you edited it: keep yours
                continue
            }
        }
        New-Item -ItemType Directory -Force (Split-Path -Parent $dst) | Out-Null
        Copy-Item $src $dst -Force
    }
    Copy-Item (Join-Path $new "manifest.json") (Join-Path $App "manifest.json") -Force
    Copy-Item (Join-Path $new "version.txt") (Join-Path $App "version.txt") -Force
    Remove-Item -Recurse -Force $tmp
    foreach ($k in $kept) { Write-Host "  kept your edited $k" }
    Write-Host "Updated to $latest."
}

try { Update-Finley } catch { Write-Host "Update failed ($($_.Exception.Message)); starting the installed version." }
if ($env:BETTA_UPDATE_ONLY -eq "1") { exit 0 }          # used by the build's self-test

# ---------------------------------------------------------------- 2. Ollama + model
$modelFile = Join-Path $App "model.txt"
if (-not (Test-Path $modelFile)) { Set-Content $modelFile "qwen3:8b" }
$Model = (Get-Content $modelFile -Raw).Trim()
$env:BETTA_MODEL = $Model

function Find-Ollama {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe", "$env:ProgramFiles\Ollama\ollama.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$ollama = Find-Ollama
if (-not $ollama) {
    Write-Host "Installing Ollama (the local AI engine)..."
    try {
        winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    } catch { }
    $ollama = Find-Ollama
}
if (-not $ollama) {
    Write-Host ""
    Write-Host "Could not install Ollama automatically. Please install it from https://ollama.com/download"
    Write-Host "(The tank still opens, but Finley can't talk until Ollama is installed.)"
} else {
    $ErrorActionPreference = "Continue"
    & $ollama list *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Starting Ollama..."
        Start-Process -WindowStyle Hidden $ollama "serve"
        Start-Sleep -Seconds 4
    }
    $models = (& $ollama list 2>$null) -join "`n"
    if ($models -notmatch [regex]::Escape($Model)) {
        Write-Host "Downloading the $Model AI model (first run only, a few GB)..."
        & $ollama pull $Model
    }
}

# ---------------------------------------------------------------- 3. run
Write-Host "Starting the tank... (this window shows Finley's log; closing it closes the app)"
& (Join-Path $App "BettaTank.exe") @args
exit $LASTEXITCODE
