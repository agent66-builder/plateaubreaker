import os, stat, sys, tempfile, time, unittest
sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])
import app


class TestSessionStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "sessions.json")
        self.old = os.environ.get("HEVY_SESSION_FILE")
        os.environ["HEVY_SESSION_FILE"] = self.path

    def tearDown(self):
        if self.old is None:
            os.environ.pop("HEVY_SESSION_FILE", None)
        else:
            os.environ["HEVY_SESSION_FILE"] = self.old

    def test_state_single_use_across_reloads(self):
        app.state_add("abc")
        self.assertTrue(app.state_consume("abc"))
        self.assertFalse(app.state_consume("abc"))  # replay rejected
        self.assertFalse(app.state_consume("nope"))
        self.assertFalse(app.state_consume(""))

    def test_session_roundtrip_and_mode_600(self):
        app.session_put("sid1", {"access_token": "tok", "username": "u"})
        got = app.session_get("sid1")
        self.assertEqual(got["access_token"], "tok")
        self.assertNotIn("_exp", got)
        self.assertIsNone(app.session_get("missing"))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_expired_entries_pruned(self):
        with app._locked_store() as data:
            data["states"]["old"] = time.time() - 1
            data["sessions"]["old"] = {"access_token": "x", "_exp": time.time() - 1}
        self.assertFalse(app.state_consume("old"))
        self.assertIsNone(app.session_get("old"))

    def test_corrupt_file_recovers(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        app.state_add("fresh")
        self.assertTrue(app.state_consume("fresh"))


if __name__ == "__main__":
    unittest.main()
