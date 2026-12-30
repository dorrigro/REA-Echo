<#
.SYNOPSIS
    Inicia o servidor local EchoOS Dot 3 (simulador seguro em 127.0.0.1:28931).
.PARAMETER OpenBrowser
    Abre automaticamente http://127.0.0.1:28931 no navegador padrão.
.EXAMPLE
    .\start.ps1
    .\start.ps1 -OpenBrowser
#>
[CmdletBinding()]
param(
    [switch]$OpenBrowser,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectDir = $PSScriptRoot
$Url = "http://127.0.0.1:28931"

function Find-Python {
    $candidates = @(
        @{ Cmd = "python";  Args = @() },
        @{ Cmd = "python3"; Args = @() },
        @{ Cmd = "py";      Args = @("-3") }
    )
    foreach ($c in $candidates) {
        $cmdInfo = Get-Command $c.Cmd -ErrorAction SilentlyContinue
        if (-not $cmdInfo) { continue }
        try {
            $verOutput = & $cmdInfo.Source @($c.Args) -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $verOutput) {
                $parts = $verOutput.Trim().Split(".")
                if ([int]$parts[0] -gt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10)) {
                    return @{ Exe = $cmdInfo.Source; Args = $c.Args; Version = $verOutput.Trim() }
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

$py = Find-Python
if (-not $py) {
    Write-Error "Python 3.10+ não encontrado no PATH. Instale o Python 3 em https://www.python.org/downloads/ e tente novamente."
    exit 1
}

Set-Location -LiteralPath $ProjectDir
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host " EchoOS Dot 3 — Servidor Local (Simulador)" -ForegroundColor Cyan
Write-Host " Python : $($py.Version) ($($py.Exe))"
Write-Host " Pasta  : $ProjectDir"
Write-Host " Painel : $Url" -ForegroundColor Green
Write-Host " Bind   : loopback somente (flash/unlock OFF)"
Write-Host " Pressione Ctrl+C para encerrar."
Write-Host "==============================================" -ForegroundColor Cyan

if ($OpenBrowser) {
    Start-Job -ScriptBlock {
        param($TargetUrl)
        Start-Sleep -Seconds 1
        Start-Process $TargetUrl
    } -ArgumentList $Url | Out-Null
}

& $py.Exe @($py.Args) -m backend serve @ExtraArgs
exit $LASTEXITCODE
