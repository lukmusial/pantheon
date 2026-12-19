#!/bin/bash
# Package the walk-through as a Mac app and a disk image (as the Pantheon's tools/package_mac.sh):
#   tools/package_mac.sh [version]          (default 1.0.0)
# 1. a Shipping build (RunUAT BuildCookRun) of the shared map with its two states, the runtime pieces and the
#    tile mosaics (DefaultGame.ini: MapsToCook, DirectoriesToAlwaysCook; Content/Data is staged as plain files);
# 2. the program's symbol tables stripped;
# 3. Contents/Resources/CREDITS.txt: reference/sources.md and the statues' manifest (shared/assets/statues);
# 4. signed again ad hoc, with the app sandbox as its only entitlement (no Developer ID: the first launch
#    needs "Open Anyway", explained in the disk image);
# 5. dist/Colosseum.app (the previous one moved to dist/Colosseum.prev.app) and
#    dist/Colosseum-<version>-mac.dmg with the app, a link to Applications, the credits and how to open it.
# It cooks the project's content: run it holding the project's lock.
set -euo pipefail
VERSION=${1:-1.0.0}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
UAT="/Users/Shared/Epic Games/UE_5.9/Engine/Build/BatchFiles/RunUAT.sh"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

"$UAT" BuildCookRun -project="$ROOT/ue/Colosseum/Colosseum.uproject" -platform=Mac -clientconfig=Shipping \
    -build -cook -stage -pak -iostore -compressed -nop4 -utf8output -unattended > "$ROOT/dist_build.log" 2>&1 \
    || { tail -30 "$ROOT/dist_build.log"; exit 1; }
grep -q "BUILD SUCCESSFUL" "$ROOT/dist_build.log" || { tail -30 "$ROOT/dist_build.log"; exit 1; }

APP="$WORK/Colosseum.app"
ditto "$ROOT/ue/Colosseum/Saved/StagedBuilds/Mac/Colosseum-Mac-Shipping.app" "$APP"
strip -x "$APP/Contents/MacOS/Colosseum-Mac-Shipping" 2>/dev/null || true
{
    echo "The Colosseum, c. 130 AD and today: a walk-through. Sources and licences of what it shows."
    for f in reference/sources.md ../shared/assets/statues/manifest.md; do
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
if [ -d "$ROOT/dist/Colosseum.app" ]; then
    rm -rf "$ROOT/dist/Colosseum.prev.app"
    mv "$ROOT/dist/Colosseum.app" "$ROOT/dist/Colosseum.prev.app"
fi
ditto "$APP" "$ROOT/dist/Colosseum.app"

DMG="$WORK/dmg"
mkdir -p "$DMG"
ditto "$APP" "$DMG/The Colosseum.app"
ln -s /Applications "$DMG/Applications"
cp "$APP/Contents/Resources/CREDITS.txt" "$DMG/Credits.txt"
cat > "$DMG/How to open.txt" <<'EOF'
The Colosseum, c. 130 AD and today - for Macs with Apple silicon, macOS 14 or later.

1. Drag "The Colosseum" onto Applications.
2. The app is not notarised by Apple, so the first time macOS will refuse to open it. Open it once,
   choose Done, then go to System Settings > Privacy & Security, scroll down and choose "Open Anyway".
   (Or, in Terminal: xattr -dr com.apple.quarantine "/Applications/The Colosseum.app")

Keys: W A S D and the mouse to walk and look, Shift to walk briskly, F to fly, Tab for the next
viewpoint, T to switch between 130 AD and today, G for the crowd and the games, H for help, Esc to quit.
Twenty little tile mosaics hide in and around the building: the help (H) counts those found.
EOF
hdiutil create -volname "The Colosseum" -srcfolder "$DMG" -fs APFS -format ULMO -ov \
    "$ROOT/dist/Colosseum-$VERSION-mac.dmg" > /dev/null
hdiutil verify "$ROOT/dist/Colosseum-$VERSION-mac.dmg" > /dev/null
du -sh "$ROOT/dist/Colosseum.app" "$ROOT/dist/Colosseum-$VERSION-mac.dmg"
