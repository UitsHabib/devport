#!/usr/bin/env bash
# Install devport into ${INSTALL_DIR:-$HOME/.local/bin}.
#
#   ./install.sh
#   curl -fsSL https://raw.githubusercontent.com/UitsHabib/devport/main/install.sh | bash
set -euo pipefail

RAW_URL="https://raw.githubusercontent.com/UitsHabib/devport/main/devport"
INSTALL_DIR="${INSTALL_DIR:-$HOME/.local/bin}"
TARGET="$INSTALL_DIR/devport"

here=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "$(dirname "${BASH_SOURCE[0]}")/devport" ]; then
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

mkdir -p "$INSTALL_DIR"
if [ -n "$here" ]; then
  install -m 0755 "$here/devport" "$TARGET"
else
  tmp="$(mktemp)"
  trap 'rm -f "$tmp"' EXIT
  curl -fsSL "$RAW_URL" -o "$tmp"
  install -m 0755 "$tmp" "$TARGET"
fi

echo "Installed devport -> $TARGET"

case ":$PATH:" in
  *":$INSTALL_DIR:"*) ;;
  *)
    echo "Note: $INSTALL_DIR is not on your PATH. Add it to your shell profile:"
    echo "  export PATH=\"$INSTALL_DIR:\$PATH\""
    ;;
esac

if ! command -v lsof >/dev/null 2>&1; then
  echo "Warning: lsof was not found; devport needs it to detect running servers." >&2
fi

"$TARGET" --version
