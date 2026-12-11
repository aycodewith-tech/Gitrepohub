#!/usr/bin/env bash
# GitHub Repo Hub — installer for Linux and macOS
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/github_repo_hub.py"
APP_NAME="GitHub Repo Hub"

if [ ! -f "$SRC" ]; then
    echo "ERROR: github_repo_hub.py not found next to this installer." >&2
    exit 1
fi

PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
    echo "ERROR: python3 not found. Install Python 3.8+ first." >&2
    exit 1
fi

# Check tkinter
if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
    echo "WARNING: tkinter is missing from $PY — the GUI will not launch."
    case "$(uname -s)" in
        Darwin) echo "  Fix: brew install python-tk" ;;
        Linux)  echo "  Fix: sudo apt install python3-tk   (or dnf install python3-tkinter)" ;;
    esac
    echo
fi

OS="$(uname -s)"

if [ "$OS" = "Darwin" ]; then
    DEST="$HOME/Applications/$APP_NAME.app"
    rm -rf "$DEST"
    mkdir -p "$DEST/Contents/MacOS" "$DEST/Contents/Resources"
    cp "$SRC" "$DEST/Contents/Resources/github_repo_hub.py"
    cat > "$DEST/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>$APP_NAME</string>
    <key>CFBundleIdentifier</key><string>com.aycodewithtech.gitrepohub</string>
    <key>CFBundleVersion</key><string>1.0.0</string>
    <key>CFBundleShortVersionString</key><string>1.0.0</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>RepoHub</string>
    <key>LSMinimumSystemVersion</key><string>10.13</string>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
    cat > "$DEST/Contents/MacOS/RepoHub" <<LAUNCH
#!/bin/bash
exec "$PY" "\$HOME/Applications/$APP_NAME.app/Contents/Resources/github_repo_hub.py" "\$@"
LAUNCH
    chmod +x "$DEST/Contents/MacOS/RepoHub"
    ln -sfn "$DEST" "$HOME/Desktop/$APP_NAME"
    echo "Installed: $DEST"
    echo "Shortcut:  ~/Desktop/$APP_NAME"

elif [ "$OS" = "Linux" ]; then
    DEST="$HOME/.local/bin/gitrepohub"
    mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
    cp "$SRC" "$DEST"
    chmod +x "$DEST"
    cat > "$HOME/.local/share/applications/gitrepohub.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=Browse and install GitHub repositories by category
Exec=$PY $DEST
Terminal=false
Categories=Development;
DESKTOP
    chmod +x "$HOME/.local/share/applications/gitrepohub.desktop"
    echo "Installed: $DEST"
    echo "Menu entry: ~/.local/share/applications/gitrepohub.desktop"
    case ":$PATH:" in
        *":$HOME/.local/bin:"*) ;;
        *) echo "Note: add ~/.local/bin to your PATH to run 'gitrepohub'" ;;
    esac
else
    echo "Unsupported OS: $OS (use install.bat on Windows)" >&2
    exit 1
fi

echo
echo "Done. Run: $PY \"$SRC\" --selftest"
