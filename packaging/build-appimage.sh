#!/bin/sh
# Assemble dist/Preparation-impression-x86_64.AppImage from the PyInstaller folder.
set -eu

ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
APP=preparation-impression
PAYLOAD="$ROOT/dist/$APP"
if [ ! -x "$PAYLOAD/$APP" ]; then
    echo "Binaire introuvable : $PAYLOAD/$APP" >&2
    echo "Lancez d'abord PyInstaller en mode dossier." >&2
    exit 1
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APPDIR="$STAGE/AppDir"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/256x256/apps"

cp -a "$PAYLOAD/." "$APPDIR/usr/bin/"
cp "$ROOT/packaging/$APP.png" "$APPDIR/$APP.png"
cp "$ROOT/packaging/$APP.png" "$APPDIR/.DirIcon"
cp "$ROOT/packaging/$APP.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/$APP.png"
cp "$ROOT/packaging/$APP.desktop" "$APPDIR/$APP.desktop"

cat > "$APPDIR/AppRun" << 'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export LD_LIBRARY_PATH="${HERE}/usr/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "${HERE}/usr/bin/preparation-impression" "$@"
EOF
chmod 755 "$APPDIR/AppRun"

curl -fsSL -o "$STAGE/appimagetool" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
chmod 755 "$STAGE/appimagetool"
mkdir -p "$ROOT/dist"
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 \
    "$STAGE/appimagetool" "$APPDIR" "$ROOT/dist/Preparation-impression-x86_64.AppImage"
chmod 755 "$ROOT/dist/Preparation-impression-x86_64.AppImage"
