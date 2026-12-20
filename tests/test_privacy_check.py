import os
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import privacy_check
from scripts.privacy_check import mask, scan_commit_message, scan_text

AT = "@"
SLASH = "/"
NOREPLY = "12345678+someone" + AT + "users.noreply.github.com"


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


class CommitMessageTests(unittest.TestCase):
    def kinds(self, text, deny=()):
        return [k for _, k, _ in scan_commit_message(text, deny)]

    def test_noreply_email_in_trailer_passes(self):
        for key in ("Co-authored-by", "Signed-off-by", "co-authored-by"):
            msg = "Add a thing (#2)\n\nBody text.\n\n" + key + ": Some One <" + NOREPLY + ">\n"
            self.assertEqual(self.kinds(msg), [], key)

    def test_noreply_email_in_body_still_fails(self):
        self.assertIn("email", self.kinds("Add a thing\n\nPing " + NOREPLY + " about it.\n"))
        # A trailer-shaped line that is not in the final paragraph is body text.
        msg = "Add a thing\n\nCo-authored-by: Some One <" + NOREPLY + ">\n\nMore body.\n"
        self.assertIn("email", self.kinds(msg))
        # Neither is a trailer key on the subject line.
        self.assertIn("email", self.kinds("Co-authored-by: Some One <" + NOREPLY + ">"))
        # A different key is not a trailer we allow.
        self.assertIn("email", self.kinds("Add\n\nReviewed-by: Some One <" + NOREPLY + ">\n"))

    def test_trailer_with_normal_email_still_fails(self):
        msg = "Add a thing\n\nCo-authored-by: Some One <someone" + AT + "example.org>\n"
        self.assertIn("email", self.kinds(msg))
        msg = "Add a thing\n\nSigned-off-by: Some One <someone" + AT + "users.noreply.github.com.evil.org>\n"
        self.assertIn("email", self.kinds(msg))

    def test_trailer_cannot_smuggle_a_second_email(self):
        msg = "Add\n\nCo-authored-by: x" + AT + "example.org <" + NOREPLY + ">\n"
        self.assertIn("email", self.kinds(msg))
        msg = "Add\n\nCo-authored-by: Some One <" + NOREPLY + "> other" + AT + "example.org\n"
        self.assertIn("email", self.kinds(msg))

    def test_noreply_email_in_file_content_still_fails(self):
        self.assertIn("email", [k for _, k, _ in scan_text("Co-authored-by: A <" + NOREPLY + ">")])

    def test_hex_id_in_ordinary_message_still_fails(self):
        sha = "0123456789abcdef" * 2 + "01234567"
        self.assertEqual(len(sha), 40)
        self.assertIn("hex id", self.kinds("Revert " + sha))
        self.assertIn("hex id", self.kinds("Merge " + sha + " into " + sha[::-1]))

    def test_hex_id_in_trailer_line_still_fails(self):
        sha = "0123456789abcdef" * 2 + "01234567"
        msg = "Add\n\nCo-authored-by: " + sha + " <" + NOREPLY + ">\n"
        self.assertIn("hex id", self.kinds(msg))

    # --- review follow-ups: the exemption covers only the real noreply shape ---

    def trailer(self, local, name="Some One"):
        return "Add a thing\n\nCo-authored-by: " + name + " <" + local + AT + "users.noreply.github.com>\n"

    def test_real_noreply_shapes_pass(self):
        for local in ("EndeavorYen", "12514545+EndeavorYen", "a", "a-b-c", "1" * 20 + "+" + "x" * 39):
            self.assertEqual(self.kinds(self.trailer(local)), [], local)

    def test_payload_as_noreply_local_part_still_fails(self):
        sha = "0123456789abcdef" * 2 + "01234567"
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        uuid = "1b4e28ba-2fa1" + "-11d2-883f-0016d3cca427"
        orca_id = "ctx" + "_0123456789ab"
        self.assertIn("hex id", self.kinds(self.trailer(sha)))
        self.assertIn("email", self.kinds(self.trailer(sha)))
        self.assertIn("email", self.kinds(self.trailer(token)))
        self.assertIn("token", self.kinds(self.trailer(token)))
        # A UUID is a syntactically valid username, so the uuid rule must catch it.
        self.assertIn("uuid", self.kinds(self.trailer(uuid)))
        self.assertIn("email", self.kinds(self.trailer(orca_id)))
        self.assertIn("orca id", self.kinds(self.trailer(orca_id)))
        self.assertIn("denylist", self.kinds(self.trailer("Bluebird"), ["Bluebird"]))
        self.assertIn("denylist", self.kinds(self.trailer("someone", name="Bluebird"), ["Bluebird"]))

    def test_malformed_noreply_local_parts_fail(self):
        for local in ("-leading", "x" * 40, "a_b", "a.b", "+x", "12+", "1+2+x", "a b"):
            self.assertIn("email", self.kinds(self.trailer(local)), local)

    def test_unicode_lookalike_in_domain_is_not_a_trailer(self):
        # The email rule itself does not see a non-ASCII domain, so the guarantee lives
        # in the trailer pattern: it must not match case-folded lookalikes.
        ok = "Co-authored-by: Some One <someone" + AT + "users.noreply.github.com>"
        self.assertIsNotNone(privacy_check._TRAILER.match(ok))
        for bad in (ok.replace("users", "u\u017fers"),          # long s folds to "s"
                    ok.replace("<s", "<\u212a"),                # Kelvin sign folds to "k"
                    ok.replace("github", "g\u0131thub")):       # dotless i is not "i" but check anyway
            self.assertIsNone(privacy_check._TRAILER.match(bad), bad)

    def test_trailer_key_stays_case_insensitive(self):
        msg = "Add\n\nCO-AUTHORED-BY: Some One <someone" + AT + "USERS.NOREPLY.GITHUB.COM>\n"
        self.assertEqual(self.kinds(msg), [])

    def test_trailer_without_blank_line_after_subject_fails(self):
        msg = "Add a thing\nCo-authored-by: Some One <" + NOREPLY + ">\n"
        self.assertIn("email", self.kinds(msg))
        # Prose in the same final paragraph makes it body text, not a trailer block.
        msg = "Add a thing\n\nBody line\nCo-authored-by: Some One <" + NOREPLY + ">\n"
        self.assertIn("email", self.kinds(msg))

    def test_trailing_blank_lines_are_ignored(self):
        msg = "Add a thing\n\nCo-authored-by: Some One <" + NOREPLY + ">\n\n\n"
        self.assertEqual(self.kinds(msg), [])
        msg = "Add a thing\n\nCo-authored-by: Some One <" + NOREPLY + ">\n  \n\t\n"
        self.assertEqual(self.kinds(msg), [])


