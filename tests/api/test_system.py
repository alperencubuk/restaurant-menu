from django.http import JsonResponse
from django.test import RequestFactory
from rest_framework.test import APITestCase

from config.handlers import handler404, handler500


class SystemEndpointsTests(APITestCase):
    def test_health_endpoint(self):
        response = self.client.get("/api/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"health": True})

    def test_schema_endpoint(self):
        response = self.client.get("/api/schema/")

        self.assertEqual(response.status_code, 200)

    def test_docs_endpoint(self):
        response = self.client.get("/api/docs/")

        self.assertEqual(response.status_code, 200)

    def test_not_found_handler(self):
        request = RequestFactory().get("/missing/")
        response = handler404(request)

        self.assertIsInstance(response, JsonResponse)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.content, b'{"detail": "Not Found"}')

    def test_server_error_handler(self):
        request = RequestFactory().get("/error/")
        response = handler500(request)

        self.assertIsInstance(response, JsonResponse)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.content, b'{"detail": "Internal Server Error"}')
