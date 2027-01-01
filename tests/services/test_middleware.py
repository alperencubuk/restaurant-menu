import json
import logging

from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from django.test import RequestFactory, TestCase, override_settings

from config.middlewares import RequestLogMiddleware


class RequestLogMiddlewareTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def make_request(self, path="/api/test/", method="get", **kwargs):
        request = getattr(self.factory, method)(path, **kwargs)
        request.user = AnonymousUser()
        return request

    def test_logs_request_and_response_and_masks_password(self):
        request = self.make_request(
            method="post",
            data=json.dumps({"username": "u", "password": "secret"}),
            content_type="application/json",
        )
        middleware = RequestLogMiddleware(lambda req: JsonResponse({"ok": True}))

        with (
            override_settings(REQUEST_LOGGING_ENABLED=True),
            self.assertLogs("config.middlewares", level="INFO") as logs,
        ):
            response = middleware(request)

        self.assertEqual(response.status_code, 200)
        output = logs.output[0]
        payload = json.loads(output[output.index("{") :])
        self.assertEqual(payload["method"], "POST")
        self.assertEqual(payload["path"], "/api/test/")
        self.assertEqual(payload["status_code"], 200)
        self.assertEqual(payload["request_body"]["password"], "******")
        self.assertEqual(payload["request_body"]["username"], "u")
        self.assertEqual(payload["response_body"], {"ok": True})
        self.assertEqual(payload["user"], "AnonymousUser")
        self.assertEqual(payload["ip"], "127.0.0.1")
        self.assertTrue(payload["run_time"].endswith("seconds"))
        self.assertIn("request_id", payload)

    def test_does_not_log_when_disabled(self):
        request = self.make_request()
        middleware = RequestLogMiddleware(lambda req: JsonResponse({"ok": True}))

        with (
            override_settings(REQUEST_LOGGING_ENABLED=False),
            self.assertNoLogs("config.middlewares", level="INFO"),
        ):
            response = middleware(request)

        self.assertEqual(response.status_code, 200)

    def test_does_not_log_excluded_path(self):
        request = self.make_request(path="/api/docs/")
        middleware = RequestLogMiddleware(lambda req: JsonResponse({"ok": True}))

        with (
            override_settings(
                REQUEST_LOGGING_ENABLED=True,
                REQUEST_LOGGING_INCLUDE_PATHS=("/api",),
                REQUEST_LOGGING_EXCLUDE_PATHS=("/api/docs",),
            ),
            self.assertNoLogs("config.middlewares", level="INFO"),
        ):
            middleware(request)

    def test_does_not_log_non_included_path(self):
        request = self.make_request(path="/other/")
        middleware = RequestLogMiddleware(lambda req: JsonResponse({"ok": True}))

        with (
            override_settings(
                REQUEST_LOGGING_ENABLED=True,
                REQUEST_LOGGING_INCLUDE_PATHS=("/api",),
            ),
            self.assertNoLogs("config.middlewares", level="INFO"),
        ):
            middleware(request)

    def test_log_levels(self):
        self.assertEqual(RequestLogMiddleware._get_log_level(500), logging.ERROR)
        self.assertEqual(RequestLogMiddleware._get_log_level(400), logging.WARNING)
        self.assertEqual(RequestLogMiddleware._get_log_level(200), logging.INFO)

    def test_client_ip(self):
        request = self.make_request()
        request.META["HTTP_X_FORWARDED_FOR"] = "1.2.3.4, 5.6.7.8"
        self.assertEqual(RequestLogMiddleware._get_client_ip(request), "1.2.3.4")

        request = self.make_request()
        request.META["REMOTE_ADDR"] = "9.8.7.6"
        self.assertEqual(RequestLogMiddleware._get_client_ip(request), "9.8.7.6")

    def test_convert_json(self):
        self.assertEqual(
            RequestLogMiddleware._convert_json('{"password": "secret", "a": 1}'),
            {"password": "******", "a": 1},
        )
        self.assertEqual(RequestLogMiddleware._convert_json('{"a": 1}'), {"a": 1})
        self.assertEqual(RequestLogMiddleware._convert_json("plain text"), "plain text")
