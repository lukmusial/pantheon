#!/bin/bash
# Package a monument walk-through as a Mac app and a disk image. Each project calls it from its own
# tools/package_mac.sh, which sets what is its own:
#   APP_NAME       the Unreal project's name: ue/<APP_NAME>/<APP_NAME>.uproject, dist/<APP_NAME>.app
#   APP_TITLE      the app's name in the disk image ("The Pantheon")
#   APP_SUBTITLE   the first line of "How to open.txt" ("The Pantheon, c. 126 AD")
#   APP_KEYS       the keys paragraph of "How to open.txt"
#   APP_INTRO      the first part of CREDITS.txt: a file in the project (cat), or else a line of text
#   APP_CREDITS    files in the project whose text follows, each under its name (paths from the project folder)
# and then: shared/tools/package_mac.sh <project folder> [version]   (version default 1.0.0)
#
# 1. a Shipping build (RunUAT BuildCookRun) of what the project's DefaultGame.ini cooks and stages;
# 2. the program's symbol tables stripped;
# 3. Contents/Resources/CREDITS.txt from APP_INTRO and APP_CREDITS;
# 4. signed again ad hoc, with the app sandbox as its only entitlement (no Developer ID: the first launch
#    needs "Open Anyway", explained in the disk image);
# 5. dist/<APP_NAME>.app (the previous one moved to dist/<APP_NAME>.prev.app) and
#    dist/<APP_NAME>-<version>-mac.dmg with the app, a link to Applications, the credits and how to open it.
# The build log is <project>/dist_build.log. It cooks the project's content: run it holding the project's lock.
set -euo pipefail
ROOT=$(cd "${1:?usage: package_mac.sh <project folder> [version]}" && pwd)
VERSION=${2:-1.0.0}
: "${APP_NAME:?}" "${APP_TITLE:?}" "${APP_SUBTITLE:?}" "${APP_KEYS:?}" "${APP_INTRO:=}" "${APP_CREDITS:=}"
UAT="/Users/Shared/Epic Games/UE_5.9/Engine/Build/BatchFiles/RunUAT.sh"
LOG="$ROOT/dist_build.log"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

"$UAT" BuildCookRun -project="$ROOT/ue/$APP_NAME/$APP_NAME.uproject" -platform=Mac -clientconfig=Shipping \
    -build -cook -stage -pak -iostore -compressed -nop4 -utf8output -unattended -WaitForUATMutex > "$LOG" 2>&1 \
    || { tail -30 "$LOG"; exit 1; }
grep -q "BUILD SUCCESSFUL" "$LOG" || { tail -30 "$LOG"; exit 1; }

APP="$WORK/$APP_NAME.app"
ditto "$ROOT/ue/$APP_NAME/Saved/StagedBuilds/Mac/$APP_NAME-Mac-Shipping.app" "$APP"
strip -x "$APP/Contents/MacOS/$APP_NAME-Mac-Shipping" 2>/dev/null || true
{
    if [ -n "$APP_INTRO" ] && [ -f "$ROOT/$APP_INTRO" ]; then
        cat "$ROOT/$APP_INTRO"
    else
        echo "$APP_INTRO"
    fi
    for f in $APP_CREDITS; do
        printf '\n\n==== %s ====\n\n' "$f"
        cat "$ROOT/$f"
    done
} > "$APP/Contents/Resources/CREDITS.txt"
cat > "$WORK/sandbox.entitlements" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>com.apple.security.app-sandbox</key><true/></dict></plist>
EOF
codesign --force -s - --entitlements "$WORK/sandbox.entitlements" "$APP"
codesign --verify --deep "$APP"

mkdir -p "$ROOT/dist"
if [ -d "$ROOT/dist/$APP_NAME.app" ]; then
    rm -rf "$ROOT/dist/$APP_NAME.prev.app"
    mv "$ROOT/dist/$APP_NAME.app" "$ROOT/dist/$APP_NAME.prev.app"
fi
ditto "$APP" "$ROOT/dist/$APP_NAME.app"

DMG="$WORK/dmg"
mkdir -p "$DMG"
ditto "$APP" "$DMG/$APP_TITLE.app"
ln -s /Applications "$DMG/Applications"
cp "$APP/Contents/Resources/CREDITS.txt" "$DMG/Credits.txt"
cat > "$DMG/How to open.txt" <<EOF
$APP_SUBTITLE - for Macs with Apple silicon, macOS 14 or later.

1. Drag "$APP_TITLE" onto Applications.
2. The app is not notarised by Apple, so the first time macOS will refuse to open it. Open it once,
   choose Done, then go to System Settings > Privacy & Security, scroll down and choose "Open Anyway".
   (Or, in Terminal: xattr -dr com.apple.quarantine "/Applications/$APP_TITLE.app")

$APP_KEYS
EOF
hdiutil create -volname "$APP_TITLE" -srcfolder "$DMG" -fs APFS -format ULMO -ov \
    "$ROOT/dist/$APP_NAME-$VERSION-mac.dmg" > /dev/null
hdiutil verify "$ROOT/dist/$APP_NAME-$VERSION-mac.dmg" > /dev/null
du -sh "$ROOT/dist/$APP_NAME.app" "$ROOT/dist/$APP_NAME-$VERSION-mac.dmg"
