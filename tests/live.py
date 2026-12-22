"""Run inside tests/live.sh only. No URL, configuration or secrets from the host."""

import hashlib
import io
import os
import socket
import time
from contextlib import redirect_stdout
from pathlib import Path

import requests
from plexapi.exceptions import BadRequest
from plexapi.server import PlexServer

import plex_artist_sort as app

assert [n for _, n in socket.if_nameindex()] == ["lo"]
root = app.ROOT = Path("/tmp/test")
root.mkdir(mode=0o700)
url = "http://127.0.0.1:32400"
token = os.urandom(16).hex()
(root / ".env").write_text(
    f"PLEX_URL={url}\nPLEX_TOKEN={token}\nPLEX_LIBRARIES=Music\n"
)
(root / ".env").chmod(0o600)
for _ in range(60):
    try:
        server = PlexServer(url, token, timeout=5)
        break
    except (requests.RequestException, BadRequest):
        time.sleep(1)
else:
    raise RuntimeError("PMS did not start")
assert server.version == Path("/lab/build").read_text()
assert not server.library.sections() and server.query("/identity").get("claimed") == "0"
server.library.add(
    "Music",
    "artist",
    "tv.plex.agents.music",
    "Plex Music",
    "/lab/music",
    language="en-US",
    preferLocalMetadata=1,
)
for _ in range(120):
    section = server.library.section("Music")
    if section.all() and section.all()[0].albums():
        break
    time.sleep(1)
for _ in range(60):
    time.sleep(1)
    if not server.activities:
        break
else:
    raise RuntimeError("PMS did not finish ingesting the fixture")
(artist,) = section.all()
assert artist.title == "The Test Band"
artist.editSortTitle("Band, Test", locked=False)
artist.reload()
assert artist.titleSort == "Band, Test" and not any(
    f.name == "titleSort" and f.locked for f in artist.fields
)
# Exercise the installed candidate in isolation without changing production pins.
app.API = app.version("plexapi")


def snapshot():
    artist.reload()
    (album,) = artist.albums()
    (track,) = album.tracks()
    media = next(Path("/lab/music").rglob("*.mp3"))
    assert media.samefile("/lab/seed") and media.stat().st_nlink == 2
    fields = (
        "title",
        "summary",
        "guid",
        "thumb",
        "art",
        "rating",
        "userRating",
        "viewCount",
        "lastViewedAt",
        "addedAt",
        "parentTitle",
        "index",
    )
    return (
        media.stat().st_ino,
        hashlib.sha256(media.read_bytes()).digest(),
        [tuple(item._data.get(k) for k in fields) for item in (artist, album, track)],
        album.titleSort,
        track.titleSort,
        server.playlists(),
    )


def check(updated, *flags):
    out = io.StringIO()
    with redirect_stdout(out):
        status = app.main(["--allow-untested-plex", *flags])
    print(out.getvalue())
    assert status == 0 and f"updated={updated}" in out.getvalue()
    actual = snapshot()
    assert actual == baseline, (baseline, actual)


baseline = snapshot()
time.sleep(2)
assert snapshot() == baseline, "Fixture still changing before application"
time.sleep(1)
check(0)
assert artist.titleSort == "Band, Test"
check(1, "--apply")
assert artist.titleSort == "Test Band" and any(
    f.name == "titleSort" and f.locked for f in artist.fields
)
check(0, "--apply")
(backup,) = (root / "backups").glob("*.json")
check(1, "--rollback", str(backup), "--apply")
assert artist.titleSort == "Band, Test" and not any(
    f.name == "titleSort" and f.locked for f in artist.fields
)
print("Live checks passed")
