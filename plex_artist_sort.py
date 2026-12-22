"""Normalize only Plex music artist sort titles."""

import argparse
import fcntl
import inspect
import json
import logging
import os
import re
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests
from dotenv import dotenv_values
from plexapi.audio import Artist
from plexapi.server import PlexServer

ROOT = Path(__file__).resolve().parent
VERIFIED = "1.43.6.11212-fa660d0cd"
API = "4.18.3"


class Unsafe(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Unsafe(message)


def normalize(title, articles):
    words = title.split(maxsplit=1)
    if len(words) == 2 and words[0].casefold() in articles:
        return words[1]
    return title


class Guard(requests.Session):
    """Allow reads and exactly one pre-authorized PlexAPI edit at a time."""

    expected = None

    def send(self, request, **kwargs):
        url = urlsplit(request.url)
        require((url.scheme, url.netloc) == self.origin, "Unexpected destination")
        kwargs["allow_redirects"] = False
        if request.method != "GET":
            require(
                self.expected and request.method == "PUT" and not request.body,
                "Unexpected API operation",
            )
            path, params = self.expected
            self.expected = None
            require(
                url.path == path
                and parse_qs(url.query, keep_blank_values=True, strict_parsing=True)
                == params,
                "Unexpected edit parameters",
            )
        response = super().send(request, **kwargs)
        require(not response.is_redirect, "Use the final Plex URL directly")
        return response


def config():
    path = ROOT / ".env"
    require(
        not path.is_symlink() and path.is_file() and not path.stat().st_mode & 0o077,
        "Create a private .env with chmod 600",
    )
    cfg = dotenv_values(path, interpolate=False)
    for key in ("PLEX_TOKEN", "PLEX_URL", "PLEX_LIBRARIES"):
        require(cfg.get(key), f"Missing {key}")
    for key, default in (
        ("LOCK_SORT_FIELDS", "true"),
        ("ALLOW_UNTESTED_PLEX", "false"),
    ):
        value = cfg.get(key, default).lower()
        require(value in ("true", "false"), f"Invalid {key}")
        cfg[key] = value == "true"
    require(
        cfg.get("LOG_LEVEL", "INFO") in ("INFO", "WARNING", "ERROR"),
        "Invalid LOG_LEVEL",
    )
    return cfg


def connect(cfg):
    url = urlsplit(cfg["PLEX_URL"])
    require(
        url.scheme in ("http", "https")
        and url.hostname
        and url.username is None
        and url.path in ("", "/")
        and not url.query
        and not url.fragment,
        "Invalid Plex URL",
    )
    session = Guard()
    session.trust_env = False
    session.origin = url.scheme, url.netloc
    return PlexServer(
        cfg["PLEX_URL"].rstrip("/"), cfg["PLEX_TOKEN"], session=session, timeout=30
    )


def number(build):
    require(
        re.fullmatch(r"\d+\.\d+\.\d+\.\d+(-[a-zA-Z0-9]+)?", build),
        "Invalid server version",
    )
    return tuple(map(int, build.split("-")[0].split(".")))


def sections(server, cfg):
    names = [x.strip() for x in cfg["PLEX_LIBRARIES"].split(",")]
    available = server.library.sections()
    result = {}
    for name in names:
        matches = [s for s in available if s.title == name]
        require(name and len(matches) == 1, "Missing or ambiguous library")
        s = matches[0]
        require(
            s.type == "artist"
            and s.uuid
            and str(s.key).isdigit()
            and s.uuid not in result,
            "Expected unique music libraries",
        )
        result[s.uuid] = s
    return result


def read(server, section, key):
    require(type(key) is int and key > 0, "Invalid artist ID")
    artist = server.fetchItem(key)
    require(
        isinstance(artist, Artist)
        and artist.type == "artist"
        and artist.ratingKey == key
        and str(artist.librarySectionID) == str(section.key)
        and artist.title
        and artist.title.strip()
        and artist.guid
        and isinstance(artist.titleSort, str)
        and isinstance(artist.fields, list),
        "Unexpected artist metadata or library",
    )
    inspect.signature(artist.editSortTitle).bind("sort", locked=True)
    locks = [f for f in artist.fields if f.name == "titleSort"]
    require(
        len(locks) <= 1 and all(f._data.get("locked") in ("0", "1") for f in locks),
        "Unknown lock state",
    )
    return artist, {
        "id": key,
        "library": section.uuid,
        "section": section.key,
        "title": artist.title,
        "guid": artist.guid,
        "sort": artist.titleSort,
        "locked": bool(locks and locks[0].locked),
    }


def plan(server, libraries, cfg, rollback, counts):
    changes = []
    seen = set()
    articles = {
        a.strip().casefold() for a in cfg.get("IGNORE_ARTICLES", "A,An,The").split(",")
    }
    if rollback:
        data = json.loads(rollback.read_text())
        require(
            data["format"] == 1
            and data["server"] == server.machineIdentifier
            and isinstance(data["changes"], list)
            and data["changes"],
            "Wrong server or backup",
        )
        targets = (
            (libraries[row["library"]], row["id"], row) for row in data["changes"]
        )
    else:
        targets = ((s, a.ratingKey, None) for s in libraries.values() for a in s.all())
    for section, key, row in targets:
        require(key not in seen, "Duplicate artist")
        seen.add(key)
        _, old = read(server, section, key)
        counts["scanned"] += 1
        if row:
            require(
                isinstance(row["sort"], str)
                and type(row["locked"]) is bool
                and isinstance(row["new"], str)
                and type(row["new_locked"]) is bool,
                "Malformed recovery entry",
            )
            before = {k: row[k] for k in old}
            after = dict(before, sort=row["new"], locked=row["new_locked"])
            require(
                old in (before, after), "Rollback conflict or changed artist identity"
            )
            new, locked = row["sort"], row["locked"]
        else:
            new = normalize(old["title"], articles)
            locked = old["locked"] or cfg["LOCK_SORT_FIELDS"]
        if new == old["sort"] and (not row or locked == old["locked"]):
            counts["skipped"] += 1
            continue
        changes.append(dict(old, new=new, new_locked=locked))
        counts["proposed"] += 1
        if cfg.get("LOG_LEVEL", "INFO") == "INFO":
            print(
                f"Artist {key}  {old['sort']!r} -> {new!r}  locked={locked}".replace(
                    cfg["PLEX_TOKEN"], "[redacted]"
                )
            )
    return changes


def backup(server, changes):
    directory = ROOT / "backups"
    directory.mkdir(mode=0o700, exist_ok=True)
    require(
        not directory.is_symlink() and not directory.stat().st_mode & 0o077,
        "Use chmod 700 on backups",
    )
    path = directory / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ.json")
    with path.open("x") as file:
        json.dump(
            {"format": 1, "server": server.machineIdentifier, "changes": changes},
            file,
            indent=2,
        )
        file.flush()
        os.fsync(file.fileno())
    print("Recovery file", path, flush=True)


def write(server, section, change):
    artist, current = read(server, section, change["id"])
    require(
        all(change[k] == v for k, v in current.items()), "Artist changed during run"
    )
    value, lock = change["new"], change["new_locked"]
    server._session.expected = (
        f"/library/sections/{section.key}/all",
        {
            "type": ["8"],
            "id": [str(artist.ratingKey)],
            "titleSort.value": [value],
            "titleSort.locked": [str(int(lock))],
        },
    )
    artist.editSortTitle(value, locked=lock)
    _, actual = read(server, section, artist.ratingKey)
    require(
        actual == dict(current, sort=value, locked=lock),
        "Read-back verification failed",
    )


def run(args, counts):
    cfg = config()
    server = connect(cfg)
    build = server.version
    newer = number(build) > number(VERIFIED)
    counts["PMS"] = build
    if build != VERIFIED:
        print("WARNING", "Newer" if newer else "Untested", "Plex build", build)
        require(
            not args.apply or args.allow_untested_plex or cfg["ALLOW_UNTESTED_PLEX"],
            "Untested server requires --allow-untested-plex",
        )
    require(counts["PlexAPI"] == API, "Install the pinned PlexAPI version")
    identity = server.query("/identity")
    if identity.get("claimed") == "0":
        print(
            "WARNING unclaimed PMS may accept local requests without validating the token"
        )
    require(
        server.machineIdentifier
        and identity.get("machineIdentifier") == server.machineIdentifier
        and server.query("/:/prefs").tag == "MediaContainer",
        "Cannot verify server identity or administrator access",
    )
    require(
        callable(Artist.editSortTitle) and callable(Artist.editField),
        "Missing edit methods",
    )
    libraries = sections(server, cfg)
    changes = plan(server, libraries, cfg, args.rollback, counts)
    if changes and args.apply:
        backup(server, changes)
        for change in changes:
            write(server, libraries[change["library"]], change)
            counts["updated"] += 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--check-compatibility", action="store_true")
    parser.add_argument("--rollback", type=Path)
    parser.add_argument("--allow-untested-plex", action="store_true")
    args = parser.parse_args(argv)
    if args.rollback and args.check_compatibility:
        parser.error("Choose rollback or compatibility check")
    mode = "apply" if args.apply else "check" if args.check_compatibility else "dry-run"
    counts = {
        "mode": ("rollback-" if args.rollback else "") + mode,
        "PMS": "unknown",
        "PlexAPI": version("plexapi"),
        "scanned": 0,
        "proposed": 0,
        "updated": 0,
        "skipped": 0,
        "errors": 0,
    }
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    try:
        with (ROOT / ".run.lock").open("a") as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(args, counts)
    except BlockingIOError:
        counts["errors"] = 1
        print("Stopped because another run holds the lock")
    except Exception as error:  # noqa: BLE001
        counts["errors"] = 1
        # Transport errors can contain credentials or response bodies.
        print("Stopped", error if isinstance(error, Unsafe) else type(error).__name__)
    print(" ".join(f"{k}={v}" for k, v in counts.items()))
    return counts["errors"]


if __name__ == "__main__":
    raise SystemExit(main())
