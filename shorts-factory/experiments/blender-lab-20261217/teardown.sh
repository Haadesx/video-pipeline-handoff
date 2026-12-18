#!/usr/bin/env bash
# Remove the whole Blender experiment. It lives in ONE directory; nothing else
# was installed (no apt packages, no system dirs, no ~/.config/blender).
set -euo pipefail
LAB=/srv/ai/blender-lab-20261217
if [ -d "$LAB" ]; then
  rm -rf "$LAB"
  echo "removed $LAB"
else
  echo "already gone: $LAB"
fi
test -e ~/.config/blender && echo "WARNING: ~/.config/blender exists (should not)" || echo "home config clean"
