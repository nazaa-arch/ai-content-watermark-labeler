"""Command-line interface for AI Content Watermark & Provenance Labeler."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .image_labeler import create_minimal_png, label_image_bytes, verify_image_bytes
from .middleware import MiddlewareConfig, label_http_payload, verify_http_response
from .models import ContentType, DisclosureMode
from .text_labeler import label_text, verify_text

_EXT_TO_TYPE: dict[str, ContentType] = {
    ".txt": ContentType.TEXT,
    ".md": ContentType.MARKDOWN,
    ".markdown": ContentType.MARKDOWN,
    ".html": ContentType.HTML,
    ".htm": ContentType.HTML,
    ".json": ContentType.JSON,
    ".png": ContentType.PNG,
    ".jpg": ContentType.JPEG,
    ".jpeg": ContentType.JPEG,
    ".svg": ContentType.SVG,
}

_IMAGE_TYPES = {ContentType.PNG, ContentType.JPEG, ContentType.SVG}


def _infer_content_type(path: Path, explicit: str | None) -> ContentType:
    if explicit:
        return ContentType(explicit.lower())
    ext = path.suffix.lower()
    if ext in _EXT_TO_TYPE:
        return _EXT_TO_TYPE[ext]
    return ContentType.TEXT


def _cmd_label(args: argparse.Namespace) -> int:
    if args.input == "-":
        raw_text = sys.stdin.read()
        ct = ContentType(args.type.lower()) if args.type else ContentType.TEXT
        labeled, manifest = label_text(
            raw_text,
            model_name=args.model,
            provider=args.provider,
            content_type=ct,
            mode=args.mode,
            language=args.lang,
            secret=args.secret,
            notes=args.notes,
        )
        if args.out:
            Path(args.out).write_text(labeled, encoding="utf-8")
        else:
            sys.stdout.write(labeled + ("\n" if not labeled.endswith("\n") else ""))
        if args.manifest_out:
            Path(args.manifest_out).write_text(
                json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
            )
        return 0

    in_path = Path(args.input)
    ct = _infer_content_type(in_path, args.type)
    out_path = Path(args.out) if args.out else in_path

    if ct in _IMAGE_TYPES:
        raw_bytes = in_path.read_bytes()
        labeled_bytes, manifest = label_image_bytes(
            raw_bytes,
            model_name=args.model,
            provider=args.provider,
            content_type=ct,
            mode=args.mode,
            language=args.lang,
            secret=args.secret,
            notes=args.notes,
        )
        out_path.write_bytes(labeled_bytes)
    else:
        raw_text = in_path.read_text(encoding="utf-8")
        labeled_text, manifest = label_text(
            raw_text,
            model_name=args.model,
            provider=args.provider,
            content_type=ct,
            mode=args.mode,
            language=args.lang,
            secret=args.secret,
            notes=args.notes,
        )
        out_path.write_text(labeled_text, encoding="utf-8")

    if args.manifest_out:
        Path(args.manifest_out).write_text(
            json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )

    if args.json:
        print(json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"Labeled {in_path} -> {out_path} (provenance_id={manifest.provenance_id}, standard={manifest.standard})")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    if args.input == "-":
        raw_text = sys.stdin.read()
        ct = ContentType(args.type.lower()) if args.type else None
        result = verify_text(raw_text, content_type=ct, secret=args.secret)
    else:
        in_path = Path(args.input)
        ct = _infer_content_type(in_path, args.type)
        if ct in _IMAGE_TYPES:
            result = verify_image_bytes(in_path.read_bytes(), content_type=ct, secret=args.secret)
        else:
            result = verify_text(in_path.read_text(encoding="utf-8"), content_type=ct, secret=args.secret)

    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        status = "VALID" if result.valid else "INVALID"
        print(f"Verification: {status}")
        print(f"  AI detected      : {result.ai_generated_detected}")
        print(f"  Disclosure label : {result.disclosure_found}")
        print(f"  Embedded metadata: {result.metadata_found}")
        print(f"  Watermark found  : {result.watermark_found}")
        print(f"  Content hash OK  : {result.content_hash_match}")
        print(f"  Signature OK     : {result.signature_valid}")
        if result.manifest:
            print(f"  Provenance ID    : {result.manifest.provenance_id}")
            print(f"  Model / Provider : {result.manifest.model_name} / {result.manifest.provider}")
            print(f"  Standard         : {result.manifest.standard}")
        for w in result.warnings:
            print(f"  Warning          : {w}")
        for e in result.errors:
            print(f"  Error            : {e}")

    return 0 if result.valid else 2


def _cmd_demo(args: argparse.Namespace) -> int:
    secret = args.secret or "komdigi-demo-secret"
    sample_md = "# Ringkasan Kebijakan AI\n\nSistem AI wajib menyertakan label transparansi konten."
    labeled_md, md_manifest = label_text(
        sample_md,
        model_name="gemini-2.5-pro",
        provider="google",
        content_type=ContentType.MARKDOWN,
        mode=DisclosureMode.DUAL,
        language=args.lang,
        secret=secret,
    )
    md_verify = verify_text(labeled_md, content_type=ContentType.MARKDOWN, secret=secret)

    png_bytes = create_minimal_png(16, 16)
    cfg = MiddlewareConfig(model_name="imagen-3", provider="google", language=args.lang, secret=secret)
    labeled_png, headers, png_manifest = label_http_payload(png_bytes, "image/png", cfg)
    png_verify = verify_http_response(labeled_png, "image/png", headers, secret=secret)

    report = {
        "markdown_demo": {
            "provenance_id": md_manifest.provenance_id,
            "disclosure_label": md_manifest.disclosure_label,
            "verified": md_verify.valid,
            "watermark_found": md_verify.watermark_found,
        },
        "png_middleware_demo": {
            "provenance_id": png_manifest.provenance_id,
            "http_headers": headers,
            "verified": png_verify.valid,
            "bytes_before": len(png_bytes),
            "bytes_after": len(labeled_png),
        },
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai_watermark",
        description="Embed and verify Komdigi-aligned AI provenance metadata & disclosure labels.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_label = sub.add_parser("label", help="Embed AI provenance metadata and disclosure label.")
    p_label.add_argument("input", help="Input file path, or '-' for stdin text.")
    p_label.add_argument("-o", "--out", help="Output file path (defaults to overwriting input file).")
    p_label.add_argument("--manifest-out", help="Optional path to write standalone JSON manifest.")
    p_label.add_argument("--model", required=True, help="AI model name (e.g. gpt-4o, gemini-2.5-pro).")
    p_label.add_argument("--provider", default="unknown", help="AI provider name (e.g. openai, google).")
    p_label.add_argument("--type", choices=[c.value for c in ContentType], help="Override content type.")
    p_label.add_argument("--mode", default="dual", choices=[m.value for m in DisclosureMode], help="Labeling mode.")
    p_label.add_argument("--lang", default="id", choices=["id", "en"], help="Disclosure banner language.")
    p_label.add_argument("--secret", default="", help="HMAC-SHA256 signing secret.")
    p_label.add_argument("--notes", default="", help="Optional compliance notes.")
    p_label.add_argument("--json", action="store_true", help="Print manifest JSON to stdout.")
    p_label.set_defaults(func=_cmd_label)

    p_verify = sub.add_parser("verify", help="Verify embedded AI provenance and tamper integrity.")
    p_verify.add_argument("input", help="Input file path, or '-' for stdin text.")
    p_verify.add_argument("--type", choices=[c.value for c in ContentType], help="Override content type.")
    p_verify.add_argument("--secret", default="", help="HMAC-SHA256 verification secret.")
    p_verify.add_argument("--json", action="store_true", help="Print verification result as JSON.")
    p_verify.set_defaults(func=_cmd_verify)

    p_demo = sub.add_parser("demo", help="Run an end-to-end labeling and verification demo.")
    p_demo.add_argument("--lang", default="id", choices=["id", "en"], help="Disclosure banner language.")
    p_demo.add_argument("--secret", default="", help="Optional HMAC secret.")
    p_demo.set_defaults(func=_cmd_demo)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
