#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
URL="http://127.0.0.1:28931"
OPEN_BROWSER=0

for arg in "$@"; do
    case "$arg" in
        --open)
            OPEN_BROWSER=1
            ;;
    esac
done

find_python() {
    for cmd in python3 python; do
        if command -v "$cmd" >/dev/null 2>&1; then
            if "$cmd" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
                printf '%s' "$cmd"
                return 0
            fi
        fi
    done
    return 1
}

if ! PY_BIN="$(find_python)"; then
    printf '%s\n' "[ERRO] Python 3.10+ não encontrado no PATH." >&2
    exit 1
fi

PY_VER="$("$PY_BIN" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
cd "$SCRIPT_DIR"

printf '%s\n' "=============================================="
printf '%s\n' " EchoOS Dot 3 — Servidor Local (Simulador)"
printf ' Python : %s (%s)\n' "$PY_VER" "$PY_BIN"
printf ' Pasta  : %s\n' "$SCRIPT_DIR"
printf ' Painel : %s\n' "$URL"
printf '%s\n' " Bind   : loopback somente (flash/unlock OFF)"
printf '%s\n' " Pressione Ctrl+C para encerrar."
printf '%s\n' "=============================================="

if [ "$OPEN_BROWSER" -eq 1 ]; then
    if command -v xdg-open >/dev/null 2>&1; then
        (sleep 1 && xdg-open "$URL" >/dev/null 2>&1) &
    elif command -v open >/dev/null 2>&1; then
        (sleep 1 && open "$URL" >/dev/null 2>&1) &
    fi
fi

# Repassa argumentos extras exceto --open
if [ "$OPEN_BROWSER" -eq 1 ]; then
    FILTERED_ARGS=""
    for arg in "$@"; do
        [ "$arg" = "--open" ] && continue
        FILTERED_ARGS="$FILTERED_ARGS $arg"
    done
    # shellcheck disable=SC2086
    exec "$PY_BIN" -m backend serve $FILTERED_ARGS
else
    exec "$PY_BIN" -m backend serve "$@"
fi
