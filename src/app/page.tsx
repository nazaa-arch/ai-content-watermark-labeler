"use client";

import { FormEvent, useId, useState } from "react";
import {
  type ContentType,
  type DisclosureLanguage,
  type DisclosureMode,
  type ProvenanceManifest,
  type VerificationResult,
  KOMDIGI_STANDARD,
  labelContent,
  verifyContent,
} from "@/lib/provenance";

const SAMPLE_TEXT =
  "Siaran Pers: Pemanfaatan kecerdasan artifisial generatif di layanan publik harus disertai pelabelan transparan dan rekam jejak asal-usul konten.";

export default function HomePage() {
  const formTitleId = useId();
  const verifyTitleId = useId();

  const [rawContent, setRawContent] = useState(SAMPLE_TEXT);
  const [contentType, setContentType] = useState<ContentType>("markdown");
  const [mode, setMode] = useState<DisclosureMode>("dual");
  const [language, setLanguage] = useState<DisclosureLanguage>("id");
  const [modelName, setModelName] = useState("gemini-2.5-pro");
  const [provider, setProvider] = useState("google");
  const [secret, setSecret] = useState("komdigi-demo-secret");

  const [labeledOutput, setLabeledOutput] = useState("");
  const [manifest, setManifest] = useState<ProvenanceManifest | null>(null);
  const [verifyTarget, setVerifyTarget] = useState("");
  const [verifyResult, setVerifyResult] = useState<VerificationResult | null>(null);
  const [statusMessage, setStatusMessage] = useState("");

  async function handleLabelSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const { output, manifest: generatedManifest } = await labelContent(rawContent, {
        modelName: modelName.trim() || "unknown-model",
        provider: provider.trim() || "unknown",
        contentType,
        mode,
        language,
        secret,
      });
      setLabeledOutput(output);
      setManifest(generatedManifest);
      setVerifyTarget(output);
      setStatusMessage(
        `Label berhasil disematkan (${generatedManifest.provenance_id}) sesuai standar ${KOMDIGI_STANDARD}.`
      );
    } catch (error) {
      setStatusMessage(`Gagal memproses konten: ${String(error)}`);
    }
  }

  async function handleVerifySubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const result = await verifyContent(verifyTarget, contentType, secret);
      setVerifyResult(result);
    } catch (error) {
      setVerifyResult({
        valid: false,
        ai_generated_detected: false,
        disclosure_found: false,
        metadata_found: false,
        watermark_found: false,
        signature_valid: null,
        content_hash_match: null,
        manifest: null,
        warnings: [],
        errors: [String(error)],
      });
    }
  }

  return (
    <>
      <header className="header">
        <div className="header-inner">
          <div>
            <strong>AI Content Watermark &amp; Provenance Labeler</strong>
            <div className="hint">
              Middleware &amp; pelabelan otomatis konten AI selaras pedoman Komdigi
            </div>
          </div>
          <span className="badge">{KOMDIGI_STANDARD}</span>
        </div>
      </header>

      <main id="main-content" className="container" tabIndex={-1}>
        <h1>Pelabelan &amp; Verifikasi Provenance Konten AI</h1>
        <p className="hint">
          Sematkan label keterbukaan (Bahasa Indonesia / Inggris), metadata provenance
          terstruktur, tanda tangan HMAC-SHA256, dan watermark zero-width Unicode ke
          dalam teks, Markdown, HTML, JSON, atau SVG.
        </p>

        <div className="grid">
          <section className="card" aria-labelledby={formTitleId}>
            <h2 id={formTitleId}>1. Sematkan Label &amp; Watermark</h2>
            <form onSubmit={handleLabelSubmit} aria-labelledby={formTitleId}>
              <div className="field">
                <label htmlFor="raw-content">Konten keluaran AI</label>
                <span id="raw-content-hint" className="hint">
                  Masukkan teks, Markdown, HTML, JSON, atau SVG yang akan diberi label.
                </span>
                <textarea
                  id="raw-content"
                  name="rawContent"
                  aria-describedby="raw-content-hint"
                  value={rawContent}
                  onChange={(e) => setRawContent(e.target.value)}
                  required
                />
              </div>

              <div className="field-row">
                <div className="field">
                  <label htmlFor="content-type">Format konten</label>
                  <select
                    id="content-type"
                    name="contentType"
                    value={contentType}
                    onChange={(e) => setContentType(e.target.value as ContentType)}
                  >
                    <option value="text">Plain Text</option>
                    <option value="markdown">Markdown</option>
                    <option value="html">HTML</option>
                    <option value="json">JSON</option>
                    <option value="svg">SVG</option>
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="disclosure-mode">Mode pelabelan</label>
                  <select
                    id="disclosure-mode"
                    name="mode"
                    value={mode}
                    onChange={(e) => setMode(e.target.value as DisclosureMode)}
                  >
                    <option value="dual">Dual (Label + Watermark)</option>
                    <option value="visible">Visible only</option>
                    <option value="embedded">Embedded metadata only</option>
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="disclosure-lang">Bahasa label</label>
                  <select
                    id="disclosure-lang"
                    name="language"
                    value={language}
                    onChange={(e) => setLanguage(e.target.value as DisclosureLanguage)}
                  >
                    <option value="id">Indonesia (id)</option>
                    <option value="en">English (en)</option>
                  </select>
                </div>
              </div>

              <div className="field-row">
                <div className="field">
                  <label htmlFor="model-name">Nama model AI</label>
                  <input
                    id="model-name"
                    name="modelName"
                    type="text"
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    required
                  />
                </div>

                <div className="field">
                  <label htmlFor="provider-name">Penyedia (provider)</label>
                  <input
                    id="provider-name"
                    name="provider"
                    type="text"
                    value={provider}
                    onChange={(e) => setProvider(e.target.value)}
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                  />
                </div>
              </div>

              <div className="field">
                <label htmlFor="hmac-secret">Kunci HMAC-SHA256 (opsional)</label>
                <span id="secret-hint" className="hint">
                  Digunakan untuk menandatangani dan memverifikasi integritas manifest.
                </span>
                <input
                  id="hmac-secret"
                  name="secret"
                  type="text"
                  aria-describedby="secret-hint"
                  value={secret}
                  onChange={(e) => setSecret(e.target.value)}
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                />
              </div>

              <div className="actions">
                <button type="submit" className="btn-primary">
                  Terapkan Label Provenance
                </button>
              </div>
            </form>

            {statusMessage && (
              <div className="status-box status-ok" role="status" aria-live="polite">
                {statusMessage}
              </div>
            )}

            {manifest && (
              <div>
                <h3>Manifest Provenance</h3>
                <pre className="code-block">{JSON.stringify(manifest, null, 2)}</pre>
              </div>
            )}
          </section>

          <section className="card" aria-labelledby={verifyTitleId}>
            <h2 id={verifyTitleId}>2. Verifikasi &amp; Deteksi Tampering</h2>
            <form onSubmit={handleVerifySubmit} aria-labelledby={verifyTitleId}>
              <div className="field">
                <label htmlFor="verify-target">Konten berlabel untuk diperiksa</label>
                <span id="verify-hint" className="hint">
                  Ubah satu kata pada konten di bawah untuk menguji deteksi tampering.
                </span>
                <textarea
                  id="verify-target"
                  name="verifyTarget"
                  aria-describedby="verify-hint"
                  value={verifyTarget}
                  onChange={(e) => setVerifyTarget(e.target.value)}
                  required
                />
              </div>

              <div className="actions">
                <button type="submit" className="btn-primary">
                  Verifikasi Integritas
                </button>
                {labeledOutput && (
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setVerifyTarget(labeledOutput)}
                  >
                    Muat Ulang Output Terakhir
                  </button>
                )}
              </div>
            </form>

            {verifyResult && (
              <div
                className={`status-box ${verifyResult.valid ? "status-ok" : "status-err"}`}
                role="status"
                aria-live="polite"
              >
                <strong>
                  Status: {verifyResult.valid ? "VALID & TERVERIFIKASI" : "TIDAK VALID / TERINDIKASI MODIFIKASI"}
                </strong>
                <ul>
                  <li>Konten AI terdeteksi: {String(verifyResult.ai_generated_detected)}</li>
                  <li>Label keterbukaan ditemukan: {String(verifyResult.disclosure_found)}</li>
                  <li>Metadata provenance ditemukan: {String(verifyResult.metadata_found)}</li>
                  <li>Watermark zero-width ditemukan: {String(verifyResult.watermark_found)}</li>
                  <li>Hash konten cocok: {String(verifyResult.content_hash_match)}</li>
                  <li>Tanda tangan HMAC valid: {String(verifyResult.signature_valid)}</li>
                </ul>
                {verifyResult.errors.length > 0 && (
                  <p>Error: {verifyResult.errors.join("; ")}</p>
                )}
              </div>
            )}
          </section>
        </div>
      </main>

      <footer className="footer">
        ai-content-watermark-labeler · Komdigi-AI-Label-v1 · MIT License
      </footer>
    </>
  );
}
