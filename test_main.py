import unittest
import os
import tempfile
import json
from unittest.mock import patch

import main
from googleapiclient.errors import HttpError


class VideoUrlTests(unittest.TestCase):
    def test_extracts_video_id_from_supported_urls(self):
        video_id = "aBcDeFgHiJ_"
        urls = [
            f"https://www.youtube.com/watch?v={video_id}",
            f"https://youtu.be/{video_id}",
            f"https://www.youtube.com/shorts/{video_id}"
        ]

        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(main.extract_video_id(url), video_id)

    def test_missing_url_has_configuration_guidance(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_path = os.path.join(directory, "video_url.txt")
            with self.assertRaisesRegex(FileNotFoundError, "video_url.txt"):
                main.load_video_url(missing_path)

    def test_missing_url_fails_before_authentication(self):
        with patch("main.load_video_url", side_effect=FileNotFoundError("Missing video_url.txt")), \
                patch("main.authenticate") as authenticate:
            with self.assertRaisesRegex(FileNotFoundError, "video_url.txt"):
                main.main()
            authenticate.assert_not_called()

    def test_loads_single_video_url_from_file(self):
        video_id = "aBcDeFgHiJ_"
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "video_url.txt")
            with open(path, "w", encoding="utf-8") as video_url_file:
                video_url_file.write(f"\n https://youtu.be/{video_id} \n")

            self.assertEqual(main.extract_video_id(main.load_video_url(path)), video_id)

    def test_rejects_multiple_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "video_url.txt")
            with open(path, "w", encoding="utf-8") as video_url_file:
                video_url_file.write(
                    "https://youtu.be/aBcDeFgHiJ_\nhttps://youtu.be/aBcDeFgHiJ_\n"
                )

            with self.assertRaisesRegex(ValueError, "exactly one"):
                main.load_video_url(path)


class YouTubeApiErrorTests(unittest.TestCase):
    def make_http_error(self, payload):
        return HttpError(
            resp=type("Response", (), {"status": 403, "reason": "Forbidden"})(),
            content=json.dumps(payload).encode("utf-8")
        )

    def test_detects_quota_exceeded_response(self):
        error = self.make_http_error({
            "error": {
                "errors": [{"reason": "quotaExceeded"}]
            }
        })

        self.assertTrue(main.is_quota_exceeded(error))

    def test_does_not_classify_other_api_errors_as_quota(self):
        error = self.make_http_error({
            "error": {
                "errors": [{"reason": "forbidden"}]
            }
        })

        self.assertFalse(main.is_quota_exceeded(error))


if __name__ == "__main__":
    unittest.main()
