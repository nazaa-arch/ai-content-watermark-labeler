export type ContentType = "text" | "markdown" | "html" | "json" | "svg";
export type DisclosureMode = "dual" | "visible" | "embedded";
export type DisclosureLanguage = "id" | "en";

export const KOMDIGI_STANDARD = "Komdigi-AI-Label-v1" as const;

export interface ProvenanceManifest {
  provenance_id: string;
  content_type: ContentType;
  content_sha256: string;
  model_name: string;
  provider: string;
  ai_generated: boolean;
  generator_id: string;
  disclosure_mode: DisclosureMode;
  language: DisclosureLanguage;
  standard: typeof KOMDIGI_STANDARD;
  generated_at: string;
  disclosure_label: string;
  notes: string;
  signature: string;
  signature_alg: string;
}

export interface VerificationResult {
  valid: boolean;
  ai_generated_detected: boolean;
  disclosure_found: boolean;
  metadata_found: boolean;
  watermark_found: boolean;
  signature_valid: boolean | null;
  content_hash_match: boolean | null;
  manifest: ProvenanceManifest | null;
  warnings: string[];
  errors: string[];
}

export interface LabelOptions {
  modelName: string;
  provider?: string;
  contentType?: ContentType;
  mode?: DisclosureMode;
  language?: DisclosureLanguage;
  secret?: string;
  notes?: string;
}

const ZW_START = "\u200d\ufeff";
const ZW_END = "\ufeff\u200d";
const ZW_ZERO = "\u200b";
const ZW_ONE = "\u200c";
const ZW_REGEX = /\u200d\ufeff([\u200b\u200c]+)\ufeff\u200d/;
const COMMENT_MANIFEST_REGEX = /\n?<!--\s*ai-provenance:(\{.*?\})\s*-->/s;
const TEXT_BANNER_REGEX =
  /^\[(?:Label Konten AI|AI Content Label) — Komdigi\].*?\n\[Provenance: [^\]]+\]\n\n/s;
const MD_BANNER_REGEX =
  /^> \*\*\[(?:Label Konten AI|AI Content Label) — Komdigi\].*?\*\*\n> \*Provenance ID: `[^`]+` · Standard: `[^`]+`\*\n\n/s;
const HTML_META_REGEX =
  /\n?<meta name="ai-(?:generated|provenance-id|disclosure-standard)" content="[^"]*">/gi;
const HTML_SCRIPT_REGEX =
  /\n?<script type="application\/json" id="ai-provenance-manifest">(.*?)<\/script>/is;
const HTML_ASIDE_REGEX =
  /\n?<aside class="ai-komdigi-disclosure" data-ai-provenance="[^"]*" role="note">.*?<\/aside>/is;
const SVG_METADATA_REGEX =
  /\n?\s*<metadata id="ai-provenance-metadata">.*?<\/metadata>/s;
const SVG_BADGE_REGEX = /\n?\s*<g id="ai-komdigi-badge"[^>]*>.*?<\/g>/s;
const SVG_PROVENANCE_JSON_REGEX = /<ai:provenance[^>]*>(.*?)<\/ai:provenance>/s;

export function buildDisclosureLabel(
  modelName: string,
  provider = "unknown",
  language: DisclosureLanguage = "id"
): string {
  if (language === "en") {
    return `[AI Content Label — Komdigi] This content was generated or modified using AI (${modelName} via ${provider}).`;
  }
  return `[Label Konten AI — Komdigi] Konten ini dihasilkan atau dimodifikasi menggunakan AI (${modelName} oleh ${provider}).`;
}

export function canonicalJson(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalJson(item)).join(",")}]`;
  }
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys
    .map((key) => `${JSON.stringify(key)}:${canonicalJson(obj[key])}`)
    .join(",")}}`;
}

