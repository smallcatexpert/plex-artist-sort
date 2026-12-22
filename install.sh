#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ -x .uv/bin/uv ]]; then
    export UV_PYTHON_INSTALL_DIR="$PWD/.uv/python" UV_CACHE_DIR="$PWD/.uv/cache"
    .uv/bin/uv python install --no-bin 3.12
    [[ -x .venv/bin/python ]] || .uv/bin/uv venv --managed-python --python 3.12 .venv
    .uv/bin/uv pip install --python .venv/bin/python -r requirements.txt
else
    python3 -c 'import sys; sys.exit("Python 3.10+ required") if sys.version_info < (3,10) else None'
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi
[[ -e .env ]] || cp .env.example .env
chmod 600 .env
echo "Review .env, then run .venv/bin/python plex_artist_sort.py --check-compatibility"
