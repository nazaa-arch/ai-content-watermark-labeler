import json
import unittest

from ai_watermark.models import ContentType, DisclosureMode
from ai_watermark.text_labeler import (
    decode_zero_width_watermark,
    encode_zero_width_watermark,
    label_text,
    strip_labels_from_text,
    strip_zero_width_watermark,
    verify_text,
)


class TestTextLabeler(unittest.TestCase):
    def test_zero_width_watermark_round_trip(self) -> None:
        zw = encode_zero_width_watermark("prov-123", "abcdef0123456789")
        text = f"Halo dunia{zw}"
        decoded = decode_zero_width_watermark(text)
        self.assertIsNotNone(decoded)
        assert decoded is not None
        self.assertEqual(decoded["provenance_id"], "prov-123")
        self.assertEqual(decoded["content_sha256_prefix"], "abcdef012345")
        self.assertEqual(strip_zero_width_watermark(text), "Halo dunia")

    def test_plain_text_dual_label_and_verify(self) -> None:
        original = "Artikel ini membahas transformasi digital nasional."
        labeled, manifest = label_text(
            original,
            model_name="gemini-2.5-pro",
            provider="google",
            content_type=ContentType.TEXT,
            mode=DisclosureMode.DUAL,
            language="id",
            secret="secret-key",
        )
        self.assertIn("[Label Konten AI — Komdigi]", labeled)
        res = verify_text(labeled, content_type=ContentType.TEXT, secret="secret-key")
        self.assertTrue(res.valid)
        self.assertTrue(res.ai_generated_detected)
        self.assertTrue(res.disclosure_found)
        self.assertTrue(res.metadata_found)
        self.assertTrue(res.watermark_found)
        self.assertTrue(res.content_hash_match)
        self.assertTrue(res.signature_valid)
        self.assertEqual(res.manifest.provenance_id, manifest.provenance_id)  # type: ignore[union-attr]

    def test_relabeling_is_idempotent_on_clean_content(self) -> None:
        original = "Paragraf uji coba."
        first, _ = label_text(original, model_name="m1", content_type="markdown")
        second, m2 = label_text(first, model_name="m2", content_type="markdown")
        self.assertEqual(strip_labels_from_text(second, "markdown"), original)
        res = verify_text(second, content_type="markdown")
        self.assertTrue(res.valid)
        self.assertEqual(res.manifest.model_name, "m2")  # type: ignore[union-attr]
        self.assertEqual(res.manifest.provenance_id, m2.provenance_id)  # type: ignore[union-attr]

    def test_text_tampering_detected(self) -> None:
        original = "Berita resmi tentang teknologi AI."
        labeled, _ = label_text(original, model_name="gpt-4o", secret="kunci")
        tampered = labeled.replace("resmi", "palsu")
        res = verify_text(tampered, secret="kunci")
        self.assertFalse(res.valid)
        self.assertFalse(res.content_hash_match)
        self.assertTrue(any("hash mismatch" in e.lower() for e in res.errors))

    def test_html_labeling_and_verification(self) -> None:
        html_doc = "<!doctype html><html><head><title>Demo</title></head><body><p>Isi berita.</p></body></html>"
        labeled, _ = label_text(
            html_doc,
            model_name="claude-sonnet",
            provider="anthropic",
            content_type=ContentType.HTML,
            language="en",
            secret="html-secret",
        )
        self.assertIn('<meta name="ai-generated" content="true">', labeled)
        self.assertIn('class="ai-komdigi-disclosure"', labeled)
        res = verify_text(labeled, content_type=ContentType.HTML, secret="html-secret")
        self.assertTrue(res.valid)
        self.assertTrue(res.disclosure_found)
        self.assertTrue(res.watermark_found)

    def test_json_labeling_and_tamper_detection(self) -> None:
        payload = json.dumps({"title": "Ringkasan", "score": 95})
        labeled, _ = label_text(
            payload,
            model_name="gemini-2.5-flash",
            content_type=ContentType.JSON,
            secret="json-key",
        )
        res = verify_text(labeled, content_type=ContentType.JSON, secret="json-key")
        self.assertTrue(res.valid)

        parsed = json.loads(labeled)
        parsed["score"] = 10
        tampered_res = verify_text(json.dumps(parsed), content_type=ContentType.JSON, secret="json-key")
        self.assertFalse(tampered_res.valid)
        self.assertFalse(tampered_res.content_hash_match)

    def test_unlabeled_text_fails_verification(self) -> None:
        res = verify_text("Teks biasa tanpa label sama sekali.")
        self.assertFalse(res.valid)
        self.assertFalse(res.ai_generated_detected)


if __name__ == "__main__":
    unittest.main()
