#!/bin/sh
# Installs the `deslopify` command for this user. Re-run it to update.
set -eu

REPO=$(cd "$(dirname "$0")" && pwd)
VENV="${DESLOPIFY_HOME:-$HOME/.deslopify}"
BIN="${DESLOPIFY_BIN:-$HOME/.local/bin}"
PYTHON="${PYTHON:-python3}"

if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    echo "deslopify needs Python 3.10 or newer; set PYTHON=/path/to/python3" >&2
    exit 1
fi

[ -x "$VENV/bin/python" ] || "$PYTHON" -m venv "$VENV"
"$VENV/bin/pip" install --quiet --disable-pip-version-check "$REPO"
"$VENV/bin/pip" install --quiet --disable-pip-version-check --force-reinstall --no-deps "$REPO"

mkdir -p "$BIN"
ln -sf "$VENV/bin/deslopify" "$BIN/deslopify"

echo "Installed $BIN/deslopify ($("$VENV/bin/deslopify" --version))"
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) echo "Add $BIN to your PATH to use it" ;;
esac
echo "Next: run \`deslopify install\` in each repository you want cleaned"
