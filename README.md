# AI Content Watermark & Provenance Labeler

[![CI](https://github.com/nazaa-arch/ai-content-watermark-labeler/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/ai-content-watermark-labeler/actions/workflows/ci.yml) ![Update](https://img.shields.io/badge/label-update%20%7C%202026--12--19-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

Middleware & CLI embedding cryptographic provenance metadata, visible disclosure notices, and steganographic watermarks aligned with Komdigi AI content transparency guidelines (`Komdigi-AI-Label-v1`).

## Purpose

With increasing regulatory focus in Indonesia on mandatory AI-generated content labeling and transparency (including Komdigi's AI governance initiatives), applications serving generative AI text or media need an automated, tamper-evident way to disclose AI origin.

`ai-content-watermark-labeler` provides:
- A **zero-dependency Python standard library package** (`ai_watermark`) with text/image labelers, a WSGI middleware, and a CLI (`python -m ai_watermark`).
- A **TypeScript / Next.js starter** (`src/lib/provenance.ts`, `src/lib/middleware.ts`, `src/app/page.tsx`) sharing the exact same `Komdigi-AI-Label-v1` manifest schema, HMAC-SHA256 signing, and verification logic.

## Key Features

- **Komdigi-Aligned Disclosure Labels (`id` & `en`)**: Generates localized Indonesian (`[Label Konten AI — Komdigi]`) and English (`[AI Content Label — Komdigi]`) transparency banners.
- **Multi-Format Provenance Embedding**:
  - **Plain Text & Markdown**: Visible disclosure header + HTML comment JSON manifest + zero-width Unicode (`\u200b` / `\u200c`) watermark.
  - **HTML**: `<meta name="ai-generated">`, `<script type="application/json" id="ai-provenance-manifest">`, accessible `<aside role="note">` disclosure banner, and zero-width watermark.
  - **JSON**: `_ai_provenance` manifest envelope with canonical SHA-256 hash over the payload.
  - **PNG (Pure Stdlib)**: Valid `tEXt` chunks (`AI-Generated`, `Komdigi-AI-Label`, `AI-Provenance`) with `zlib.crc32` checksums and pixel-payload hash verification—no Pillow required.
  - **SVG & JPEG (Pure Stdlib)**: `<metadata>` + visible `<g id="ai-komdigi-badge">` for SVG; `COM` (`0xFFFE`) provenance marker for JPEG.
- **Tamper Detection & HMAC-SHA256 Signing**: Detects post-labeling edits via canonical content SHA-256 comparison and verifies authenticity via constant-time HMAC-SHA256 signatures.
- **HTTP & WSGI / Next.js Middleware**: Automatically labels outgoing AI responses and injects `X-AI-Generated`, `X-AI-Disclosure-Standard`, `X-AI-Provenance-Id`, `X-AI-Model`, `X-AI-Provider`, `X-AI-Content-SHA256`, and `X-AI-Signature` headers.

## Architecture

```text
ai-content-watermark-labeler/
├── ai_watermark/               # Python stdlib-only core package
│   ├── __init__.py
│   ├── __main__.py             # `python -m ai_watermark` entrypoint
│   ├── models.py               # ProvenanceManifest, VerificationResult, enums
│   ├── signing.py              # Canonical JSON, SHA-256, HMAC-SHA256, labels
│   ├── text_labeler.py         # Text, Markdown, HTML, JSON + zero-width watermark
│   ├── image_labeler.py        # Pure-stdlib PNG, SVG, JPEG chunk/marker handling
│   ├── middleware.py           # HTTP helper + ProvenanceWSGIMiddleware
│   └── cli.py                  # CLI: label, verify, demo
├── src/                        # TypeScript / Next.js App Router starter
│   ├── lib/
│   │   ├── provenance.ts       # Web Crypto SHA-256 / HMAC + text/SVG labeling
│   │   └── middleware.ts       # `withAIProvenance` Next.js route wrapper
│   └── app/
│       ├── layout.tsx
│       ├── globals.css
│       ├── page.tsx            # Interactive Komdigi Labeler & Verifier UI
│       └── api/label/route.ts  # Example wrapped API route
├── tests/                      # Python unittest suite (zero external deps)
├── pyproject.toml
├── package.json
└── tsconfig.json
```

## Installation

### Python (Zero External Dependencies)

Requires Python 3.10+. Run directly from the repository root without installing anything:

```bash
python -m ai_watermark --help
```

Or install in editable mode if desired:

```bash
pip install -e .
```

### Next.js / TypeScript Starter

```bash
npm install
npm run dev
```

## Usage Examples

### 1. Python CLI

Label a Markdown file with HMAC signing:

```bash
python -m ai_watermark label article.md -o article.labeled.md \
  --model gemini-2.5-pro --provider google --lang id --secret my-signing-key
```

Verify the labeled file (exits `0` if valid and untampered, `2` otherwise):

```bash
python -m ai_watermark verify article.labeled.md --secret my-signing-key --json
```

Pipe text from stdin:

```bash
echo "Ringkasan berita otomatis oleh AI." | python -m ai_watermark label - --model gpt-4o --provider openai
```

Run the built-in end-to-end demo (Markdown + PNG + HTTP middleware):

```bash
python -m ai_watermark demo
```

### 2. Python Library & WSGI Middleware

```python
from ai_watermark import (
    ContentType,
    MiddlewareConfig,
    ProvenanceWSGIMiddleware,
    label_text,
    verify_text,
)

labeled, manifest = label_text(
    "Laporan analisis pasar kuartal ini.",
    model_name="gemini-2.5-pro",
    provider="google",
    content_type=ContentType.MARKDOWN,
    secret="komdigi-secret",
)
result = verify_text(labeled, secret="komdigi-secret")
assert result.valid is True

# Wrap any WSGI app to label AI responses automatically
config = MiddlewareConfig(model_name="gemini-2.5-pro", provider="google", secret="komdigi-secret")
wrapped_app = ProvenanceWSGIMiddleware(your_wsgi_app, config)
```

### 3. Next.js Route Wrapper (`src/app/api/label/route.ts`)

```ts
import { NextResponse } from "next/server";
import { withAIProvenance } from "@/lib/middleware";

export const POST = withAIProvenance(
  async (request: Request) => {
    const body = await request.json();
    return NextResponse.json({ text: body.content });
  },
  {
    modelName: "gemini-2.5-pro",
    provider: "google",
    language: "id",
    mode: "dual",
    secret: process.env.AI_PROVENANCE_SECRET,
  }
);
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT License — Copyright (c) 2026 Muhammad Naza Firmansyah.