class EndToEndTests(unittest.TestCase):
    """Run main() against a throwaway repo (temp dir only)."""

    def run_main(self, files, message, extra_args=("--commits",), deny=None):
        with tempfile.TemporaryDirectory() as tmp:
            def git(*a):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t" + AT + "localhost",
                                "-c", "commit.gpgsign=false", *a], cwd=tmp, check=True,
                               capture_output=True)
            git("init", "-q")
            for name, text in files.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            git("add", "-A")
            git("commit", "-q", "-m", message)
            deny_path = os.path.join(tmp, "none")
            if deny:
                deny_path = os.path.join(tmp, "denylist.txt")
                with open(deny_path, "w", encoding="utf-8") as fh:
                    fh.write(deny + "\n")
            with mock.patch.object(privacy_check, "ROOT", tmp), \
                    mock.patch("sys.stdout"):
                return privacy_check.main(["--denylist", deny_path, *extra_args])

    def test_trailer_with_noreply_passes(self):
        msg = "Add file (#1)\n\nCo-authored-by: Some One <" + NOREPLY + ">\n"
        self.assertEqual(self.run_main({"a.txt": "hello\n"}, msg), 0)

    def test_noreply_email_in_tracked_file_fails(self):
        msg = "Add file (#1)\n\nCo-authored-by: Some One <" + NOREPLY + ">\n"
        self.assertEqual(self.run_main({"a.txt": "by " + NOREPLY + "\n"}, msg), 1)

    def test_noreply_email_in_commit_body_fails(self):
        self.assertEqual(self.run_main({"a.txt": "hello\n"}, "Add\n\nthanks " + NOREPLY + "\n"), 1)

    def test_payload_in_noreply_trailer_fails_end_to_end(self):
        sha = "0123456789abcdef" * 2 + "01234567"
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        uuid = "1b4e28ba-2fa1" + "-11d2-883f-0016d3cca427"
        for payload in (sha, token, uuid, "ctx" + "_0123456789ab"):
            msg = "Add file\n\nCo-authored-by: Some One <" + payload + AT + "users.noreply.github.com>\n"
            self.assertEqual(self.run_main({"a.txt": "hello\n"}, msg), 1, payload)
        msg = "Add file\n\nCo-authored-by: Some One <Bluebird" + AT + "users.noreply.github.com>\n"
        self.assertEqual(self.run_main({"a.txt": "hello\n"}, msg, deny="Bluebird"), 1)
        self.assertEqual(self.run_main({"a.txt": "hello\n"}, msg), 0)


if __name__ == "__main__":
    unittest.main()
