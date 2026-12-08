<#
.SYNOPSIS
    Starts the NeuroRoute Control Plane (FastAPI + built React UI) on Windows.
#>
param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8000,
    [switch]$RebuildFrontend
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

if ($RebuildFrontend -or -not (Test-Path (Join-Path $RepoRoot "frontend\dist\index.html"))) {
    Write-Host "Building NeuroRoute frontend..." -ForegroundColor Cyan
    Push-Location (Join-Path $RepoRoot "frontend")
    if (-not (Test-Path "node_modules")) {
        npm.cmd install
    }
    npm.cmd run build
    Pop-Location
}

Write-Host "Starting NeuroRoute Control Plane at http://${BindHost}:${Port} ..." -ForegroundColor Green
python -m uvicorn neuroroute.api:app --host $BindHost --port $Port
