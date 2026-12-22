# Compatibility record

| Date (UTC) | Plex Media Server | PlexAPI | Environment | Result |
| --- | --- | --- | --- | --- |
| 2026-12-22 | Simulated responses including 1.43.6.11212-fa660d0cd | 4.18.3 | Linux, Python 3.10, 3.12 and 3.14 | 15 unit and mocked tests passed |
| 2026-12-22 | 1.43.6.11212-fa660d0cd | 4.18.3 | Isolated Linux x86-64, Python 3.12, unclaimed server | Live dry run, edit, lock, repeat apply and rollback passed |

The versions came from the public [Plex downloads feed](https://plex.tv/api/downloads/5.json) and [PlexAPI on PyPI](https://pypi.org/project/PlexAPI/). The implementation uses [PlexAPI's artist model](https://python-plexapi.readthedocs.io/en/latest/modules/audio.html), [sort editing mixin](https://github.com/pkkid/python-plexapi/blob/4.18.3/plexapi/mixins/edit.py) and section edit implementation. Plex omits some default values. A missing sort value falls back to the title and an absent lock entry denotes an unlocked field.

## Reproduce

Activate the installed virtual environment. Run `python -m unittest discover -s tests -v`. For the separate live test run `bash tests/live.sh` on Linux x86-64 with Docker, dpkg-deb, FFmpeg and pip. Only the test harness needs Docker. It downloads the public stable PMS Debian package, checks the vendor checksum, and supplies synthetic audio and a hardlink on a read-only mount. A disposable instance with networking disabled and no published ports receives a randomly generated fixture token. It uses no project .env or production server settings.

The test checks the SHA-256 digest, inode, link count, sample artist, album and track fields, playlist list and sort values across operations. It covers one synthetic artist. It cannot establish token enforcement on claimed servers, coverage of every metadata field, long-term refresh behavior or native platform compatibility. Initial import and server migrations can take time. The harness waits for startup and checks that the fixture has settled before testing.

## Ongoing verification

GitHub Actions runs pinned unit and mocked tests on pushes and pull requests. Monday at 05:27 UTC and on manual dispatch, it also installs the newest stable PlexAPI from PyPI and tests it with the current public PMS. Only the isolated fixture selects the candidate API version and permits an untested build. Check the Actions logs for both versions and the job summary for results. Failures create or comment on an open tracking issue. Enable Actions and Issues in the repository and allow issue writes.

Review the results before adding dated rows here and changing the verified constants or dependency pins. A monitoring run never promotes a version automatically. Dependabot checks pip and GitHub Actions weekly.
