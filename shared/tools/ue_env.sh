# Where Unreal Engine is, for every script of this repository. Source it: . shared/tools/ue_env.sh || exit 1
# UE_ROOT in the environment wins: UE_ROOT=/path/to/UE_5.9 colosseum/ue/build.sh past
export UE_ROOT="${UE_ROOT:-/Users/Shared/Epic Games/UE_5.9}"
export UE_CMD="$UE_ROOT/Engine/Binaries/Mac/UnrealEditor-Cmd"                                       # commandlets
export UE_APP="$UE_ROOT/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"           # -game runs
export UAT="$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh"
export UBT_BUILD="$UE_ROOT/Engine/Build/BatchFiles/Mac/Build.sh"
if [ ! -d "$UE_ROOT/Engine" ]; then
    echo "ue_env: no Unreal Engine at $UE_ROOT; set UE_ROOT to the folder holding Engine/" >&2
    return 1
fi
