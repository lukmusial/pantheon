# Shared settings for the web (Wasm) scripts in this folder. Source it: . shared/web/env.sh
# emscripten 6.0.10 lives outside the repository in ~/dev/emsdk; the browser harness's Playwright in ~/dev/ue-web-venv.
export UE_ROOT="${UE_ROOT:-/Users/Shared/Epic Games/UE_5.9}"
export UAT="$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh"
export UBT_BUILD="$UE_ROOT/Engine/Build/BatchFiles/Mac/Build.sh"
export UE_PY="$UE_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Mac/bin/python3"
export WASM_TOOLS="$UE_ROOT/Engine/Platforms/Wasm/Build/Tools"
export WEB_VENV_PY="${WEB_VENV_PY:-$HOME/dev/ue-web-venv/bin/python}"
export WASM_EMSDK_ROOT="${WASM_EMSDK_ROOT:-$HOME/dev/emsdk}"
# emsdk_env.sh also puts emcc and its node on PATH; quiet, and harmless when already sourced
[ -f "$WASM_EMSDK_ROOT/emsdk_env.sh" ] && . "$WASM_EMSDK_ROOT/emsdk_env.sh" > /dev/null 2>&1
