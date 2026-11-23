<#
.SYNOPSIS
    Start the local DDI Research Workbench on Windows.

.DESCRIPTION
    Checks the Python interpreter, the required packages and the configured artifacts, then starts
    the Flask server and prints the exact URL to open.

    Nothing is installed and no environment is modified: if a dependency or an artifact is missing
    the script reports it and stops. The store is opened read-only by the application, and this
    script never creates a database — an auto-created empty `data/ddi.sqlite` has previously caused
    a false test failure, so absence is reported rather than repaired.

.PARAMETER Port
    TCP port to listen on. Default 5058.

.PARAMETER CheckOnly
    Run the preflight checks and exit without starting the server.

.EXAMPLE
    .\start_local_ddi.ps1

.EXAMPLE
    .\start_local_ddi.ps1 -Port 5060 -CheckOnly
#>
[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$Port = 5058,
    [string]$Python = "python",
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$worktree = $PSScriptRoot
# The worktree lives at <repo>/.cache/<name>, so the main repository is two levels up.
$repo = Split-Path -Parent (Split-Path -Parent $worktree)

function Write-Check {
    param([bool]$Ok, [string]$Label, [string]$Detail = "")
    $mark = if ($Ok) { "  OK  " } else { " FAIL " }
    $colour = if ($Ok) { "Green" } else { "Red" }
    Write-Host $mark -ForegroundColor $colour -NoNewline
    Write-Host "$Label" -NoNewline
    if ($Detail) { Write-Host "  $Detail" -ForegroundColor DarkGray } else { Write-Host "" }
}

Write-Host ""
Write-Host "DDI Research Workbench - local preflight" -ForegroundColor Cyan
Write-Host "Research prototype, not for clinical use." -ForegroundColor DarkGray
Write-Host ""

$failures = New-Object System.Collections.Generic.List[string]

# --- interpreter ------------------------------------------------------------
$pythonPath = $null
try { $pythonPath = (Get-Command $Python -ErrorAction Stop).Source } catch { }
if ($pythonPath) {
    $version = (& $Python -c "import sys; print('%d.%d.%d' % sys.version_info[:3])") 2>$null
    $major, $minor = ($version -split '\.')[0, 1]
    $supported = ([int]$major -eq 3 -and [int]$minor -ge 11)
    Write-Check $supported "Python $version" $pythonPath
    if (-not $supported) { $failures.Add("Python 3.11 or newer is required; found $version.") }
} else {
    Write-Check $false "Python interpreter '$Python' not found on PATH"
    $failures.Add("Install Python 3.11+ or pass -Python <path to python.exe>.")
}

# --- packages ---------------------------------------------------------------
if ($pythonPath -and $failures.Count -eq 0) {
    # Written to a file rather than passed to `python -c`: PowerShell mangles a multi-line
    # argument, and a probe that fails to parse would report every package as present.
    $probeFile = Join-Path ([System.IO.Path]::GetTempPath()) "ddi_probe_$PID.py"
    $probeSource = @(
        'import importlib, importlib.metadata as md',
        'names = ("flask", "rdkit", "sqlalchemy", "joblib", "sklearn", "xgboost", "numpy", "pydantic")',
        'dists = {"sklearn": "scikit-learn"}',
        'for name in names:',
        '    try:',
        '        importlib.import_module(name)',
        '    except Exception as exc:',
        '        print("missing", name, type(exc).__name__)',
        '        continue',
        '    try:',
        '        print("ok", name, md.version(dists.get(name, name)))',
        '    except Exception:',
        '        print("ok", name, "installed")'
    )
    Set-Content -LiteralPath $probeFile -Value $probeSource -Encoding utf8
    try {
        # -P keeps the temp directory off sys.path without hiding user site-packages, so the
        # probe sees exactly the modules the server will import. (-I would hide them.)
        $lines = @(& $Python -P -B $probeFile)
        $seen = 0
        foreach ($line in $lines) {
            $state, $name, $detail = ($line.Trim() -split '\s+', 3)
            if ($state -notin @("ok", "missing")) { continue }
            $seen++
            Write-Check ($state -eq "ok") "package $name" $detail
            if ($state -ne "ok") {
                $failures.Add("Missing package '$name'. See webapp/requirements-local.txt.")
            }
        }
        if ($seen -eq 0) {
            Write-Check $false "package check" "the probe produced no usable output"
            $failures.Add("Could not verify packages. Run: $Python -m pip install -r webapp/requirements-local.txt")
        }
    } finally {
        Remove-Item -LiteralPath $probeFile -ErrorAction SilentlyContinue
    }
}

# --- artifacts --------------------------------------------------------------
$store = if ($env:DDI_UNIFIED_DB) { $env:DDI_UNIFIED_DB } else { Join-Path $repo "data\ddi.sqlite" }
$artifacts = [ordered]@{
    "interaction store (read-only)"  = $store
    "P1 CYP3A4 model"                = Join-Path $worktree "models\p1-chembl-cyp3a4-v1\model.joblib"
    "drug-group model"               = Join-Path $worktree "models\drug-groups-v1\model.joblib"
    "direct P2 artifacts"            = Join-Path $worktree "models\direct-ddi-followup\manifest.json"
    "rule base"                      = Join-Path $worktree "rules\pk_rules.v1.yaml"
}
foreach ($name in $artifacts.Keys) {
    $path = $artifacts[$name]
    $present = Test-Path -LiteralPath $path -PathType Leaf
    $detail = if ($present) {
        $bytes = (Get-Item -LiteralPath $path).Length
        if ($bytes -ge 1MB) { "{0:N1} MB" -f ($bytes / 1MB) } else { "{0:N0} KB" -f ($bytes / 1KB) }
    } else { $path }
    Write-Check $present $name $detail
    if (-not $present) {
        if ($name -like "interaction store*") {
            $failures.Add("The interaction store is absent. Set DDI_UNIFIED_DB to its path. " +
                          "Nothing is created automatically.")
        } else {
            $failures.Add("Missing artifact for $name at $path.")
        }
    }
}

# Optional: the research worktree powering the on-request replays.
$research = if ($env:DDI_UNIFIED_RESEARCH) { $env:DDI_UNIFIED_RESEARCH }
            else { Join-Path (Split-Path -Parent $worktree) "direct-ddi-generalization" }
if (Test-Path -LiteralPath $research -PathType Container) {
    Write-Check $true "research replays (optional)" $research
} else {
    Write-Host "  SKIP" -ForegroundColor Yellow -NoNewline
    Write-Host " research replays (optional)" -NoNewline
    Write-Host "  not present; the PK reference and FDA replay will report unavailable" -ForegroundColor DarkGray
}

# --- port -------------------------------------------------------------------
$busy = $false
try {
    $busy = [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)
} catch { $busy = $false }
if ($busy) {
    Write-Check $false "TCP port $Port" "already in use"
    $failures.Add("Port $Port is in use. Re-run with -Port <other port>.")
} else {
    Write-Check $true "TCP port $Port" "available"
}

Write-Host ""
if ($failures.Count -gt 0) {
    Write-Host "Preflight failed. Nothing was started and nothing was changed." -ForegroundColor Red
    foreach ($problem in $failures) { Write-Host "  - $problem" -ForegroundColor Red }
    Write-Host ""
    exit 1
}

Write-Host "All checks passed." -ForegroundColor Green
if ($CheckOnly) { Write-Host "-CheckOnly given; not starting the server."; exit 0 }

# --- launch -----------------------------------------------------------------
$env:DDI_UNIFIED_DB = $store
$env:DDI_UNIFIED_PORT = "$Port"
$env:DDI_UNIFIED_HOST = if ($env:DDI_UNIFIED_HOST) { $env:DDI_UNIFIED_HOST } else { "127.0.0.1" }
$env:PYTHONUTF8 = "1"
# Keep BLAS single-threaded: the models are small and thread thrash costs more than it saves.
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"

$url = "http://$($env:DDI_UNIFIED_HOST):$Port/"
Write-Host ""
Write-Host "Open this address in your browser:" -ForegroundColor Cyan
Write-Host "    $url" -ForegroundColor White
Write-Host ""
Write-Host "First analysis loads the models and takes longer than later ones." -ForegroundColor DarkGray
Write-Host "Press Ctrl+C to stop the server." -ForegroundColor DarkGray
Write-Host ""

Push-Location $worktree
try { & $Python -m webapp.app } finally { Pop-Location }
