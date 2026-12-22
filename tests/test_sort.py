import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import requests

import plex_artist_sort as app


class Sorting(unittest.TestCase):
    def test_examples(self):
        for name, expected in [
            ("Tim McGraw", "Tim McGraw"),
            ("Johnny Cash", "Johnny Cash"),
            ("The Beatles", "Beatles"),
            ("The Rolling Stones", "Rolling Stones"),
            ("A Tribe Called Quest", "Tribe Called Quest"),
            ("AC/DC", "AC/DC"),
            ("aN Étoile & Ø!", "Étoile & Ø!"),
            ("A-ha", "A-ha"),
            ("The", "The"),
            ("The The", "The"),
            ("Thelonious Monk", "Thelonious Monk"),
        ]:
            self.assertEqual(app.normalize(name, {"a", "an", "the"}), expected)

    def test_custom(self):
        self.assertEqual(
            app.normalize("Les Négresses Vertes", {"les"}), "Négresses Vertes"
        )
        self.assertEqual(app.normalize("The Cure", set()), "The Cure")

    def test_guard(self):
        guard = app.Guard()
        guard.origin = ("http", "localhost")
        for method, url in [
            ("GET", "http://other/"),
            ("DELETE", "http://localhost/"),
            ("PUT", "http://localhost/edit?title.value=oops"),
        ]:
            guard.expected = ("/edit", {"titleSort.value": ["fine"]})
            with self.assertRaises(app.Unsafe):
                guard.send(requests.Request(method, url).prepare())


def artist(key=5, section=1):
    a = Mock(spec=app.Artist)
    a.type, a.ratingKey, a.librarySectionID = "artist", key, section
    a.title, a.guid, a.titleSort, a.fields = (
        "Johnny Cash",
        "local://5",
        "Cash, Johnny",
        [],
    )

    def edit(value, locked=True):
        a.titleSort = value
        a.fields = (
            [NS(name="titleSort", locked=True, _data={"locked": "1"})] if locked else []
        )

    a.editSortTitle = Mock(side_effect=edit)
    return a


class Integration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = self.root / ".env"
        self.env.write_text(
            "PLEX_URL=http://localhost\nPLEX_TOKEN=synthetic\nPLEX_LIBRARIES=Music\n"
        )
        self.env.chmod(0o600)
        self.a = artist()
        self.s = NS(
            type="artist", title="Music", uuid="uuid", key=1, all=lambda: [self.a]
        )
        self.server = Mock(version=app.VERIFIED, machineIdentifier="machine")
        self.server.query.side_effect = lambda k: (
            {"machineIdentifier": "machine"}
            if k == "/identity"
            else NS(tag="MediaContainer")
        )
        self.server.library.sections.return_value = [self.s]
        self.server.fetchItem.return_value = self.a
        for p in (
            patch.object(app, "ROOT", self.root),
            patch.object(app, "connect", return_value=self.server),
        ):
            p.start()
            self.addCleanup(p.stop)

    def cli(self, *args, status=0):
        out = io.StringIO()
        with redirect_stdout(out):
            result = app.main(args)
        self.assertNotIn("synthetic", out.getvalue())
        self.assertEqual(result, status, out.getvalue())
        return out.getvalue()

    def apply(self):
        self.cli("--apply")
        return next((self.root / "backups").glob("*.json"))

    def test_read_modes(self):
        for flags in ([], ["--dry-run"], ["--check-compatibility"]):
            self.assertIn("proposed=1", self.cli(*flags))
        self.a.editSortTitle.assert_not_called()
        self.assertFalse((self.root / "backups").exists())

    def test_recovery(self):
        path = self.apply()
        self.a.editSortTitle.assert_called_once_with("Johnny Cash", locked=True)
        self.assertFalse(json.loads(path.read_text())["changes"][0]["locked"])
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertIn("skipped=1", self.cli("--apply"))
        self.cli("--rollback", str(path))
        self.assertEqual(self.a.titleSort, "Johnny Cash")
        self.cli("--rollback", str(path), "--apply")
        self.assertEqual(self.a.titleSort, "Cash, Johnny")
        self.assertFalse(self.a.fields)
        self.assertIn("updated=0", self.cli("--rollback", str(path), "--apply"))

    def test_wrong_destination_and_drift(self):
        path = self.apply()
        for obj, attr in [
            (self.server, "machineIdentifier"),
            (self.s, "uuid"),
            (self.a, "titleSort"),
            (self.a, "guid"),
        ]:
            with patch.object(obj, attr, "different"):
                self.cli("--rollback", str(path), "--apply", status=1)
        self.a.editSortTitle.assert_called_once()

    def test_version_gate(self):
        self.server.version = "1.99.0.1-abc"
        self.assertIn("Newer", self.cli("--apply", status=1))
        self.a.editSortTitle.assert_not_called()
        self.cli("--apply", "--allow-untested-plex")
        self.a.editSortTitle.assert_called_once()

    def test_fail_closed(self):
        for obj, attr, value in [
            (self.s, "type", "movie"),
            (self.a, "titleSort", None),
            (self.a, "librarySectionID", 2),
            (self.a, "fields", None),
            (app, "API", "invalid"),
        ]:
            with patch.object(obj, attr, value):
                self.cli("--apply", "--allow-untested-plex", status=1)
        self.a.editSortTitle.assert_not_called()

    def test_multiple_libraries_preflight(self):
        with self.env.open("a") as f:
            f.write("PLEX_LIBRARIES=Music,Jazz\n")
        other = artist(6, 2)
        self.server.fetchItem.side_effect = {5: self.a, 6: other}.__getitem__
        self.server.library.sections.return_value.append(
            NS(type="artist", title="Jazz", uuid="second", key=2, all=lambda: [other])
        )
        with patch.object(other, "title", None):
            self.cli("--apply", status=1)
        self.a.editSortTitle.assert_not_called()
        self.assertIn("updated=2", self.cli("--apply"))

    def test_auth_error(self):
        self.server.query.side_effect = ValueError("synthetic")
        self.cli("--apply", status=1)
        self.a.editSortTitle.assert_not_called()

    def test_private_config(self):
        self.env.chmod(0o644)
        self.cli("--apply", status=1)
        self.a.editSortTitle.assert_not_called()

    def test_backup_failure(self):
        with patch.object(app, "backup", side_effect=OSError):
            self.cli("--apply", status=1)
        self.a.editSortTitle.assert_not_called()

    def test_lock(self):
        with (self.root / ".run.lock").open("a") as f:
            app.fcntl.flock(f, app.fcntl.LOCK_EX)
            self.cli("--apply", status=1)
        self.a.editSortTitle.assert_not_called()

    def test_failed_readback(self):
        self.a.editSortTitle.side_effect = None
        self.cli("--apply", status=1)

    def test_no_lock(self):
        with self.env.open("a") as f:
            f.write("LOCK_SORT_FIELDS=false\n")
        self.cli("--apply")
        self.a.editSortTitle.assert_called_once_with("Johnny Cash", locked=False)