function bytesToHex(buffer: ArrayBuffer): string {
  return Array.from(new Uint8Array(buffer))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function sha256Hex(input: string): Promise<string> {
  const bytes = new TextEncoder().encode(input);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  return bytesToHex(digest);
}

export async function signHmacSha256(payload: string, secret: string): Promise<string> {
  const enc = new TextEncoder();
  const key = await globalThis.crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await globalThis.crypto.subtle.sign("HMAC", key, enc.encode(payload));
  return bytesToHex(sig);
}

function constantTimeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

export function encodeZeroWidthWatermark(
  provenanceId: string,
  contentSha256: string
): string {
  const raw = new TextEncoder().encode(`AIWM1:${provenanceId}:${contentSha256.slice(0, 12)}`);
  let bits = "";
  for (const byte of raw) {
    bits += byte.toString(2).padStart(8, "0");
  }
  const encoded = Array.from(bits)
    .map((bit) => (bit === "0" ? ZW_ZERO : ZW_ONE))
    .join("");
  return `${ZW_START}${encoded}${ZW_END}`;
}

export function decodeZeroWidthWatermark(
  text: string
): { version: string; provenance_id: string; content_sha256_prefix: string } | null {
  const match = ZW_REGEX.exec(text);
  if (!match) return null;
  const bits = Array.from(match[1])
    .map((ch) => (ch === ZW_ZERO ? "0" : "1"))
    .join("");
  if (bits.length % 8 !== 0) return null;
  const bytes = new Uint8Array(bits.length / 8);
  for (let i = 0; i < bits.length; i += 8) {
    bytes[i / 8] = Number.parseInt(bits.slice(i, i + 8), 2);
  }
  try {
    const decoded = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    if (!decoded.startsWith("AIWM1:")) return null;
    const parts = decoded.split(":");
    if (parts.length !== 3) return null;
    return {
      version: parts[0],
      provenance_id: parts[1],
      content_sha256_prefix: parts[2],
    };
  } catch {
    return null;
  }
}

export function stripLabelsFromText(content: string, contentType: ContentType): string {
  if (contentType === "json") {
    const parsed = JSON.parse(content) as Record<string, unknown>;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const clean: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(parsed)) {
        if (k !== "_ai_provenance") clean[k] = v;
      }
      return canonicalJson(clean);
    }
    return canonicalJson(parsed);
  }
  if (contentType === "svg") {
    return content.replace(SVG_METADATA_REGEX, "").replace(SVG_BADGE_REGEX, "");
  }
  let cleaned = content.replace(ZW_REGEX, "");
  if (contentType === "html") {
    cleaned = cleaned
      .replace(HTML_META_REGEX, "")
      .replace(HTML_SCRIPT_REGEX, "")
      .replace(HTML_ASIDE_REGEX, "");
    return cleaned;
  }
  return cleaned
    .replace(COMMENT_MANIFEST_REGEX, "")
    .replace(MD_BANNER_REGEX, "")
    .replace(TEXT_BANNER_REGEX, "");
}

