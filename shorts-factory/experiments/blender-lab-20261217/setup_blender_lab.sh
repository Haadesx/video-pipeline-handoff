#!/usr/bin/env bash
# Containment: EVERYTHING this experiment creates lives under $LAB (on the rig).
# Blender is the official portable tarball (no apt install), its user config is
# redirected into $LAB/home via HOME=, the MCP server lives in $LAB/venv.
# Teardown = delete $LAB (see TEARDOWN.md).
set -uo pipefail
LAB=/srv/ai/blender-lab-20261217
VER=5.3.1
SHA=32949925325bb85ee4273ea4c05841aa7abad81c5549c1543409f6824bc182fe
mkdir -p "$LAB/home" "$LAB/out" "$LAB/logs"
cd "$LAB" || exit 1

echo "[1/6] download"
if [ ! -f "blender-$VER-linux-x64.tar.xz" ]; then
  curl -fL --retry 3 -o "blender-$VER-linux-x64.tar.xz" \
    "https://download.blender.org/release/Blender5.3/blender-$VER-linux-x64.tar.xz" || { echo DL_FAIL; exit 1; }
fi
echo "$SHA  blender-$VER-linux-x64.tar.xz" | sha256sum -c - || { echo SHA_FAIL; exit 1; }

echo "[2/6] extract"
[ -d "blender-$VER-linux-x64" ] || tar -xJf "blender-$VER-linux-x64.tar.xz" || { echo TAR_FAIL; exit 1; }

echo "[3/6] version"
HOME="$LAB/home" "./blender-$VER-linux-x64/blender" --version 2>&1 | head -3

echo "[4/6] mcp-for-blender repo"
[ -d mcp-for-blender ] || git clone --depth 1 https://github.com/ahujasid/mcp-for-blender.git || echo CLONE_FAIL
ls mcp-for-blender | head -20

echo "[5/6] mcp venv"
python3 -m venv venv || { echo VENV_FAIL; exit 1; }
./venv/bin/pip -q install --upgrade pip >/dev/null 2>&1
./venv/bin/pip -q install mcp-for-blender 2>/dev/null || ./venv/bin/pip -q install blender-mcp 2>/dev/null || echo PIP_FAIL
./venv/bin/python - <<'PY'
import importlib.metadata as m
for n in ("mcp-for-blender", "blender-mcp"):
    try:
        print("installed", n, m.version(n)); break
    except Exception as e:
        print("no", n)
PY

echo "[6/6] sizes"
du -sh "$LAB" blender-$VER-linux-x64 2>/dev/null
echo SETUP_DONE
