#!/usr/bin/env bash
# Vendor render-time assets locally so compositions render offline and deterministically.
# Idempotent: skips files that already exist unless --force is passed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
V="$ROOT/templates/vendor"
mkdir -p "$V/fonts"

UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

fetch() {  # fetch <url> <dest> [force]
  local url="$1" dest="$2" force="${3:-}"
  if [[ -s "$dest" && "$force" != "--force" ]]; then
    echo "skip $(basename "$dest")"
    return 0
  fi
  curl -fsSL -A "$UA" "$url" -o "$dest"
  echo "got  $(basename "$dest")  $(wc -c < "$dest" | tr -d ' ') bytes"
}

fetch "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js" "$V/gsap.min.js" "${1:-}"

# Google Fonts: fetch the CSS for the families we use, then pull each woff2 it references.
CSS="$V/fonts/google.css"
if [[ ! -s "$CSS" || "${1:-}" == "--force" ]]; then
  curl -fsSL -A "$UA" \
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@400;600&display=swap" \
    -o "$CSS"
  echo "got  google.css  $(wc -c < "$CSS" | tr -d ' ') bytes"
fi

# Rewrite the css to local files, downloading only the latin subset blocks.
python3 - "$CSS" "$V/fonts" <<'PY'
import re, sys, urllib.request, os, pathlib
css_path, outdir = sys.argv[1], sys.argv[2]
css = pathlib.Path(css_path).read_text()
blocks = re.findall(r"/\*\s*([\w-]+)\s*\*/\s*@font-face\s*{([^}]+)}", css)
seen = 0
for subset, body in blocks:
    if subset != "latin":
        continue
    fam = re.search(r"font-family:\s*'([^']+)'", body).group(1)
    weight = re.search(r"font-weight:\s*(\d+)", body).group(1)
    url = re.search(r"url\((https://[^)]+\.woff2)\)", body).group(1)
    # Google serves one variable-font file per family; name it by family only.
    name = f"{fam.replace(' ', '')}-latin.woff2"
    dest = os.path.join(outdir, name)
    if not os.path.exists(dest) or os.path.getsize(dest) == 0:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=60).read()
        pathlib.Path(dest).write_bytes(data)
        print(f"got  {name}  {len(data)} bytes")
    seen += 1
print(f"latin faces: {seen}")
PY

cat > "$V/fonts/local.css" <<'CSS'
/* Local font faces (latin subset) — vendored for offline, deterministic renders.
   Google serves variable fonts: one file per family, weight range declared here. */
@font-face { font-family: 'Inter'; font-style: normal; font-weight: 100 900; font-display: block; src: url('Inter-latin.woff2') format('woff2'); }
@font-face { font-family: 'JetBrains Mono'; font-style: normal; font-weight: 100 800; font-display: block; src: url('JetBrainsMono-latin.woff2') format('woff2'); }
CSS

echo "vendor dir: $V"
du -sh "$V"
