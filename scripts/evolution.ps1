<#
.SYNOPSIS
    Ejecuta un comando con la base de datos de Aislamiento Evolution.

.DESCRIPTION
    Fija LIFEOS_DATABASE_URL (y LIFEOS_DATA_DIR) hacia
    %LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db y ejecuta el comando
    pedido, verificando antes de correr que la URL resuelta NO apunte a la
    base de Mind (%LOCALAPPDATA%\LifeOS\lifeos.db).

    Motivo (CAL-002 / aislamiento Evolution-Mind): sin estas variables, la
    configuracion por defecto de app/core/config.py resuelve
    %LOCALAPPDATA%\LifeOS\lifeos.db, que es la base de Mind. Ejecutar alembic
    sin el wrapper escribiria en la base de Mind.

    Excepcion deliberada: para `pytest` se limpia LIFEOS_DATABASE_URL y NO se
    fija ninguna, porque tests/conftest.py fija LIFEOS_DATA_DIR a un directorio
    temporal. Si LIFEOS_DATABASE_URL quedara definida, config.py la prioriza
    sobre LIFEOS_DATA_DIR y los tests escribirian en la base de Evolution.

    Las variables LIFEOS_DATABASE_URL y LIFEOS_DATA_DIR se RESTAUREN a su
    valor previo (definido o no) al terminar, dentro de un finally. Los
    scripts de PowerShell corren en el proceso actual del llamador: sin esta
    restauracion, la URL quedaria filtrada en la sesion y un `pytest`
    posterior a secas escribiria en la base real de Evolution (P8 P1-1).

.USING PYTEST (P8 P2-5)
    El UNICO camino soportado para tests es:

        scripts/evolution.ps1 pytest [-q]

    No usar `python -m pytest` ni `pytest` a secas desde una sesion donde se
    haya ejecutado este wrapper sin restaurar (o con LIFEOS_DATABASE_URL
    exportada a mano): config.py prioriza esa variable y los tests correrian
    contra la base real. conftest.py elimina LIFEOS_DATABASE_URL y verifica
    que la URL resuelta apunte al directorio temporal, pero la primera linea
    de defensa es invocar siempre el wrapper.

.PARAMETER Command
    Comando a ejecutar: alembic, pytest, ruff, python, uvicorn, node, ...

.PARAMETER Rest
    Argumentos del comando (ej: "upgrade head", "current", "-q").

.PARAMETER Root
    Ejecuta en la raiz del repositorio en vez de en backend/
    (util para node --check sobre frontend/).

.PARAMETER Verify
    Solo imprime la configuracion resuelta y termina sin ejecutar nada.

.EXAMPLE
    ../scripts/evolution.ps1 alembic current
    ../scripts/evolution.ps1 alembic upgrade head
    ../scripts/evolution.ps1 pytest -q
    ../scripts/evolution.ps1 -Root node --check frontend/assets/js/calendar.js
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Command,

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Rest = @(),

    [switch]$Root,
    [switch]$Verify
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "backend"

# Ruta exclusiva de Evolution. Nunca LifeOS\lifeos.db (esa es de Mind).
$evolutionDataDir = Join-Path $env:LOCALAPPDATA "LifeOS_Evolution"
$evolutionDbFile = Join-Path $evolutionDataDir "lifeos_evolution.db"
$evolutionDbUrl = "sqlite:///" + ($evolutionDbFile -replace "\\", "/")

# Guardas de seguridad: fallar rapido si la ruta resuelta no es de Evolution.
if ($evolutionDbFile -notlike "*LifeOS_Evolution*") {
    Write-Error "La ruta resuelta no pertenece a Evolution: $evolutionDbFile"
    exit 1
}
if ($evolutionDbUrl -like "*LifeOS\lifeos.db*" -or $evolutionDbUrl -like "*LifeOS/lifeos.db*") {
    Write-Error "Riesgo: la URL resuelta apuntaria a la base de Mind: $evolutionDbUrl"
    exit 1
}

$useTempDbForTests = ($Command -eq "pytest")

# P8 P1-1: capturar el estado previo para restaurarlo SIEMPRE al terminar.
# $null significa "no definida"; cadena vacia significa "definida vacia": se
# distinguen para no inventar valores en la sesion del llamador.
$prevDatabaseUrl = [Environment]::GetEnvironmentVariable(
    "LIFEOS_DATABASE_URL", "Process"
)
$prevDataDir = [Environment]::GetEnvironmentVariable(
    "LIFEOS_DATA_DIR", "Process"
)

function Restore-EnvVar([string]$Name, [string]$Value) {
    if ($null -eq $Value) {
        Remove-Item "Env:$Name" -ErrorAction SilentlyContinue
    } else {
        Set-Item "Env:$Name" -Value $Value
    }
}

try {
    if ($useTempDbForTests) {
        # Los tests usan LIFEOS_DATA_DIR temporal (conftest). LIFEOS_DATABASE_URL
        # tiene prioridad en config.py y romperia ese aislamiento: eliminarla.
        Remove-Item Env:LIFEOS_DATABASE_URL -ErrorAction SilentlyContinue
        $env:LIFEOS_DATA_DIR = $evolutionDataDir
        $resolvedUrl = "SIN LIFEOS_DATABASE_URL (los tests usan su propio directorio temporal)"
    } else {
        if (-not (Test-Path $evolutionDataDir)) {
            New-Item -ItemType Directory -Path $evolutionDataDir -Force | Out-Null
        }
        $env:LIFEOS_DATABASE_URL = $evolutionDbUrl
        $env:LIFEOS_DATA_DIR = $evolutionDataDir
        $resolvedUrl = $evolutionDbUrl
    }

    Write-Host "[evolution] comando        : $Command $($Rest -join ' ')"
    Write-Host "[evolution] LIFEOS_DATA_DIR: $env:LIFEOS_DATA_DIR"
    Write-Host "[evolution] database_url   : $resolvedUrl"
    if (Test-Path $evolutionDbFile) {
        Write-Host "[evolution] archivo DB     : EXISTE ($((Get-Item $evolutionDbFile).Length) bytes)"
    } else {
        Write-Host "[evolution] archivo DB     : no existe aun (lo creara alembic)"
    }

    if ($Verify -or -not $Command) {
        if (-not $Command) {
            Write-Host "[evolution] sin comando: solo verificacion."
        }
        exit 0
    }

    $targetDir = $(if ($Root) { $repoRoot } else { $backendDir })
    Push-Location $targetDir
    try {
        # Un comando nativo que escribe en stderr (warnings de pytest, avisos de
        # ruff, etc.) no debe abortar el wrapper: el estado real del comando
        # es $LASTEXITCODE.
        $previousErrorAction = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & $Command @Rest
            $exitCode = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $previousErrorAction
        }
    } finally {
        Pop-Location
    }
} finally {
    # P8 P1-1: restaurar el entorno aunque el comando falle o se use exit.
    Restore-EnvVar "LIFEOS_DATABASE_URL" $prevDatabaseUrl
    Restore-EnvVar "LIFEOS_DATA_DIR" $prevDataDir
}

if ($null -eq $exitCode) { $exitCode = 0 }
exit $exitCode
