import locale
import sys
import unittest
from unittest import mock

from botmonitor.source import _runner

# The Orca CLI prints UTF-8. On a Traditional Chinese Windows the locale
# encoding is cp950, which used to garble or reject this output.
TITLE = "消消樂變好玩"
FAKE_ORCA = (
    "import json, sys; "
    "sys.stdout.buffer.write(json.dumps({'result': {'bots': [{'name': %r}]}}, ensure_ascii=False).encode('utf-8'))"
    % TITLE
)


class OrcaOutputEncodingTests(unittest.TestCase):
    def test_utf8_output_decodes_under_cp950_locale(self):
        with mock.patch.object(locale, "getencoding", return_value="cp950", create=True), \
                mock.patch.object(locale, "getpreferredencoding", return_value="cp950"):
            run = _runner(sys.executable)
            result = run("-c", FAKE_ORCA)
        self.assertEqual(result["bots"][0]["name"], TITLE)


if __name__ == "__main__":
    unittest.main()
