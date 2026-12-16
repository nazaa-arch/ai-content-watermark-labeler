import unittest

from ai_watermark.image_labeler import (
    create_minimal_png,
    label_image_bytes,
    verify_image_bytes,
)
from ai_watermark.models import ContentType, DisclosureMode


class TestImageLabeler(unittest.TestCase):
    def test_png_label_and_verify_round_trip(self) -> None:
        raw_png = create_minimal_png(12, 12, (16, 185, 129))
        labeled_png, manifest = label_image_bytes(
            raw_png,
            model_name="imagen-3",
            provider="google",
            language="id",
            secret="png-secret",
        )
        self.assertGreater(len(labeled_png), len(raw_png))
        res = verify_image_bytes(labeled_png, secret="png-secret")
        self.assertTrue(res.valid)
        self.assertTrue(res.disclosure_found)
        self.assertTrue(res.metadata_found)
        self.assertTrue(res.content_hash_match)
        self.assertTrue(res.signature_valid)
        self.assertEqual(res.manifest.provenance_id, manifest.provenance_id)  # type: ignore[union-attr]

    def test_png_pixel_tampering_detected(self) -> None:
        raw_png = create_minimal_png(8, 8, (10, 20, 30))
        labeled_png, _ = label_image_bytes(raw_png, model_name="flux-1", secret="s")
        # Corrupt one byte near IHDR/IDAT area and recompute wouldn't even pass CRC,
        # so verify_image_bytes should catch either CRC or hash mismatch cleanly.
        idx = labeled_png.index(b"IDAT") + 6
        mutated = bytearray(labeled_png)
        mutated[idx] ^= 0xFF
        res = verify_image_bytes(bytes(mutated), secret="s")
        self.assertFalse(res.valid)

    def test_svg_label_visible_and_embedded(self) -> None:
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80"><rect width="200" height="80" fill="#eee"/></svg>'
        labeled_svg, _ = label_image_bytes(
            svg,
            model_name="recraft-v3",
            content_type=ContentType.SVG,
            mode=DisclosureMode.DUAL,
            secret="svg-key",
        )
        text = labeled_svg.decode("utf-8")
        self.assertIn('id="ai-provenance-metadata"', text)
        self.assertIn('id="ai-komdigi-badge"', text)
        res = verify_image_bytes(labeled_svg, content_type=ContentType.SVG, secret="svg-key")
        self.assertTrue(res.valid)
        self.assertTrue(res.disclosure_found)

        tampered = labeled_svg.replace(b"#eee", b"#000")
        tampered_res = verify_image_bytes(tampered, content_type=ContentType.SVG, secret="svg-key")
        self.assertFalse(tampered_res.valid)
        self.assertFalse(tampered_res.content_hash_match)

    def test_jpeg_com_marker_label_and_verify(self) -> None:
        # Minimal synthetic JPEG stream: SOI + APP0 + SOS + entropy bytes + EOI
        minimal_jpeg = (
            b"\xff\xd8"
            b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
            b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x11\x22\x33"
            b"\xff\xd9"
        )
        labeled_jpeg, _ = label_image_bytes(
            minimal_jpeg,
            model_name="sdxl-turbo",
            content_type=ContentType.JPEG,
            secret="jpg-secret",
        )
        res = verify_image_bytes(labeled_jpeg, content_type=ContentType.JPEG, secret="jpg-secret")
        self.assertTrue(res.valid)
        self.assertTrue(res.metadata_found)
        self.assertTrue(res.content_hash_match)

        tampered = labeled_jpeg.replace(b"\x11\x22\x33", b"\x11\x22\x44")
        tampered_res = verify_image_bytes(tampered, content_type=ContentType.JPEG, secret="jpg-secret")
        self.assertFalse(tampered_res.valid)


if __name__ == "__main__":
    unittest.main()