function escapeHtml(raw: string): string {
  return raw
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export async function labelContent(
  content: string,
  options: LabelOptions
): Promise<{ output: string; manifest: ProvenanceManifest }> {
  const contentType = options.contentType ?? "text";
  const mode = options.mode ?? "dual";
  const language = options.language ?? "id";
  const provider = options.provider || "unknown";
  const secret = options.secret || "";

  const cleanBody =
    contentType === "json"
      ? (() => {
          const parsed = JSON.parse(content) as unknown;
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
            const cleanObj: Record<string, unknown> = {};
            for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
              if (k !== "_ai_provenance") cleanObj[k] = v;
            }
            return canonicalJson(cleanObj);
          }
          return canonicalJson({ data: parsed });
        })()
      : stripLabelsFromText(content, contentType);

  const contentSha256 = await sha256Hex(cleanBody);
  const manifestWithoutSig: Omit<ProvenanceManifest, "signature"> = {
    provenance_id: globalThis.crypto.randomUUID(),
    content_type: contentType,
    content_sha256: contentSha256,
    model_name: options.modelName,
    provider,
    ai_generated: true,
    generator_id: "ai-content-watermark-labeler",
    disclosure_mode: mode,
    language,
    standard: KOMDIGI_STANDARD,
    generated_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    disclosure_label: buildDisclosureLabel(options.modelName, provider, language),
    notes: options.notes || "",
    signature_alg: secret ? "HMAC-SHA256" : "unsigned",
  };

  const signature = secret
    ? await signHmacSha256(canonicalJson(manifestWithoutSig), secret)
    : "";

  const manifest: ProvenanceManifest = {
    ...manifestWithoutSig,
    signature,
  };
  const manifestJson = canonicalJson(manifest);
  const zw = encodeZeroWidthWatermark(manifest.provenance_id, manifest.content_sha256);

  if (contentType === "json") {
    const cleanObj = JSON.parse(cleanBody) as Record<string, unknown>;
    const wrapped = { ...cleanObj, _ai_provenance: manifest };
    return { output: JSON.stringify(wrapped, null, 2), manifest };
  }

  if (contentType === "svg") {
    const closeIdx = cleanBody.toLowerCase().lastIndexOf("</svg>");
    if (closeIdx === -1) {
      throw new Error("Invalid SVG: missing </svg> closing tag.");
    }
    const meta = `\n  <metadata id="ai-provenance-metadata"><ai:provenance xmlns:ai="https://komdigi.go.id/ns/ai-provenance">${manifestJson}</ai:provenance></metadata>`;
    const badgeLabel = language === "en" ? "AI · Komdigi" : "Konten AI · Komdigi";
    const badge =
      mode === "dual" || mode === "visible"
        ? `\n  <g id="ai-komdigi-badge" data-provenance-id="${manifest.provenance_id}"><rect x="8" y="8" width="142" height="24" rx="4" fill="#0f172a" fill-opacity="0.82"/><text x="16" y="24" font-family="sans-serif" font-size="11" fill="#f8fafc">${badgeLabel}</text></g>`
        : "";
    const output = `${cleanBody.slice(0, closeIdx)}${meta}${badge}${cleanBody.slice(closeIdx)}`;
    return { output, manifest };
  }

  if (contentType === "html") {
    let result = cleanBody;
    if (mode === "dual" || mode === "embedded") {
      const metaBlock =
        `\n<meta name="ai-generated" content="true">` +
        `\n<meta name="ai-provenance-id" content="${escapeHtml(manifest.provenance_id)}">` +
        `\n<meta name="ai-disclosure-standard" content="${escapeHtml(manifest.standard)}">` +
        `\n<script type="application/json" id="ai-provenance-manifest">${manifestJson}</script>`;
      const headIdx = result.toLowerCase().indexOf("</head>");
      result =
        headIdx !== -1
          ? `${result.slice(0, headIdx)}${metaBlock}${result.slice(headIdx)}`
          : `${metaBlock.trimStart()}${result}`;
    }
    if (mode === "dual" || mode === "visible") {
      const aside = `\n<aside class="ai-komdigi-disclosure" data-ai-provenance="${escapeHtml(manifest.provenance_id)}" role="note">${escapeHtml(manifest.disclosure_label)}</aside>`;
      const bodyIdx = result.toLowerCase().indexOf("</body>");
      result =
        bodyIdx !== -1
          ? `${result.slice(0, bodyIdx)}${aside}${result.slice(bodyIdx)}`
          : `${result}${aside}`;
    }
    if (mode === "dual" || mode === "embedded") {
      result += zw;
    }
    return { output: result, manifest };
  }

  let result = cleanBody;
  if (mode === "dual" || mode === "visible") {
    const banner =
      contentType === "markdown"
        ? `> **${manifest.disclosure_label}**\n> *Provenance ID: \`${manifest.provenance_id}\` · Standard: \`${manifest.standard}\`*\n\n`
        : `${manifest.disclosure_label}\n[Provenance: ${manifest.provenance_id} | ${manifest.standard}]\n\n`;
    result = banner + result;
  }
  if (mode === "dual" || mode === "embedded") {
    result = `${result}\n<!-- ai-provenance:${manifestJson} -->${zw}`;
  }
  return { output: result, manifest };
}

