import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_watermark.cli import main
from ai_watermark.image_labeler import create_minimal_png


class TestCLI(unittest.TestCase):
    def test_cli_label_and_verify_markdown_and_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            md_in = root / "post.md"
            md_out = root / "post.labeled.md"
            manifest_out = root / "post.manifest.json"
            md_in.write_text("# Judul\n\nKonten berita AI.", encoding="utf-8")

            rc = main([
                "label",
                str(md_in),
                "-o",
                str(md_out),
                "--manifest-out",
                str(manifest_out),
                "--model",
                "gemini-2.5-pro",
                "--provider",
                "google",
                "--secret",
                "cli-secret",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(md_out.exists())
            self.assertTrue(manifest_out.exists())

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc_verify = main(["verify", str(md_out), "--secret", "cli-secret", "--json"])
            self.assertEqual(rc_verify, 0)
            report = json.loads(stdout.getvalue())
            self.assertTrue(report["valid"])

            # Tamper and expect exit code 2
            md_out.write_text(md_out.read_text(encoding="utf-8").replace("berita", "hoaks"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                rc_bad = main(["verify", str(md_out), "--secret", "cli-secret", "--json"])
            self.assertEqual(rc_bad, 2)

            # PNG round-trip via CLI
            png_in = root / "img.png"
            png_out = root / "img.labeled.png"
            png_in.write_bytes(create_minimal_png(10, 10))
            self.assertEqual(
                main(["label", str(png_in), "-o", str(png_out), "--model", "imagen-3", "--secret", "s"]),
                0,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["verify", str(png_out), "--secret", "s"]), 0)

    def test_cli_demo_command(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc = main(["demo", "--lang", "id"])
        self.assertEqual(rc, 0)
        data = json.loads(stdout.getvalue())
        self.assertTrue(data["markdown_demo"]["verified"])
        self.assertTrue(data["png_middleware_demo"]["verified"])


if __name__ == "__main__":
    unittest.main()
