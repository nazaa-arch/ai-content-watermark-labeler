import { NextResponse } from "next/server";
import {
  type ContentType,
  type DisclosureLanguage,
  type DisclosureMode,
  type ProvenanceManifest,
  labelContent,
} from "./provenance";

export interface NextMiddlewareOptions {
  modelName: string;
  provider?: string;
  language?: DisclosureLanguage;
  mode?: DisclosureMode;
  secret?: string;
  notes?: string;
}

export function buildProvenanceHeaders(manifest: ProvenanceManifest): Record<string, string> {
  const headers: Record<string, string> = {
    "X-AI-Generated": manifest.ai_generated ? "true" : "false",
    "X-AI-Disclosure-Standard": manifest.standard,
    "X-AI-Provenance-Id": manifest.provenance_id,
    "X-AI-Model": manifest.model_name,
    "X-AI-Provider": manifest.provider,
    "X-AI-Content-SHA256": manifest.content_sha256,
    "X-AI-Generated-At": manifest.generated_at,
  };
  if (manifest.signature) {
    headers["X-AI-Signature"] = manifest.signature;
    headers["X-AI-Signature-Alg"] = manifest.signature_alg;
  }
  return headers;
}

const MIME_TO_CONTENT_TYPE: Record<string, ContentType> = {
  "text/plain": "text",
  "text/markdown": "markdown",
  "text/html": "html",
  "application/json": "json",
  "image/svg+xml": "svg",
};

/**
 * Wrap a Next.js App Router route handler so AI-generated responses automatically
 * receive embedded Komdigi disclosure labels and X-AI-* provenance headers.
 */
export function withAIProvenance(
  handler: (request: Request) => Promise<Response>,
  options: NextMiddlewareOptions
): (request: Request) => Promise<Response> {
  return async (request: Request): Promise<Response> => {
    const response = await handler(request);
    if (!response.ok) return response;

    const rawContentType = response.headers.get("content-type") ?? "text/plain";
    const baseMime = rawContentType.split(";")[0].trim().toLowerCase();
    const mappedType = MIME_TO_CONTENT_TYPE[baseMime];
    if (!mappedType || response.headers.get("x-ai-generated") === "false") {
      return response;
    }

    const bodyText = await response.text();
    const { output, manifest } = await labelContent(bodyText, {
      modelName: options.modelName,
      provider: options.provider,
      contentType: mappedType,
      mode: options.mode,
      language: options.language,
      secret: options.secret,
      notes: options.notes,
    });

    const headers = new Headers(response.headers);
    headers.delete("content-length");
    for (const [key, value] of Object.entries(buildProvenanceHeaders(manifest))) {
      headers.set(key, value);
    }

    return new NextResponse(output, {
      status: response.status,
      statusText: response.statusText,
      headers,
    });
  };
}
