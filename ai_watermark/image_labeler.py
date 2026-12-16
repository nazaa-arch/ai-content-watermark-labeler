"""Pure-Python stdlib binary provenance embedding & verification for PNG, SVG, and JPEG."""

from __future__ import annotations

import json
import re
import struct
import zlib
from typing import Optional

from .models import ContentType, DisclosureMode, ProvenanceManifest, VerificationResult
from .signing import (
    canonical_json,
    create_manifest,
    sha256_hex,
    verify_manifest_signature,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_TEXT_KEYS = {"AI-Provenance", "AI-Generated", "Komdigi-AI-Label"}

_SVG_METADATA_RE = re.compile(
    r'\n?\s*<metadata id="ai-provenance-metadata">.*?</metadata>',
    re.DOTALL,
)
_SVG_BADGE_RE = re.compile(
    r'\n?\s*<g id="ai-komdigi-badge"[^>]*>.*?</g>',
    re.DOTALL,
)
_SVG_PROVENANCE_JSON_RE = re.compile(
    r"<ai:provenance[^>]*>(.*?)</ai:provenance>",
    re.DOTALL,
)

_JPEG_SOI = b"\xff\xd8"
_JPEG_COM_PREFIX = b"AI-PROVENANCE:"


def create_minimal_png(width: int = 8, height: int = 8, rgb: tuple[int, int, int] = (24, 90, 219)) -> bytes:
    """Create a valid minimal RGB PNG image using Python standard library only."""
    if width <= 0 or height <= 0:
        raise ValueError("PNG dimensions must be positive integers.")
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + bytes([r, g, b]) * width
    raw_scanlines = row * height
    idat_data = zlib.compress(raw_scanlines, level=6)
    return (
        PNG_SIGNATURE
        + _pack_png_chunk(b"IHDR", ihdr_data)
        + _pack_png_chunk(b"IDAT", idat_data)
        + _pack_png_chunk(b"IEND", b"")
    )


def _pack_png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _iter_png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("Invalid PNG signature.")
    offset = len(PNG_SIGNATURE)
    chunks: list[tuple[bytes, bytes]] = []
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("Truncated PNG chunk header.")
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + length
        crc_end = data_end + 4
        if crc_end > len(data):
            raise ValueError("Truncated PNG chunk payload.")
        chunk_data = data[data_start:data_end]
        expected_crc = struct.unpack(">I", data[data_end:crc_end])[0]
        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ValueError(f"PNG CRC mismatch in chunk {chunk_type!r}.")
        chunks.append((chunk_type, chunk_data))
        offset = crc_end
        if chunk_type == b"IEND":
            break
    if not chunks or chunks[-1][0] != b"IEND":
        raise ValueError("PNG missing IEND chunk.")
    return chunks


def _png_text_keyword(chunk_data: bytes) -> str:
    sep = chunk_data.find(b"\x00")
    if sep == -1:
        return ""
    return chunk_data[:sep].decode("latin-1", errors="replace")


def _png_payload_digest(chunks: list[tuple[bytes, bytes]]) -> str:
    hasher_parts: list[bytes] = []
    for ctype, cdata in chunks:
        if ctype == b"tEXt" and _png_text_keyword(cdata) in _PNG_TEXT_KEYS:
            continue
        hasher_parts.append(ctype + struct.pack(">I", len(cdata)) + cdata)
    return sha256_hex(b"".join(hasher_parts))


def _detect_image_format(data: bytes, hint: ContentType | str | None = None) -> ContentType:
    if hint is not None:
        ct = hint if isinstance(hint, ContentType) else ContentType(hint.lower())
        if ct not in (ContentType.PNG, ContentType.SVG, ContentType.JPEG):
            raise ValueError(f"Unsupported image content type: {ct}")
        return ct
    if data.startswith(PNG_SIGNATURE):
        return ContentType.PNG
    if data.startswith(_JPEG_SOI):
        return ContentType.JPEG
    if b"<svg" in data[:1024].lower():
        return ContentType.SVG
    raise ValueError("Unable to detect image format (supported: PNG, SVG, JPEG).")


def _strip_svg_provenance(svg_text: str) -> str:
    cleaned = _SVG_METADATA_RE.sub("", svg_text)
    cleaned = _SVG_BADGE_RE.sub("", cleaned)
    return cleaned


def _strip_jpeg_provenance_markers(data: bytes) -> tuple[bytes, Optional[str]]:
    if not data.startswith(_JPEG_SOI):
        raise ValueError("Invalid JPEG SOI marker.")
    idx = 2
    out = bytearray(_JPEG_SOI)
    extracted_json: Optional[str] = None
    while idx < len(data):
        if data[idx] != 0xFF:
            out.extend(data[idx:])
            break
        if idx + 1 >= len(data):
            out.extend(data[idx:])
            break
        marker = data[idx + 1]
        if marker == 0xD9:  # EOI
            out.extend(data[idx:])
            break
        if marker == 0xDA:  # SOS (entropy-coded stream follows until EOI)
            out.extend(data[idx:])
            break
        if marker in (0x00, 0x01) or (0xD0 <= marker <= 0xD7):
            out.extend(data[idx : idx + 2])
            idx += 2
            continue
        if idx + 4 > len(data):
            raise ValueError("Truncated JPEG marker segment.")
        seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
        seg_end = idx + 2 + seg_len
        if seg_end > len(data):
            raise ValueError("Truncated JPEG marker payload.")
        payload = data[idx + 4 : seg_end]
        if marker == 0xFE and payload.startswith(_JPEG_COM_PREFIX):
            if extracted_json is None:
                extracted_json = payload[len(_JPEG_COM_PREFIX) :].decode("utf-8", errors="replace")
        else:
            out.extend(data[idx:seg_end])
        idx = seg_end
    return bytes(out), extracted_json


def label_image_bytes(
    data: bytes,
    *,
    model_name: str,
    provider: str = "unknown",
    content_type: ContentType | str | None = None,
    mode: DisclosureMode | str = DisclosureMode.DUAL,
    language: str = "id",
    secret: str = "",
    notes: str = "",
    provenance_id: str | None = None,
    generated_at: str | None = None,
) -> tuple[bytes, ProvenanceManifest]:
    """Embed Komdigi AI provenance metadata into PNG, SVG, or JPEG bytes."""
    fmt = _detect_image_format(data, content_type)
    disc_mode = mode if isinstance(mode, DisclosureMode) else DisclosureMode(str(mode).lower())

    if fmt == ContentType.PNG:
        chunks = _iter_png_chunks(data)
        clean_chunks = [
            (ct, cd)
            for ct, cd in chunks
            if not (ct == b"tEXt" and _png_text_keyword(cd) in _PNG_TEXT_KEYS)
        ]
        digest = _png_payload_digest(clean_chunks)
        manifest = create_manifest(
            content_hash=digest,
            content_type=ContentType.PNG,
            model_name=model_name,
            provider=provider,
            mode=disc_mode,
            language=language,
            secret=secret,
            notes=notes,
            provenance_id=provenance_id,
            generated_at=generated_at,
        )
        manifest_json = canonical_json(manifest.to_dict())
        extra_chunks = [
            (b"tEXt", b"AI-Generated\x00true"),
            (b"tEXt", b"Komdigi-AI-Label\x00" + manifest.disclosure_label.encode("latin-1", errors="replace")),
            (b"tEXt", b"AI-Provenance\x00" + manifest_json.encode("utf-8")),
        ]
        body_chunks = clean_chunks[:-1] + extra_chunks + [clean_chunks[-1]]
        encoded = PNG_SIGNATURE + b"".join(_pack_png_chunk(ct, cd) for ct, cd in body_chunks)
        return encoded, manifest

    if fmt == ContentType.SVG:
        svg_text = data.decode("utf-8")
        clean_svg = _strip_svg_provenance(svg_text)
        digest = sha256_hex(clean_svg)
        manifest = create_manifest(
            content_hash=digest,
            content_type=ContentType.SVG,
            model_name=model_name,
            provider=provider,
            mode=disc_mode,
            language=language,
            secret=secret,
            notes=notes,
            provenance_id=provenance_id,
            generated_at=generated_at,
        )
        manifest_json = canonical_json(manifest.to_dict())
        metadata_block = (
            f'\n  <metadata id="ai-provenance-metadata">'
            f'<ai:provenance xmlns:ai="https://komdigi.go.id/ns/ai-provenance">{manifest_json}</ai:provenance>'
            f"</metadata>"
        )
        badge_block = ""
        if disc_mode in (DisclosureMode.DUAL, DisclosureMode.VISIBLE):
            short_label = "AI · Komdigi" if language.startswith("en") else "Konten AI · Komdigi"
            badge_block = (
                f'\n  <g id="ai-komdigi-badge" data-provenance-id="{manifest.provenance_id}">'
                f'<rect x="8" y="8" width="142" height="24" rx="4" fill="#0f172a" fill-opacity="0.82"/>'
                f'<text x="16" y="24" font-family="sans-serif" font-size="11" fill="#f8fafc">{short_label}</text>'
                f"</g>"
            )
        close_idx = clean_svg.lower().rfind("</svg>")
        if close_idx == -1:
            raise ValueError("Invalid SVG: missing </svg> closing tag.")
        labeled_svg = clean_svg[:close_idx] + metadata_block + badge_block + clean_svg[close_idx:]
        return labeled_svg.encode("utf-8"), manifest

    # JPEG
    clean_jpeg, _ = _strip_jpeg_provenance_markers(data)
    digest = sha256_hex(clean_jpeg)
    manifest = create_manifest(
        content_hash=digest,
        content_type=ContentType.JPEG,
        model_name=model_name,
        provider=provider,
        mode=disc_mode,
        language=language,
        secret=secret,
        notes=notes,
        provenance_id=provenance_id,
        generated_at=generated_at,
    )
    com_payload = _JPEG_COM_PREFIX + canonical_json(manifest.to_dict()).encode("utf-8")
    if len(com_payload) + 2 > 65535:
        raise ValueError("JPEG COM provenance payload exceeds 64KB segment limit.")
    com_segment = b"\xff\xfe" + struct.pack(">H", len(com_payload) + 2) + com_payload
    labeled_jpeg = _JPEG_SOI + com_segment + clean_jpeg[2:]
    return labeled_jpeg, manifest


def verify_image_bytes(
    data: bytes,
    *,
    content_type: ContentType | str | None = None,
    secret: str = "",
) -> VerificationResult:
    """Verify embedded AI provenance metadata and integrity digest in PNG, SVG, or JPEG bytes."""
    errors: list[str] = []
    warnings: list[str] = []
    manifest: Optional[ProvenanceManifest] = None
    disclosure_found = False
    metadata_found = False
    actual_hash = ""

    try:
        fmt = _detect_image_format(data, content_type)
    except ValueError as exc:
        return VerificationResult(
            valid=False,
            ai_generated_detected=False,
            disclosure_found=False,
            metadata_found=False,
            watermark_found=False,
            errors=[str(exc)],
        )

    if fmt == ContentType.PNG:
        try:
            chunks = _iter_png_chunks(data)
        except ValueError as exc:
            return VerificationResult(
                valid=False,
                ai_generated_detected=False,
                disclosure_found=False,
                metadata_found=False,
                watermark_found=False,
                errors=[str(exc)],
            )
        actual_hash = _png_payload_digest(chunks)
        for ctype, cdata in chunks:
            if ctype != b"tEXt":
                continue
            kw = _png_text_keyword(cdata)
            val = cdata.split(b"\x00", 1)[1] if b"\x00" in cdata else b""
            if kw == "Komdigi-AI-Label" and val:
                disclosure_found = True
            elif kw == "AI-Provenance":
                metadata_found = True
                try:
                    manifest = ProvenanceManifest.from_dict(json.loads(val.decode("utf-8")))
                except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
                    errors.append(f"Malformed PNG AI-Provenance chunk: {exc}")
    elif fmt == ContentType.SVG:
        svg_text = data.decode("utf-8", errors="replace")
        disclosure_found = bool(_SVG_BADGE_RE.search(svg_text))
        match = _SVG_PROVENANCE_JSON_RE.search(svg_text)
        if match:
            metadata_found = True
            try:
                manifest = ProvenanceManifest.from_dict(json.loads(match.group(1)))
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                errors.append(f"Malformed SVG provenance metadata: {exc}")
        actual_hash = sha256_hex(_strip_svg_provenance(svg_text))
    else:  # JPEG
        try:
            clean_jpeg, raw_json = _strip_jpeg_provenance_markers(data)
        except ValueError as exc:
            return VerificationResult(
                valid=False,
                ai_generated_detected=False,
                disclosure_found=False,
                metadata_found=False,
                watermark_found=False,
                errors=[str(exc)],
            )
        actual_hash = sha256_hex(clean_jpeg)
        if raw_json is not None:
            metadata_found = True
            try:
                manifest = ProvenanceManifest.from_dict(json.loads(raw_json))
                disclosure_found = bool(manifest.disclosure_label)
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                errors.append(f"Malformed JPEG COM provenance metadata: {exc}")

    ai_detected = bool(manifest and manifest.ai_generated) or metadata_found or disclosure_found
    content_hash_match: Optional[bool] = None
    if manifest is not None:
        content_hash_match = (actual_hash == manifest.content_sha256)
        if not content_hash_match:
            errors.append("Image content hash mismatch: image bytes were modified after labeling.")
    else:
        errors.append("No AI provenance metadata found in image.")

    signature_valid: Optional[bool] = None
    if manifest is not None and secret:
        signature_valid = verify_manifest_signature(manifest, secret)
        if not signature_valid:
            errors.append("HMAC signature verification failed.")
    elif manifest is not None and manifest.signature:
        warnings.append("Manifest is signed, but no verification secret was provided.")

    valid = (
        len(errors) == 0
        and manifest is not None
        and (content_hash_match is True)
        and (signature_valid is not False)
    )
    return VerificationResult(
        valid=valid,
        ai_generated_detected=ai_detected,
        disclosure_found=disclosure_found,
        metadata_found=metadata_found,
        watermark_found=metadata_found,
        signature_valid=signature_valid,
        content_hash_match=content_hash_match,
        manifest=manifest,
        warnings=warnings,
        errors=errors,
    )
