#!/bin/bash
# Package the walk-through as a Mac app and a disk image: tools/package_mac.sh [version]   (default 1.0.0)
# The steps are shared with the Pantheon (../shared/tools/package_mac.sh): a Shipping build of the shared map with
# its two states, the runtime pieces and the tile mosaics (DefaultGame.ini: MapsToCook, DirectoriesToAlwaysCook;
# Content/Data is staged as plain files), symbols stripped, the credits added, signed ad hoc with the app sandbox,
# dist/Colosseum.app and dist/Colosseum-<version>-mac.dmg. It cooks the project's content: run it holding the
# project's lock.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export APP_NAME=Colosseum
export APP_TITLE="The Colosseum"
export APP_SUBTITLE="The Colosseum, c. 130 AD and today"
export APP_INTRO="The Colosseum, c. 130 AD and today: a walk-through. Sources and licences of what it shows."
export APP_CREDITS="reference/sources.md ../shared/assets/statues/manifest.md"
export APP_KEYS="Keys: W A S D and the mouse to walk and look, Shift to walk briskly, F to fly, Tab for the next
viewpoint, T to switch between 130 AD and today, G for the crowd and the games, H for help, Esc to quit.
Twenty little tile mosaics hide in and around the building: the help (H) counts those found."
exec "$ROOT/../shared/tools/package_mac.sh" "$ROOT" "$@"
