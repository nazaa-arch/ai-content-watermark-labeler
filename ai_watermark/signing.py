"""Canonical serialization, hashing, and HMAC-SHA256 provenance signing."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from .models import ComplianceStandard, ContentType, DisclosureMode, ProvenanceManifest


def canonical_json(data: dict[str, Any]) -> str:
    """Return deterministic UTF-8 JSON with sorted keys and compact separators."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes | str) -> str:
    """Compute SHA-256 hex digest for bytes or UTF-8 string."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def build_disclosure_label(model_name: str, provider: str = "unknown", language: str = "id") -> str:
    """Build a human-readable AI disclosure notice aligned with Komdigi guidelines."""
    lang = (language or "id").lower()
    if lang.startswith("en"):
        return (
            f"[AI Content Label — Komdigi] This content was generated or modified "
            f"using AI ({model_name} via {provider})."
        )
    return (
        f"[Label Konten AI — Komdigi] Konten ini dihasilkan atau dimodifikasi "
        f"menggunakan AI ({model_name} oleh {provider})."
    )


def sign_manifest(manifest: ProvenanceManifest, secret: str) -> ProvenanceManifest:
    """Return a copy of the manifest signed with HMAC-SHA256."""
    if not secret:
        return ProvenanceManifest.from_dict(manifest.to_dict())

    payload = canonical_json(manifest.to_dict(include_signature=False)).encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    signed = ProvenanceManifest.from_dict(manifest.to_dict())
    signed.signature = digest
    signed.signature_alg = "HMAC-SHA256"
    return signed


def verify_manifest_signature(manifest: ProvenanceManifest, secret: str) -> bool:
    """Verify the manifest HMAC-SHA256 signature using constant-time comparison."""
    if not secret or not manifest.signature:
        return False
    payload = canonical_json(manifest.to_dict(include_signature=False)).encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(manifest.signature, expected)


def create_manifest(
    *,
    content_hash: str,
    content_type: ContentType | str,
    model_name: str,
    provider: str = "unknown",
    mode: DisclosureMode | str = DisclosureMode.DUAL,
    language: str = "id",
    secret: str = "",
    notes: str = "",
    provenance_id: str | None = None,
    generated_at: str | None = None,
) -> ProvenanceManifest:
    """Create (and optionally HMAC-sign) a ProvenanceManifest."""
    ct_value = content_type.value if isinstance(content_type, ContentType) else str(content_type)
    mode_value = mode.value if isinstance(mode, DisclosureMode) else str(mode)
    timestamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ProvenanceManifest(
        provenance_id=provenance_id or str(uuid.uuid4()),
        content_type=ct_value,
        content_sha256=content_hash,
        model_name=model_name,
        provider=provider,
        ai_generated=True,
        disclosure_mode=mode_value,
        language=language,
        standard=ComplianceStandard.KOMDIGI_AI_LABEL_V1.value,
        generated_at=timestamp,
        disclosure_label=build_disclosure_label(model_name, provider, language),
        notes=notes,
        signature="",
        signature_alg="HMAC-SHA256" if secret else "unsigned",
    )
    if secret:
        return sign_manifest(manifest, secret)
    return manifest
