# plex-artist-sort

A standalone Python utility for Plex music libraries. It uses the displayed artist name for sorting and removes one leading article, case-insensitively. It preserves the spelling of the rest of the name.

| Display | Sort |
| --- | --- |
| Tim McGraw | Tim McGraw |
| Johnny Cash | Johnny Cash |
| The Beatles | Beatles |
| The Rolling Stones | Rolling Stones |
| A Tribe Called Quest | Tribe Called Quest |
| AC/DC | AC/DC |

**Start with a dry run.** Custom sort names, including previously locked ones, are eligible for correction. Already correct artists are skipped even if unlocked. A corrected field is locked by default.

The only allowed write is a PlexAPI artist edit for `titleSort.value` and `titleSort.locked`. The program checks the outgoing request, then reads the result back. It never opens the Plex database or media, changes tags or hardlinks, or requests library scans, refreshes or rebuilds. It has no album, track, playlist, artwork, rating or playback edits. Plex can update its own bookkeeping timestamps.

## Install on Unraid 7.x

Use the local terminal and a private appdata directory on an executable filesystem with symlink and file-lock support. Keep the directory off public shares. Unraid recreates its root filesystem on boot. These steps put the interpreter, tools, environment, configuration and recovery files on persistent storage. They require neither a system Python package nor a boot-time installer.

1. Download the repository ZIP. Extract its contents under `/mnt/user/appdata/plex-artist-sort` so `install.sh` sits directly in that directory. Alternatively, clone the public repository there with Git.
2. Install [Astral uv](https://docs.astral.sh/uv/getting-started/installation/) locally. Review the installer before running it, especially as root.

```bash
cd /mnt/user/appdata/plex-artist-sort
chmod 700 .
mkdir -p .uv/bin
curl -fsSL https://astral.sh/uv/install.sh -o .uv/install.sh
less .uv/install.sh
UV_UNMANAGED_INSTALL="$PWD/.uv/bin" sh .uv/install.sh
bash install.sh
```

The installer uses [uv's managed Python](https://docs.astral.sh/uv/reference/environment/) 3.12 under `.uv/python` and creates `.venv`. Run it only during setup and updates. After reboot, check `.venv/bin/python --version` with the array mounted. See [Unraid release notes](https://docs.unraid.net/unraid-os/release-notes/7.4.0/) and [plugin guidance](https://docs.unraid.net/unraid-os/using-unraid-to/customize-your-experience/plugins/). Tested on Linux with the same persistent directory layout. Native Unraid validation is pending.

## Install on Linux or macOS

Use Python 3.10 or newer with venv and pip. On Debian or Ubuntu install `python3 python3-venv python3-pip` through apt. On macOS use a current [python.org installer](https://www.python.org/downloads/macos/) or `brew install python`. In your private checkout run `bash install.sh`. Without a local uv installation this uses `python3 -m venv`. Dependencies stay in the project environment.

## Configure and run

Edit the generated `.env` beside the script. Keep mode 600 and use an account with Plex library management access. Obtain your [Plex token](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/) privately. Never put it on the command line or in a support report. Only use HTTP over trusted loopback. For remote servers use the direct HTTPS URL with a valid certificate, no path, credentials, query or redirect.

| Setting | Meaning |
| --- | --- |
| PLEX_URL | Defaults in the template to http://127.0.0.1:32400 |
| PLEX_TOKEN | Required, blank in the template |
| PLEX_LIBRARIES | Exact, unique music library names separated by commas, e.g. Music,Jazz |
| IGNORE_ARTICLES | A,An,The by default. Leave empty to keep articles. Use single words. |
| LOCK_SORT_FIELDS | true by default. false preserves existing locks without adding new ones. |
| LOG_LEVEL | INFO prints proposed names. WARNING or ERROR suppress individual names. Safety messages and summaries always appear. |
| ALLOW_UNTESTED_PLEX | false by default. Prefer a one-time CLI override. |

```bash
chmod 600 .env
source .venv/bin/activate
python plex_artist_sort.py --check-compatibility
python plex_artist_sort.py --dry-run
python plex_artist_sort.py --apply
```

No arguments also means dry-run. The compatibility check performs a read-only preflight for the entire selection, including server identity, access to admin preferences and music sections, the installed PlexAPI version, artist metadata and editing methods. A full detail request per artist can take time. Access checks cannot prove write permission without making a change. An unclaimed or IP-trusted server may accept requests independently of the supplied token.

A different server build triggers a warning. Writes, including rollback, require `--allow-untested-plex` alongside `--apply` or an explicit configuration override. This only relaxes the server version check. A PlexAPI mismatch or failed preflight stops the run. See [compatibility results](COMPATIBILITY.md).

## Recovery

Before the first write of each nonempty batch the utility saves a private UTC timestamped JSON file in `backups/`. Keep a protected copy. Use only your own unmodified backups. Replace the example path with the one printed by the run.

```bash
python plex_artist_sort.py --rollback backups/20261222T010000.000000Z.json
python plex_artist_sort.py --rollback backups/20261222T010000.000000Z.json --apply
```

The first command previews recovery. The second restores prior effective sort names and lock states and saves a fresh recovery file. Plex may omit a sort name identical to the title. PlexAPI reports the display name in that case. The program checks server ID, configured library UUID and section ID, artist ID, GUID, display name and expected state. Restored entries are skipped. Conflicting edits stop preflight. Keep the original libraries configured.

Writes are sequential. A failed read-back, timeout or interruption can leave a partial batch. Inspect the summary and preview rollback before retrying. Avoid concurrent manual edits. A nonblocking advisory lock prevents overlapping runs of this checkout. Success exits 0, runtime failure 1, and invalid CLI usage 2.

## Schedule, update and remove

In Unraid **Apps**, install **User Scripts** through Community Applications. In **Settings → User Scripts**, add a script, paste [the launcher](unraid-user-script.sh), save and run it manually. Review its log. Change `--dry-run` to `--apply` when ready, then choose a schedule such as custom `15 3 * * 0` for Sundays at 03:15 server time. Run only with the array started and Plex available. The launcher never installs packages.

Disable scheduling before maintenance. Preserve `.env` and `backups/`. Update with `git pull --ff-only` or overlay a trusted release, run `bash install.sh`, and repeat compatibility and dry-run checks. To uninstall, disable and delete the User Scripts entry, optionally roll back changes, archive recovery files securely, then remove only this project's directory. Removing the utility leaves Plex metadata in its current state.

## Development

Run `python -m unittest discover -s tests -v` in the virtual environment. See [COMPATIBILITY.md](COMPATIBILITY.md) for the isolated integration test and the weekly release checks. Versions follow Semantic Versioning. Licensed under MIT.
