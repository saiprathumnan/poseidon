# Launches Project Poseidon: FastAPI backend (:8420) + Vite frontend (:5173).
# Both run in their own windows and keep running independently.
#
# Startup sequence: Python -> Node -> Ollama (start if needed, verify model) ->
# Backend (verify port is actually ours, self-restarting watchdog) -> Frontend
# -> health check -> open browser. Every step prints a readable pass/fail line
# instead of failing silently.

$root = $PSScriptRoot
$BackendPort = 8420
$ChatModel = "qwen2.5-coder:7b"

function Write-Step($ok, $msg) {
  if ($ok) { Write-Host "[OK]   $msg" -ForegroundColor Green }
  else     { Write-Host "[FAIL] $msg" -ForegroundColor Red }
}

New-Item -ItemType Directory -Force -Path "$root\logs" | Out-Null

# --- Python ---------------------------------------------------------------
$py = Get-Command py -ErrorAction SilentlyContinue
Write-Step ($null -ne $py) "Python launcher (py) found"
if (-not $py) { Write-Host "Install Python 3.13 and retry."; exit 1 }

# --- Node -------------------------------------------------------------------
$node = Get-Command node -ErrorAction SilentlyContinue
Write-Step ($null -ne $node) "Node.js found"
if (-not $node) { Write-Host "Install Node.js and retry."; exit 1 }

# --- Ollama: start if needed, verify the chat model is installed -----------
function Test-OllamaUp {
  try { Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null; return $true }
  catch { return $false }
}

if (-not (Test-OllamaUp)) {
  Write-Host "Ollama not responding - starting ollama serve..."
  Start-Process -WindowStyle Hidden -FilePath "ollama" -ArgumentList "serve"
  $deadline = (Get-Date).AddSeconds(20)
  while (-not (Test-OllamaUp) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
}
$ollamaUp = Test-OllamaUp
Write-Step $ollamaUp "Ollama daemon reachable on :11434"
if (-not $ollamaUp) {
  Write-Host "[FAIL] Ollama is not running and could not be started. The chat" -ForegroundColor Red
  Write-Host "       Copilot will report itself offline until Ollama is available." -ForegroundColor Red
}

if ($ollamaUp) {
  $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
  $haveModel = @($tags.models | Where-Object { $_.name -eq $ChatModel }).Count -gt 0
  Write-Step $haveModel "Chat model '$ChatModel' installed"
  if (-not $haveModel) {
    Write-Host "Pulling $ChatModel (this can take a while)..."
    & ollama pull $ChatModel
    Write-Step ($LASTEXITCODE -eq 0) "Pulled $ChatModel"
  }
}

# --- Backend: make sure whatever is on our port is actually Poseidon -------
function Test-IsPoseidon($port) {
  try {
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 3
    return $null -ne $r.backend
  } catch { return $false }
}

$listener = Get-NetTCPConnection -LocalPort $BackendPort -State Listen -ErrorAction SilentlyContinue
if ($listener) {
  if (Test-IsPoseidon $BackendPort) {
    Write-Step $true "Backend already running on :$BackendPort (verified it is Poseidon)"
  } else {
    Write-Host "[WARN] Port $BackendPort is held by a DIFFERENT application - stopping it." -ForegroundColor Yellow
    $listener | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1
    $listener = $null
  }
}

if (-not $listener) {
  # Self-restarting watchdog: if uvicorn ever exits (crash, OOM, teardown),
  # relaunch it immediately so nothing else can grab the port in the gap -
  # this is what let an unrelated app hijack :8000 in the past.
  $watchdog = @"
:loop
py -3.13 -m uvicorn main:app --port $BackendPort >> logs\backend.log 2>&1
echo [%date% %time%] backend exited, restarting >> logs\backend.log
goto loop
"@
  $watchdog | Set-Content -Path "$root\logs\_watchdog.bat" -Encoding ASCII
  Start-Process -WorkingDirectory $root -WindowStyle Hidden -FilePath "cmd.exe" -ArgumentList "/c", "logs\_watchdog.bat"
  Write-Host "Backend starting on http://localhost:$BackendPort (watchdog log: logs\backend.log)"

  $deadline = (Get-Date).AddSeconds(20)
  while (-not (Test-IsPoseidon $BackendPort) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
}
Write-Step (Test-IsPoseidon $BackendPort) "Backend responding as Poseidon on :$BackendPort"

# --- Frontend ---------------------------------------------------------------
if (-not (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue)) {
  Start-Process -WorkingDirectory $root -FilePath "cmd" -ArgumentList "/c", "npm run dev"
  Write-Host "Frontend starting on http://localhost:5173"
} else {
  Write-Step $true "Frontend already running on :5173"
}

# --- Health check -------------------------------------------------------
Start-Sleep -Seconds 2
try {
  $health = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/api/health" -TimeoutSec 10
  Write-Step ($health.status -eq "healthy") "Health check: backend=$($health.backend) ai=$($health.ai.status) model=$($health.ai.model)"
  if ($health.ai.detail) { Write-Host "       $($health.ai.detail)" -ForegroundColor Yellow }
} catch {
  Write-Step $false "Health check unreachable: $($_.Exception.Message)"
}

Start-Process "http://localhost:5173"
