"""Data models for AI content provenance and Komdigi disclosure compliance."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class ContentType(str, Enum):
    """Supported content formats for provenance embedding and verification."""

    TEXT = "text"
    MARKDOWN = "markdown"
    HTML = "html"
    JSON = "json"
    PNG = "png"
    JPEG = "jpeg"
    SVG = "svg"


class DisclosureMode(str, Enum):
    """Controls whether visible notices, embedded metadata/watermarks, or both are applied."""

    DUAL = "dual"
    VISIBLE = "visible"
    EMBEDDED = "embedded"


class ComplianceStandard(str, Enum):
    """Supported regulatory and technical labeling profiles."""

    KOMDIGI_AI_LABEL_V1 = "Komdigi-AI-Label-v1"


@dataclass
class ProvenanceManifest:
    """Structured provenance record embedded into AI-generated content."""

    provenance_id: str
    content_type: str
    content_sha256: str
    model_name: str
    provider: str = "unknown"
    ai_generated: bool = True
    generator_id: str = "ai-content-watermark-labeler"
    disclosure_mode: str = DisclosureMode.DUAL.value
    language: str = "id"
    standard: str = ComplianceStandard.KOMDIGI_AI_LABEL_V1.value
    generated_at: str = ""
    disclosure_label: str = ""
    notes: str = ""
    signature: str = ""
    signature_alg: str = "HMAC-SHA256"

    def to_dict(self, include_signature: bool = True) -> dict[str, Any]:
        """Serialize the manifest to a plain dictionary."""
        data = asdict(self)
        if not include_signature:
            data.pop("signature", None)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProvenanceManifest":
        """Reconstruct a ProvenanceManifest from a parsed JSON mapping."""
        return cls(
            provenance_id=str(data["provenance_id"]),
            content_type=str(data["content_type"]),
            content_sha256=str(data["content_sha256"]),
            model_name=str(data["model_name"]),
            provider=str(data.get("provider", "unknown")),
            ai_generated=bool(data.get("ai_generated", True)),
            generator_id=str(data.get("generator_id", "ai-content-watermark-labeler")),
            disclosure_mode=str(data.get("disclosure_mode", DisclosureMode.DUAL.value)),
            language=str(data.get("language", "id")),
            standard=str(data.get("standard", ComplianceStandard.KOMDIGI_AI_LABEL_V1.value)),
            generated_at=str(data.get("generated_at", "")),
            disclosure_label=str(data.get("disclosure_label", "")),
            notes=str(data.get("notes", "")),
            signature=str(data.get("signature", "")),
            signature_alg=str(data.get("signature_alg", "HMAC-SHA256")),
        )


@dataclass
class VerificationResult:
    """Result of inspecting and verifying AI provenance on text, image, or HTTP payload."""

    valid: bool
    ai_generated_detected: bool
    disclosure_found: bool
    metadata_found: bool
    watermark_found: bool
    signature_valid: Optional[bool] = None
    content_hash_match: Optional[bool] = None
    manifest: Optional[ProvenanceManifest] = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize verification result to a JSON-compatible dictionary."""
        return {
            "valid": self.valid,
            "ai_generated_detected": self.ai_generated_detected,
            "disclosure_found": self.disclosure_found,
            "metadata_found": self.metadata_found,
            "watermark_found": self.watermark_found,
            "signature_valid": self.signature_valid,
            "content_hash_match": self.content_hash_match,
            "manifest": self.manifest.to_dict() if self.manifest else None,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }
