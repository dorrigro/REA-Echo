@echo off
setlocal EnableExtensions

pushd "%~dp0" >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Nao foi possivel acessar a pasta do projeto.
    exit /b 1
)

set "URL=http://127.0.0.1:28931"
set "PY_CMD="

where python >nul 2>&1
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if not errorlevel 1 set "PY_CMD=py -3"
    )
)

if not defined PY_CMD (
    echo [ERRO] Python 3.10+ nao encontrado no PATH.
    echo Instale o Python 3 em https://www.python.org/downloads/ e tente novamente.
    popd
    exit /b 1
)

echo ==============================================
echo  EchoOS Dot 3 - Servidor Local (Simulador)
echo  Python : %PY_CMD%
echo  Painel : %URL%
echo  Bind   : loopback somente (flash/unlock OFF)
echo  Pressione Ctrl+C para encerrar.
echo ==============================================

%PY_CMD% -m backend serve %*
set "RC=%ERRORLEVEL%"

popd
exit /b %RC%
