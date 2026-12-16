"""AI Content Watermark & Provenance Labeler aligned with Komdigi guidelines."""

from .image_labeler import (
    create_minimal_png,
    label_image_bytes,
    verify_image_bytes,
)
from .middleware import (
    MiddlewareConfig,
    ProvenanceWSGIMiddleware,
    build_provenance_headers,
    label_http_payload,
    verify_http_response,
)
from .models import (
    ComplianceStandard,
    ContentType,
    DisclosureMode,
    ProvenanceManifest,
    VerificationResult,
)
from .signing import (
    build_disclosure_label,
    canonical_json,
    create_manifest,
    sha256_hex,
    sign_manifest,
    verify_manifest_signature,
)
from .text_labeler import (
    decode_zero_width_watermark,
    encode_zero_width_watermark,
    label_text,
    strip_labels_from_text,
    strip_zero_width_watermark,
    verify_text,
)

__all__ = [
    "ComplianceStandard",
    "ContentType",
    "DisclosureMode",
    "MiddlewareConfig",
    "ProvenanceManifest",
    "ProvenanceWSGIMiddleware",
    "VerificationResult",
    "build_disclosure_label",
    "build_provenance_headers",
    "canonical_json",
    "create_manifest",
    "create_minimal_png",
    "decode_zero_width_watermark",
    "encode_zero_width_watermark",
    "label_http_payload",
    "label_image_bytes",
    "label_text",
    "sha256_hex",
    "sign_manifest",
    "strip_labels_from_text",
    "strip_zero_width_watermark",
    "verify_http_response",
    "verify_image_bytes",
    "verify_manifest_signature",
    "verify_text",
]

__version__ = "0.1.0"