export async function verifyContent(
  content: string,
  contentType: ContentType,
  secret = ""
): Promise<VerificationResult> {
  const warnings: string[] = [];
  const errors: string[] = [];
  const zwPayload = decodeZeroWidthWatermark(content);
  const watermarkFound = zwPayload !== null || contentType === "svg";

  let manifest: ProvenanceManifest | null = null;
  let disclosureFound = false;
  let metadataFound = false;
  let actualHash = "";

  if (contentType === "json") {
    try {
      const parsed = JSON.parse(content) as Record<string, unknown>;
      if (parsed && typeof parsed._ai_provenance === "object" && parsed._ai_provenance !== null) {
        manifest = parsed._ai_provenance as ProvenanceManifest;
        metadataFound = true;
        disclosureFound = Boolean(manifest.disclosure_label);
        actualHash = await sha256Hex(stripLabelsFromText(content, "json"));
      }
    } catch (err) {
      errors.push(`Invalid JSON payload: ${String(err)}`);
    }
  } else if (contentType === "svg") {
    disclosureFound = SVG_BADGE_REGEX.test(content);
    const match = SVG_PROVENANCE_JSON_REGEX.exec(content);
    if (match) {
      metadataFound = true;
      manifest = JSON.parse(match[1]) as ProvenanceManifest;
    }
    actualHash = await sha256Hex(stripLabelsFromText(content, "svg"));
  } else if (contentType === "html") {
    disclosureFound = HTML_ASIDE_REGEX.test(content);
    const match = HTML_SCRIPT_REGEX.exec(content);
    if (match) {
      metadataFound = true;
      manifest = JSON.parse(match[1]) as ProvenanceManifest;
    }
    actualHash = await sha256Hex(stripLabelsFromText(content, "html"));
  } else {
    disclosureFound = TEXT_BANNER_REGEX.test(content) || MD_BANNER_REGEX.test(content);
    const match = COMMENT_MANIFEST_REGEX.exec(content);
    if (match) {
      metadataFound = true;
      manifest = JSON.parse(match[1]) as ProvenanceManifest;
    }
    actualHash = await sha256Hex(stripLabelsFromText(content, contentType));
  }

  let contentHashMatch: boolean | null = null;
  if (manifest) {
    contentHashMatch = actualHash === manifest.content_sha256;
    if (!contentHashMatch) {
      errors.push("Content hash mismatch: payload was modified after labeling.");
    }
    if (zwPayload && zwPayload.provenance_id !== manifest.provenance_id) {
      errors.push("Zero-width watermark provenance ID mismatch.");
    }
  } else {
    errors.push("No AI provenance manifest found.");
  }

  let signatureValid: boolean | null = null;
  if (manifest && secret) {
    const { signature, ...unsigned } = manifest;
    const expected = await signHmacSha256(canonicalJson(unsigned), secret);
    signatureValid = Boolean(signature) && constantTimeEqual(signature, expected);
    if (!signatureValid) {
      errors.push("HMAC signature verification failed.");
    }
  } else if (manifest?.signature) {
    warnings.push("Manifest is signed, but no verification secret was provided.");
  }

  const aiDetected =
    Boolean(manifest?.ai_generated) || disclosureFound || metadataFound || zwPayload !== null;

  return {
    valid:
      errors.length === 0 &&
      manifest !== null &&
      contentHashMatch === true &&
      signatureValid !== false,
    ai_generated_detected: aiDetected,
    disclosure_found: disclosureFound,
    metadata_found: metadataFound,
    watermark_found: zwPayload !== null || (contentType === "svg" && metadataFound),
    signature_valid: signatureValid,
    content_hash_match: contentHashMatch,
    manifest,
    warnings,
    errors,
  };
}
