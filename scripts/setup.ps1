# NCC Setup — Prerequisite Checker
# Run: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

Write-Host "`n  NCC Setup — Prerequisite Checker" -ForegroundColor Cyan
Write-Host "  ================================`n"

$ok = $true

# 1. Python
Write-Host "[1/6] Python 3.10+ ... " -NoNewline
try {
    $pyVer = python --version 2>&1
    if ($pyVer -match "3\.\d+") {
        Write-Host $pyVer -ForegroundColor Green
    } else {
        Write-Host "MISSING" -ForegroundColor Red; $ok = $false
    }
} catch { Write-Host "MISSING" -ForegroundColor Red; $ok = $false }

# 2. pip
Write-Host "[2/6] pip ... " -NoNewline
try {
    $pipVer = pip --version 2>&1
    Write-Host "OK ($pipVer)" -ForegroundColor Green
} catch { Write-Host "MISSING" -ForegroundColor Red; $ok = $false }

# 3. Node.js (for MCP servers)
Write-Host "[3/6] Node.js ... " -NoNewline
try {
    $nodeVer = node --version 2>&1
    Write-Host $nodeVer -ForegroundColor Green
} catch { Write-Host "MISSING (needed for MCP servers)" -ForegroundColor Yellow }

# 4. Ollama
Write-Host "[4/6] Ollama ... " -NoNewline
try {
    $ollamaVer = ollama --version 2>&1
    Write-Host $ollamaVer -ForegroundColor Green
    Write-Host "       Models: " -NoNewline
    $models = ollama list 2>&1 | Select-Object -Skip 1
    Write-Host ($models | ForEach-Object { ($_ -split '\s+')[0] }) -Separator ", " -ForegroundColor Cyan
} catch { Write-Host "MISSING" -ForegroundColor Red; $ok = $false }

# 5. Docker
Write-Host "[5/6] Docker ... " -NoNewline
try {
    $dockerVer = docker --version 2>&1
    Write-Host $dockerVer -ForegroundColor Green
} catch { Write-Host "MISSING (needed for SearXNG)" -ForegroundColor Yellow }

# 6. Windows Terminal
Write-Host "[6/6] Windows Terminal ... " -NoNewline
try {
    $wt = where.exe wt 2>&1
    Write-Host "OK" -ForegroundColor Green
} catch { Write-Host "MISSING (terminal mode unavailable)" -ForegroundColor Yellow }

Write-Host ""
if ($ok) {
    Write-Host "  All required prerequisites met!" -ForegroundColor Green
    Write-Host "  Run: pip install -e . && python -m ncc.main`n"
} else {
    Write-Host "  Some prerequisites missing. Install them first.`n" -ForegroundColor Red
}
