import unittest

from scripts.privacy_check import mask, scan_text

AT = "@"
SLASH = "/"


class PrivacyCheckTests(unittest.TestCase):
    def kinds(self, text, deny=()):
        return [k for _, k, _ in scan_text(text, deny)]

    def test_clean_text_passes(self):
        self.assertEqual(self.kinds("Refactor auth middleware for Atlas.\nRuns every 10 minutes."), [])

    def test_detects_builtin_patterns(self):
        self.assertIn("email", self.kinds("contact: someone" + AT + "example.org"))
        self.assertIn("home path", self.kinds("cd " + SLASH + "home" + SLASH + "alice/code"))
        self.assertIn("home path", self.kinds("open " + SLASH + "Users" + SLASH + "bob/x"))
        self.assertIn("uuid", self.kinds("id " + "1b4e28ba-2fa1" + "-11d2-883f-0016d3cca427"))
        self.assertIn("token", self.kinds("key = gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"))
        self.assertIn("token-like", self.kinds("x=" + "Ab3" * 12))
        self.assertIn("orca id", self.kinds("ref " + "ctx" + "_0123456789ab"))

    def test_denylist_is_case_sensitive_substring(self):
        self.assertEqual(self.kinds("Project Bluebird ships", ["Bluebird"]), ["denylist"])
        self.assertEqual(self.kinds("bluebird", ["Bluebird"]), [])

    def test_report_is_masked(self):
        found = scan_text("mail someone" + AT + "example.org")
        self.assertNotIn("someone", found[0][2])
        self.assertEqual(mask("abcdefgh"), "ab****gh")


if __name__ == "__main__":
    unittest.main()
