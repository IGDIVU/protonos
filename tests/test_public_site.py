import unittest
from unittest.mock import patch

from app import app


class PublicSiteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_root_goes_to_public_home_when_logged_out(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/welcome", r.headers["Location"])

    def test_public_pages_open(self):
        for path in ["/welcome", "/features", "/pricing", "/faq", "/blog",
                     "/privacy", "/terms", "/demo",
                     "/blog/store-se-kitchen-stock-issue"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn(b"PortionOS", r.data, path)

    def test_unknown_blog_404(self):
        self.assertEqual(self.client.get("/blog/nahi-hai").status_code, 404)

    def test_sitemap_and_robots(self):
        self.assertIn(b"/features", self.client.get("/sitemap.xml").data)
        self.assertIn(b"Disallow: /master/",
                      self.client.get("/robots.txt").data)

    def test_demo_lead_saves(self):
        with patch("public_site._save_lead") as save:
            r = self.client.post("/demo", data={
                "name": "Test Owner", "phone": "9876543210",
                "business": "Test Restaurant", "city": "Surat",
                "message": "1 outlet"})
        self.assertEqual(r.status_code, 302)
        save.assert_called_once()

    def test_demo_lead_validation_and_honeypot(self):
        r = self.client.post("/demo", data={"name": "A", "phone": "123"})
        self.assertEqual(r.status_code, 400)
        with patch("public_site._save_lead") as save:
            r = self.client.post("/demo", data={
                "name": "Bot", "phone": "9876543210", "website": "spam"})
        self.assertEqual(r.status_code, 302)
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
