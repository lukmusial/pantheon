#!/bin/bash
# Package the walk-through as a Mac app and a disk image: tools/package_mac.sh [version]   (default 1.0.0)
# The steps are shared with the Colosseum (../shared/tools/package_mac.sh): a Shipping build, symbols stripped,
# the credits added, signed ad hoc with the app sandbox, dist/Pantheon.app and dist/Pantheon-<version>-mac.dmg.
# World textures are capped at 2048 px for the Mac app by ue/Pantheon/Config/DefaultDeviceProfiles.ini, and the
# unused NNE plugins are off in the .uproject. It cooks the project's content: run it holding the project's lock.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export APP_NAME=Pantheon
export APP_TITLE="The Pantheon"
export APP_SUBTITLE="The Pantheon, c. 126 AD"
export APP_INTRO=docs/app_credits.txt
# the statue manifest is shared with the Colosseum
export APP_CREDITS="../shared/assets/statues/manifest.md assets/paintings/sources.md assets/eagle/photos/SOURCES.md"
export APP_KEYS="Keys: W A S D and the mouse to walk and look, Shift to walk briskly, F to fly, Tab for the next
viewpoint, G for the ghosts, H for help, Esc to quit.
Seven little tile mosaics hide in and around the building: the help (H) counts those found."
exec "$ROOT/../shared/tools/package_mac.sh" "$ROOT" "$@"
