"""Text, Markdown, HTML, and JSON AI provenance labeling and verification."""

from __future__ import annotations

import html
import json
import re
from typing import Optional

from .models import ContentType, DisclosureMode, ProvenanceManifest, VerificationResult
from .signing import (
    canonical_json,
    create_manifest,
    sha256_hex,
    verify_manifest_signature,
)

_ZW_START = "\u200d\ufeff"
_ZW_END = "\ufeff\u200d"
_ZW_ZERO = "\u200b"
_ZW_ONE = "\u200c"

_ZW_PATTERN = re.compile(
    re.escape(_ZW_START) + r"([\u200b\u200c]+)" + re.escape(_ZW_END)
)
_COMMENT_MANIFEST_RE = re.compile(
    r"\n?<!--\s*ai-provenance:(\{.*?\})\s*-->", re.DOTALL
)
_TEXT_BANNER_RE = re.compile(
    r"^\[(?:Label Konten AI|AI Content Label) — Komdigi\].*?\n\[Provenance: [^\]]+\]\n\n",
    re.DOTALL,
)
_MD_BANNER_RE = re.compile(
    r"^> \*\*\[(?:Label Konten AI|AI Content Label) — Komdigi\].*?\*\*\n> \*Provenance ID: `[^`]+` · Standard: `[^`]+`\*\n\n",
    re.DOTALL,
)
_HTML_META_RE = re.compile(
    r'\n?<meta name="ai-(?:generated|provenance-id|disclosure-standard)" content="[^"]*">',
    re.IGNORECASE,
)
_HTML_SCRIPT_RE = re.compile(
    r'\n?<script type="application/json" id="ai-provenance-manifest">(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)
_HTML_ASIDE_RE = re.compile(
    r'\n?<aside class="ai-komdigi-disclosure" data-ai-provenance="[^"]*" role="note">.*?</aside>',
    re.DOTALL | re.IGNORECASE,
)


def encode_zero_width_watermark(provenance_id: str, content_sha256: str) -> str:
    """Encode compact AI provenance token into zero-width Unicode characters."""
    payload = f"AIWM1:{provenance_id}:{content_sha256[:12]}".encode("utf-8")
    bits = "".join(f"{byte:08b}" for byte in payload)
    encoded = "".join(_ZW_ZERO if bit == "0" else _ZW_ONE for bit in bits)
    return f"{_ZW_START}{encoded}{_ZW_END}"


def decode_zero_width_watermark(text: str) -> Optional[dict[str, str]]:
    """Decode zero-width Unicode watermark payload if present and well-formed."""
    match = _ZW_PATTERN.search(text)
    if not match:
        return None
    bits = "".join("0" if ch == _ZW_ZERO else "1" for ch in match.group(1))
    if len(bits) % 8 != 0:
        return None
    raw_bytes = bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not decoded.startswith("AIWM1:"):
        return None
    parts = decoded.split(":", 2)
    if len(parts) != 3:
        return None
    return {
        "version": parts[0],
        "provenance_id": parts[1],
        "content_sha256_prefix": parts[2],
    }


def strip_zero_width_watermark(text: str) -> str:
    """Remove any embedded zero-width provenance watermark from text."""
    return _ZW_PATTERN.sub("", text)


def _normalize_content_type(content_type: ContentType | str) -> ContentType:
    if isinstance(content_type, ContentType):
        return content_type
    return ContentType(content_type.lower())


def _normalize_mode(mode: DisclosureMode | str) -> DisclosureMode:
    if isinstance(mode, DisclosureMode):
        return mode
    return DisclosureMode(mode.lower())


def _detect_text_format(content: str, hint: ContentType | str | None = None) -> ContentType:
    if hint is not None:
        return _normalize_content_type(hint)
    stripped = content.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            json.loads(stripped)
            return ContentType.JSON
        except json.JSONDecodeError:
            pass
    if "<html" in stripped.lower() or "id=\"ai-provenance-manifest\"" in stripped.lower() or "<aside class=\"ai-komdigi-disclosure\"" in stripped.lower():
        return ContentType.HTML
    if _MD_BANNER_RE.match(content):
        return ContentType.MARKDOWN
    return ContentType.TEXT


def strip_labels_from_text(
    content: str,
    content_type: ContentType | str | None = None,
) -> str:
    """Remove embedded disclosure banners, comments, and zero-width watermarks."""
    fmt = _detect_text_format(content, content_type)
    if fmt == ContentType.JSON:
        parsed = json.loads(content)
        if isinstance(parsed, dict) and "_ai_provenance" in parsed:
            clean = {k: v for k, v in parsed.items() if k != "_ai_provenance"}
            return canonical_json(clean)
        return canonical_json(parsed) if isinstance(parsed, dict) else content

    cleaned = strip_zero_width_watermark(content)
    if fmt == ContentType.HTML:
        cleaned = _HTML_META_RE.sub("", cleaned)
        cleaned = _HTML_SCRIPT_RE.sub("", cleaned)
        cleaned = _HTML_ASIDE_RE.sub("", cleaned)
        return cleaned

    cleaned = _COMMENT_MANIFEST_RE.sub("", cleaned)
    cleaned = _MD_BANNER_RE.sub("", cleaned)
    cleaned = _TEXT_BANNER_RE.sub("", cleaned)
    return cleaned


def label_text(
    content: str,
    *,
    model_name: str,
    provider: str = "unknown",
    content_type: ContentType | str = ContentType.TEXT,
    mode: DisclosureMode | str = DisclosureMode.DUAL,
    language: str = "id",
    secret: str = "",
    notes: str = "",
    provenance_id: str | None = None,
    generated_at: str | None = None,
) -> tuple[str, ProvenanceManifest]:
    """Embed Komdigi AI provenance metadata and disclosure labels into text content."""
    fmt = _normalize_content_type(content_type)
    disc_mode = _normalize_mode(mode)

    if fmt == ContentType.JSON:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            clean_obj = {k: v for k, v in parsed.items() if k != "_ai_provenance"}
        else:
            clean_obj = {"data": parsed}
        clean_hash = sha256_hex(canonical_json(clean_obj))
        manifest = create_manifest(
            content_hash=clean_hash,
            content_type=fmt,
            model_name=model_name,
            provider=provider,
            mode=disc_mode,
            language=language,
            secret=secret,
            notes=notes,
            provenance_id=provenance_id,
            generated_at=generated_at,
        )
        output_obj = dict(clean_obj)
        output_obj["_ai_provenance"] = manifest.to_dict()
        return json.dumps(output_obj, indent=2, ensure_ascii=False), manifest

    clean_body = strip_labels_from_text(content, fmt)
    clean_hash = sha256_hex(clean_body)
    manifest = create_manifest(
        content_hash=clean_hash,
        content_type=fmt,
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
    zw = encode_zero_width_watermark(manifest.provenance_id, manifest.content_sha256)

    if fmt == ContentType.HTML:
        meta_block = (
            f'\n<meta name="ai-generated" content="true">'
            f'\n<meta name="ai-provenance-id" content="{html.escape(manifest.provenance_id)}">'
            f'\n<meta name="ai-disclosure-standard" content="{html.escape(manifest.standard)}">'
            f'\n<script type="application/json" id="ai-provenance-manifest">{manifest_json}</script>'
        )
        aside_block = (
            f'\n<aside class="ai-komdigi-disclosure" data-ai-provenance="{html.escape(manifest.provenance_id)}" role="note">'
            f"{html.escape(manifest.disclosure_label)}</aside>"
        )
        result = clean_body
        if disc_mode in (DisclosureMode.DUAL, DisclosureMode.EMBEDDED):
            if "</head>" in result.lower():
                idx = result.lower().index("</head>")
                result = result[:idx] + meta_block + result[idx:]
            else:
                result = meta_block.lstrip("\n") + result
        if disc_mode in (DisclosureMode.DUAL, DisclosureMode.VISIBLE):
            if "</body>" in result.lower():
                idx = result.lower().index("</body>")
                result = result[:idx] + aside_block + result[idx:]
            else:
                result = result + aside_block
        if disc_mode in (DisclosureMode.DUAL, DisclosureMode.EMBEDDED):
            result = result + zw
        return result, manifest

    result = clean_body
    if disc_mode in (DisclosureMode.DUAL, DisclosureMode.VISIBLE):
        if fmt == ContentType.MARKDOWN:
            banner = (
                f"> **{manifest.disclosure_label}**\n"
                f"> *Provenance ID: `{manifest.provenance_id}` · Standard: `{manifest.standard}`*\n\n"
            )
        else:
            banner = (
                f"{manifest.disclosure_label}\n"
                f"[Provenance: {manifest.provenance_id} | {manifest.standard}]\n\n"
            )
        result = banner + result

    if disc_mode in (DisclosureMode.DUAL, DisclosureMode.EMBEDDED):
        result = f"{result}\n<!-- ai-provenance:{manifest_json} -->{zw}"

    return result, manifest


def verify_text(
    content: str,
    *,
    content_type: ContentType | str | None = None,
    secret: str = "",
) -> VerificationResult:
    """Inspect and verify AI provenance labels, watermarks, and signatures in text."""
    fmt = _detect_text_format(content, content_type)
    warnings: list[str] = []
    errors: list[str] = []
    manifest: Optional[ProvenanceManifest] = None
    disclosure_found = False
    metadata_found = False
    watermark_found = False

    zw_payload = decode_zero_width_watermark(content)
    if zw_payload is not None:
        watermark_found = True

    if fmt == ContentType.JSON:
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            return VerificationResult(
                valid=False,
                ai_generated_detected=watermark_found,
                disclosure_found=False,
                metadata_found=False,
                watermark_found=watermark_found,
                errors=[f"Invalid JSON payload: {exc}"],
            )
        if isinstance(parsed, dict) and isinstance(parsed.get("_ai_provenance"), dict):
            metadata_found = True
            manifest = ProvenanceManifest.from_dict(parsed["_ai_provenance"])
            disclosure_found = bool(manifest.disclosure_label)
            clean_obj = {k: v for k, v in parsed.items() if k != "_ai_provenance"}
            actual_hash = sha256_hex(canonical_json(clean_obj))
        else:
            actual_hash = ""
    elif fmt == ContentType.HTML:
        disclosure_found = bool(_HTML_ASIDE_RE.search(content))
        script_match = _HTML_SCRIPT_RE.search(content)
        if script_match:
            try:
                manifest = ProvenanceManifest.from_dict(json.loads(script_match.group(1)))
                metadata_found = True
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                errors.append(f"Malformed HTML provenance manifest: {exc}")
        elif _HTML_META_RE.search(content):
            metadata_found = True
            warnings.append("HTML AI meta tags found without full JSON provenance script block.")
        actual_hash = sha256_hex(strip_labels_from_text(content, ContentType.HTML))
    else:
        disclosure_found = bool(_TEXT_BANNER_RE.match(content) or _MD_BANNER_RE.match(content))
        comment_match = _COMMENT_MANIFEST_RE.search(content)
        if comment_match:
            try:
                manifest = ProvenanceManifest.from_dict(json.loads(comment_match.group(1)))
                metadata_found = True
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                errors.append(f"Malformed embedded provenance comment: {exc}")
        actual_hash = sha256_hex(strip_labels_from_text(content, fmt))

    ai_detected = bool(manifest and manifest.ai_generated) or disclosure_found or metadata_found or watermark_found

    content_hash_match: Optional[bool] = None
    if manifest is not None:
        content_hash_match = (actual_hash == manifest.content_sha256)
        if not content_hash_match:
            errors.append("Content hash mismatch: text body was modified after labeling.")
        if zw_payload is not None and zw_payload["provenance_id"] != manifest.provenance_id:
            errors.append("Zero-width watermark provenance ID does not match manifest.")
    else:
        if disclosure_found or watermark_found:
            warnings.append("AI label/watermark detected, but full provenance manifest is absent.")
        else:
            errors.append("No AI provenance manifest or disclosure label found.")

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
        watermark_found=watermark_found,
        signature_valid=signature_valid,
        content_hash_match=content_hash_match,
        manifest=manifest,
        warnings=warnings,
        errors=errors,
    )
