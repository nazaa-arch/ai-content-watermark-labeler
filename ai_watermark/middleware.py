"""Framework-agnostic HTTP & WSGI middleware for automatic AI provenance labeling."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping

from .image_labeler import label_image_bytes, verify_image_bytes
from .models import ContentType, DisclosureMode, ProvenanceManifest, VerificationResult
from .text_labeler import label_text, verify_text

DEFAULT_TEXT_TYPES: dict[str, ContentType] = {
    "text/plain": ContentType.TEXT,
    "text/markdown": ContentType.MARKDOWN,
    "text/html": ContentType.HTML,
    "application/json": ContentType.JSON,
}

DEFAULT_IMAGE_TYPES: dict[str, ContentType] = {
    "image/png": ContentType.PNG,
    "image/jpeg": ContentType.JPEG,
    "image/jpg": ContentType.JPEG,
    "image/svg+xml": ContentType.SVG,
}


@dataclass
class MiddlewareConfig:
    """Configuration for automatic AI provenance labeling middleware."""

    model_name: str
    provider: str = "unknown"
    language: str = "id"
    mode: DisclosureMode | str = DisclosureMode.DUAL
    secret: str = ""
    notes: str = ""
    enabled_mime_types: set[str] = field(
        default_factory=lambda: set(DEFAULT_TEXT_TYPES.keys()) | set(DEFAULT_IMAGE_TYPES.keys())
    )


def _base_mime_type(content_type_header: str) -> str:
    return content_type_header.split(";", 1)[0].strip().lower()


def build_provenance_headers(manifest: ProvenanceManifest) -> dict[str, str]:
    """Build standard HTTP response headers exposing Komdigi AI provenance."""
    headers = {
        "X-AI-Generated": "true" if manifest.ai_generated else "false",
        "X-AI-Disclosure-Standard": manifest.standard,
        "X-AI-Provenance-Id": manifest.provenance_id,
        "X-AI-Model": manifest.model_name,
        "X-AI-Provider": manifest.provider,
        "X-AI-Content-SHA256": manifest.content_sha256,
        "X-AI-Generated-At": manifest.generated_at,
    }
    if manifest.signature:
        headers["X-AI-Signature"] = manifest.signature
        headers["X-AI-Signature-Alg"] = manifest.signature_alg
    return headers


def label_http_payload(
    body: bytes | str,
    content_type_header: str,
    config: MiddlewareConfig,
) -> tuple[bytes, dict[str, str], ProvenanceManifest]:
    """Label an HTTP response body (text or image) and generate provenance headers."""
    mime = _base_mime_type(content_type_header)
    if mime not in config.enabled_mime_types:
        raise ValueError(f"Unsupported or disabled Content-Type for AI labeling: {mime!r}")

    if mime in DEFAULT_TEXT_TYPES:
        text_str = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body
        labeled_text, manifest = label_text(
            text_str,
            model_name=config.model_name,
            provider=config.provider,
            content_type=DEFAULT_TEXT_TYPES[mime],
            mode=config.mode,
            language=config.language,
            secret=config.secret,
            notes=config.notes,
        )
        return labeled_text.encode("utf-8"), build_provenance_headers(manifest), manifest

    if mime in DEFAULT_IMAGE_TYPES:
        raw_bytes = body.encode("utf-8") if isinstance(body, str) else bytes(body)
        labeled_bytes, manifest = label_image_bytes(
            raw_bytes,
            model_name=config.model_name,
            provider=config.provider,
            content_type=DEFAULT_IMAGE_TYPES[mime],
            mode=config.mode,
            language=config.language,
            secret=config.secret,
            notes=config.notes,
        )
        return labeled_bytes, build_provenance_headers(manifest), manifest

    raise ValueError(f"Unsupported Content-Type: {mime!r}")


def verify_http_response(
    body: bytes | str,
    content_type_header: str,
    headers: Mapping[str, str],
    *,
    secret: str = "",
) -> VerificationResult:
    """Verify both embedded body provenance and X-AI-* HTTP headers."""
    mime = _base_mime_type(content_type_header)
    norm_headers = {k.lower(): v for k, v in headers.items()}

    if mime in DEFAULT_TEXT_TYPES:
        text_str = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body
        result = verify_text(text_str, content_type=DEFAULT_TEXT_TYPES[mime], secret=secret)
    elif mime in DEFAULT_IMAGE_TYPES:
        raw_bytes = body.encode("utf-8") if isinstance(body, str) else bytes(body)
        result = verify_image_bytes(raw_bytes, content_type=DEFAULT_IMAGE_TYPES[mime], secret=secret)
    else:
        return VerificationResult(
            valid=False,
            ai_generated_detected=norm_headers.get("x-ai-generated") == "true",
            disclosure_found=False,
            metadata_found=False,
            watermark_found=False,
            errors=[f"Unsupported Content-Type for verification: {mime!r}"],
        )

    header_pid = norm_headers.get("x-ai-provenance-id")
    if header_pid and result.manifest and header_pid != result.manifest.provenance_id:
        result.errors.append(
            f"HTTP header X-AI-Provenance-Id ({header_pid}) does not match body manifest ({result.manifest.provenance_id})."
        )
        result.valid = False
    elif not header_pid:
        result.warnings.append("Missing X-AI-Provenance-Id HTTP header.")

    return result


class ProvenanceWSGIMiddleware:
    """PEP 3333 WSGI middleware that automatically labels AI-generated responses."""

    def __init__(
        self,
        app: Callable[[dict, Callable], Iterable[bytes]],
        config: MiddlewareConfig,
    ) -> None:
        self.app = app
        self.config = config

    def __call__(self, environ: dict, start_response: Callable) -> list[bytes]:
        captured: dict[str, object] = {}

        def _capture_start_response(status: str, headers: list[tuple[str, str]], exc_info=None):
            captured["status"] = status
            captured["headers"] = list(headers)
            captured["exc_info"] = exc_info
            return lambda _chunk: None

        body_iter = self.app(environ, _capture_start_response)
        try:
            body = b"".join(body_iter)
        finally:
            close_fn = getattr(body_iter, "close", None)
            if callable(close_fn):
                close_fn()

        status = str(captured.get("status", "200 OK"))
        headers: list[tuple[str, str]] = list(captured.get("headers", []))  # type: ignore[arg-type]
        exc_info = captured.get("exc_info")

        header_map = {k.lower(): v for k, v in headers}
        content_type = header_map.get("content-type", "")
        mime = _base_mime_type(content_type)
        explicitly_human = header_map.get("x-ai-generated", "").lower() == "false"

        if status.startswith("2") and not explicitly_human and mime in self.config.enabled_mime_types:
            labeled_body, prov_headers, _ = label_http_payload(body, content_type, self.config)
            filtered_headers = [
                (k, v)
                for k, v in headers
                if k.lower() != "content-length" and k.lower() not in {pk.lower() for pk in prov_headers}
            ]
            filtered_headers.extend(prov_headers.items())
            filtered_headers.append(("Content-Length", str(len(labeled_body))))
            start_response(status, filtered_headers, exc_info)
            return [labeled_body]

        start_response(status, headers, exc_info)
        return [body]
