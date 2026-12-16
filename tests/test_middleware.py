import json
import unittest

from ai_watermark.image_labeler import create_minimal_png
from ai_watermark.middleware import (
    MiddlewareConfig,
    ProvenanceWSGIMiddleware,
    label_http_payload,
    verify_http_response,
)


class TestMiddleware(unittest.TestCase):
    def test_http_payload_labeling_and_verification(self) -> None:
        cfg = MiddlewareConfig(
            model_name="gemini-2.5-pro",
            provider="google",
            language="id",
            secret="mw-secret",
        )
        body, headers, manifest = label_http_payload(
            json.dumps({"answer": "Halo Komdigi"}),
            "application/json; charset=utf-8",
            cfg,
        )
        self.assertEqual(headers["X-AI-Generated"], "true")
        self.assertEqual(headers["X-AI-Disclosure-Standard"], "Komdigi-AI-Label-v1")
        self.assertEqual(headers["X-AI-Provenance-Id"], manifest.provenance_id)

        res = verify_http_response(body, "application/json", headers, secret="mw-secret")
        self.assertTrue(res.valid)

        bad_headers = dict(headers)
        bad_headers["X-AI-Provenance-Id"] = "forged-id"
        mismatch = verify_http_response(body, "application/json", bad_headers, secret="mw-secret")
        self.assertFalse(mismatch.valid)

    def test_wsgi_middleware_labels_ai_png_and_skips_human_responses(self) -> None:
        png = create_minimal_png(6, 6)

        def app(environ, start_response):
            path = environ.get("PATH_INFO", "/")
            if path == "/ai-image":
                start_response("200 OK", [("Content-Type", "image/png")])
                return [png]
            if path == "/human":
                start_response(
                    "200 OK",
                    [("Content-Type", "text/plain"), ("X-AI-Generated", "false")],
                )
                return [b"Ditulis manusia sepenuhnya."]
            start_response("404 Not Found", [("Content-Type", "text/plain")])
            return [b"Not found"]

        cfg = MiddlewareConfig(model_name="imagen-3", provider="google", secret="wsgi-secret")
        wrapped = ProvenanceWSGIMiddleware(app, cfg)

        captured_headers: list[tuple[str, str]] = []
        captured_status: list[str] = []

        def start_resp(status, headers, exc_info=None):
            captured_status.append(status)
            captured_headers[:] = headers

        # 1. AI image route gets labeled
        out_png = b"".join(wrapped({"PATH_INFO": "/ai-image"}, start_resp))
        hdr_dict = dict(captured_headers)
        self.assertEqual(captured_status[-1], "200 OK")
        self.assertEqual(hdr_dict["X-AI-Generated"], "true")
        self.assertEqual(int(hdr_dict["Content-Length"]), len(out_png))
        self.assertTrue(verify_http_response(out_png, "image/png", hdr_dict, secret="wsgi-secret").valid)

        # 2. Explicitly human route is passed through untouched
        out_human = b"".join(wrapped({"PATH_INFO": "/human"}, start_resp))
        self.assertEqual(out_human, b"Ditulis manusia sepenuhnya.")

        # 3. Non-2xx route is passed through untouched
        out_404 = b"".join(wrapped({"PATH_INFO": "/missing"}, start_resp))
        self.assertEqual(out_404, b"Not found")


if __name__ == "__main__":
    unittest.main()
