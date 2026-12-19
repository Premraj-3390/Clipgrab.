import unittest
from unittest.mock import patch

import app


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    def test_pages(self):
        for path in ("/", "/formats", "/support", "/style.css", "/app.js", "/health",
                     "/fonts/instrument-regular.ttf", "/fonts/instrument-italic.ttf"):
            with self.client.get(path) as response:
                self.assertEqual(response.status_code, 200)

    def test_url_validation(self):
        self.assertTrue(app.valid_url("https://youtu.be/abc"))
        self.assertFalse(app.valid_url("https://youtube.com.example.org/watch?v=abc"))
        self.assertEqual(self.client.post("/api/info", json={"url": "bad"}).status_code, 400)

    @patch("app.yt_dlp.YoutubeDL")
    def test_quality_discovery(self, factory):
        factory.return_value.__enter__.return_value.extract_info.return_value = {
            "title": "Example", "duration": 65,
            "formats": [{"height": 2160, "vcodec": "vp9"}, {"height": 1080, "vcodec": "avc1"},
                        {"height": None, "vcodec": "none"}]
        }
        response = self.client.post("/api/info", json={"url": "https://youtu.be/abc"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["resolutions"], [2160, 1080])
        self.assertEqual(response.json["duration"], "1:05")

    def test_download_validation(self):
        for options in ({"kind": "bad"}, {"height": 9999}, {"abr": 999}, {"format": "bad"}):
            response = self.client.post("/api/download", json={"url": "https://youtu.be/abc", **options})
            self.assertEqual(response.status_code, 400)

    def test_selectors(self):
        self.assertEqual(app.video_selector("best", "mkv"), "bv+ba/b")
        self.assertIn("[height<=2160]", app.video_selector(2160, "mkv"))
        self.assertIn("[ext=mp4]", app.video_selector("best", "mp4"))

    @patch("app.threading.Thread")
    def test_job_creation(self, thread):
        with patch.object(app, "FFMPEG", "ffmpeg"):
            response = self.client.post("/api/download", json={"url": "https://youtu.be/abc"})
        self.assertEqual(response.status_code, 200)
        jid = response.json["id"]
        self.assertEqual(self.client.get("/api/progress/"+jid).json["status"], "starting")
        app.JOBS.pop(jid)
        app.SLOTS.release()
        thread.return_value.start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
