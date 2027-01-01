import base64
from unittest.mock import patch

from rest_framework.test import APITestCase


class QRCodeEndpointTests(APITestCase):
    url = "/api/qr/generate/"

    def test_generate_qr_code_with_default_colors(self):
        response = self.client.post(
            self.url, {"text": "https://example.com"}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        encoded = response.json()["qr_code_base64"]
        image = base64.b64decode(encoded)
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_generate_qr_code_with_custom_colors(self):
        response = self.client.post(
            self.url,
            {"text": "hello", "fill_color": "#000000", "back_color": "white"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("qr_code_base64", response.json())

    def test_generate_qr_code_requires_text(self):
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("text", response.json())

    def test_generate_qr_code_validates_colors(self):
        response = self.client.post(
            self.url,
            {"text": "hello", "fill_color": "not-a-color", "back_color": "also-bad"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("fill_color", response.json())
        self.assertIn("back_color", response.json())

    def test_generate_qr_code_handles_generation_error(self):
        with patch("apps.qr.views.qrcode.QRCode") as qr_class:
            qr_class.side_effect = Exception("boom")
            with self.assertLogs("apps.qr.views.qrcode", level="ERROR"):
                response = self.client.post(self.url, {"text": "hello"}, format="json")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "An error occurred while generating QR code"},
        )

    def test_generate_qr_code_rejects_get(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)
