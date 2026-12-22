#!/bin/bash
set -eu
cd /mnt/user/appdata/plex-artist-sort
exec .venv/bin/python plex_artist_sort.py --dry-run
