#!/usr/bin/env bash
# Only the ephemeral test server and its fixture share this network namespace.
set -euo pipefail
cd "$(dirname "$0")/.."
lab=$(mktemp -d)
name=artist-test-$$
cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    python3 -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$lab"
}
trap cleanup EXIT
python3 - "$lab" <<'PY'
import hashlib, json, pathlib, sys, urllib.request
out = pathlib.Path(sys.argv[1])
with urllib.request.urlopen("https://plex.tv/api/downloads/5.json", timeout=60) as response:
    linux = json.load(response)["computer"]["Linux"]
pkg = next(r for r in linux["releases"] if r["distro"]=="debian" and r["build"]=="linux-x86_64")
assert pkg["url"].startswith("https://downloads.plex.tv/") and pkg["version"] == linux["version"]
print("PMS", pkg["version"])
(out/"build").write_text(pkg["version"])
urllib.request.urlretrieve(pkg["url"], out/"p.deb")
if hashlib.sha1((out/"p.deb").read_bytes()).hexdigest() != pkg["checksum"]:
    sys.exit("Plex package checksum mismatch")
PY
dpkg-deb -x "$lab/p.deb" "$lab/root"
cp plex_artist_sort.py tests/live.py "$lab/"
python3 -m pip install -q --target "$lab/packages" "PlexAPI==$(python3 -c 'from importlib.metadata import version; print(version("plexapi"))')" python-dotenv
album="$lab/music/The Test Band/Album"
mkdir -p "$album"
ffmpeg -loglevel error -f lavfi -i sine=duration=15 -metadata artist='The Test Band' \
    -metadata album_artist='The Test Band' -metadata album=Album -metadata title=Song "$album/01 Song.mp3"
ln "$album/01 Song.mp3" "$lab/seed"
docker run -d --name "$name" --network none -v "$lab:/lab:ro" \
    -e PYTHONPATH=/lab/packages -e PLEX_MEDIA_SERVER_APPLICATION_SUPPORT_DIR=/tmp/data \
    -e PLEX_MEDIA_SERVER_HOME=/lab/root/usr/lib/plexmediaserver \
    -w /lab/root/usr/lib/plexmediaserver python:3.12-slim './Plex Media Server'
docker exec "$name" python /lab/live.py
