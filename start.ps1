# GestureGroove launcher for Windows.
# Starts the backend, the camera and the frontend, then opens the Spotify login.
# Press Ctrl+C to stop everything (frontend first, then backend).

$ErrorActionPreference = "Stop"

$Root     = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend  = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Uvicorn  = Join-Path $Backend ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $Uvicorn)) {
    Write-Host "Backend virtual environment not found. Run this first:" -ForegroundColor Red
    Write-Host "  cd backend; python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt"
    exit 1
}
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    Write-Host "Frontend packages not found. Run this first:" -ForegroundColor Red
    Write-Host "  cd frontend; npm install"
    exit 1
}
# First-time setup: make sure a Spotify Client ID is configured.
$EnvFile = Join-Path $Backend ".env"
$hasId = $false
if (Test-Path $EnvFile) {
    $text = Get-Content $EnvFile -Raw
    $hasId = ($text -match "SPOTIFY_CLIENT_ID\s*=\s*\S+") -and ($text -notmatch "your_client_id")
}

if (-not $hasId) {
    Write-Host ""
    Write-Host "First-time setup: GestureGroove needs your own Spotify app." -ForegroundColor Yellow
    Write-Host "  1. Open https://developer.spotify.com/dashboard and create an app"
    Write-Host "  2. Tick 'Web API' and add this Redirect URI:  http://127.0.0.1:8000/callback"
    Write-Host "  3. Open the app's Settings and copy the Client ID"
    Write-Host ""
    $id = (Read-Host "Paste your Spotify Client ID").Trim()
    if (-not $id) {
        Write-Host "No Client ID entered." -ForegroundColor Red
        exit 1
    }
    Set-Content -Path $EnvFile -Value "SPOTIFY_CLIENT_ID=$id" -Encoding ascii
    Write-Host "Saved to backend\.env" -ForegroundColor Green
}

# IDs of the processes listening on a port.
function Get-PortOwner($Port) {
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}

# Wait until a URL answers, or the process dies, or the time runs out.
function Wait-Url($Url, $Seconds, $Process) {
    for ($i = 0; $i -lt $Seconds; $i++) {
        if ($Process.HasExited) { return $false }
        try {
            Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
            return $true
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    return $false
}

# Stop a process tree, then wait until its port is free.
# The port check catches child processes left behind after the parent has exited.
function Stop-App($Process, $Port, $Name) {
    if (-not $Process) { return }   # we never started it

    Write-Host "Stopping $Name..."
    if (-not $Process.HasExited) {
        & taskkill /PID $Process.Id /T /F 2>$null | Out-Null
    }

    for ($i = 0; $i -lt 50; $i++) {
        $owners = @(Get-PortOwner $Port)
        if ($owners.Count -eq 0) {
            Write-Host "$Name stopped."
            return
        }
        foreach ($id in $owners) {
            & taskkill /PID $id /T /F 2>$null | Out-Null
        }
        Start-Sleep -Milliseconds 100
    }
    Write-Host "$Name may still be running on port $Port." -ForegroundColor Yellow
}

$backendProc  = $null
$frontendProc = $null

try {
    # Both ports must be free, so cleanup only ever stops what this script started.
    foreach ($port in 8000, 5173) {
        if (Get-PortOwner $port) {
            throw "Port $port is already in use. Close the other copy and try again."
        }
    }

    Write-Host "Starting GestureGroove..."

    # Backend (no --reload, so the camera thread isn't started twice)
    $backendProc = Start-Process -FilePath $Uvicorn `
        -ArgumentList "main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $Backend -PassThru -NoNewWindow

    Write-Host "Waiting for backend..."
    if (-not (Wait-Url "http://127.0.0.1:8000/docs" 40 $backendProc)) {
        throw "Backend failed to start."
    }
    Write-Host "Backend is running."

    Start-Sleep -Seconds 2
    Write-Host "Starting webcam..."
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/vision/start" | Out-Null

    # Frontend
    $frontendProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort" `
        -WorkingDirectory $Frontend -PassThru -NoNewWindow

    Write-Host "Waiting for frontend..."
    if (-not (Wait-Url "http://127.0.0.1:5173" 40 $frontendProc)) {
        throw "Frontend failed to start."
    }
    Write-Host "Frontend is running."

    # Open the app (it goes to Spotify login only if you are not logged in yet)
    Start-Process "http://127.0.0.1:8000/login"

    Write-Host ""
    Write-Host "GestureGroove is ready!" -ForegroundColor Green
    Write-Host "Frontend: http://127.0.0.1:5173"
    Write-Host "Backend:  http://127.0.0.1:8000"
    Write-Host "Press Ctrl+C to stop everything."

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
}
finally {
    # A failed taskkill must not abort the rest of the cleanup.
    $ErrorActionPreference = "Continue"

    Write-Host ""
    Write-Host "Stopping GestureGroove..."
    Stop-App $frontendProc 5173 "Frontend"
    Stop-App $backendProc 8000 "Backend"
    Write-Host "GestureGroove stopped."
}