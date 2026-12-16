import unittest

from ai_watermark.models import ContentType, DisclosureMode
from ai_watermark.signing import (
    build_disclosure_label,
    canonical_json,
    create_manifest,
    sha256_hex,
    sign_manifest,
    verify_manifest_signature,
)


class TestSigning(unittest.TestCase):
    def test_canonical_json_key_ordering(self) -> None:
        a = canonical_json({"b": 1, "a": 2})
        b = canonical_json({"a": 2, "b": 1})
        self.assertEqual(a, b)
        self.assertEqual(a, '{"a":2,"b":1}')

    def test_disclosure_labels_id_and_en(self) -> None:
        id_label = build_disclosure_label("gemini-2.5-pro", "google", "id")
        en_label = build_disclosure_label("gemini-2.5-pro", "google", "en")
        self.assertIn("Label Konten AI — Komdigi", id_label)
        self.assertIn("gemini-2.5-pro", id_label)
        self.assertIn("AI Content Label — Komdigi", en_label)
        self.assertIn("google", en_label)

    def test_hmac_sign_and_verify_detects_tampering(self) -> None:
        manifest = create_manifest(
            content_hash=sha256_hex("hello"),
            content_type=ContentType.TEXT,
            model_name="gpt-4o",
            provider="openai",
            mode=DisclosureMode.DUAL,
            secret="super-secret",
        )
        self.assertTrue(manifest.signature)
        self.assertTrue(verify_manifest_signature(manifest, "super-secret"))
        self.assertFalse(verify_manifest_signature(manifest, "wrong-secret"))

        manifest.model_name = "tampered-model"
        self.assertFalse(verify_manifest_signature(manifest, "super-secret"))

    def test_unsigned_manifest_when_no_secret(self) -> None:
        manifest = create_manifest(
            content_hash=sha256_hex("hello"),
            content_type="text",
            model_name="llama-3",
        )
        self.assertEqual(manifest.signature, "")
        self.assertEqual(manifest.signature_alg, "unsigned")
        copied = sign_manifest(manifest, "")
        self.assertEqual(copied.signature, "")
        self.assertFalse(verify_manifest_signature(manifest, "any"))


if __name__ == "__main__":
    unittest.main()
