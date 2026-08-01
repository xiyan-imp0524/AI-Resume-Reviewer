"use client";

import { useCallback, useEffect, useState } from "react";
import { CoverLetter, api } from "@/lib/api";

type Props = {
  analysisId: string;
};

export function CoverLetterPanel({ analysisId }: Props) {
  const [letters, setLetters] = useState<CoverLetter[]>([]);
  const [active, setActive] = useState<CoverLetter | null>(null);
  const [tone, setTone] = useState("professional");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const rows = await api.listCoverLetters(analysisId);
    setLetters(rows);
    if (rows[0] && (!active || active.id === rows[0].id)) {
      setActive(rows[0]);
      setDraft(rows[0].body || "");
    }
  }, [analysisId, active]);

  useEffect(() => {
    load().catch((err) => setError(err instanceof Error ? err.message : "Failed to load cover letters"));
  }, [analysisId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function onGenerate() {
    setBusy(true);
    setError(null);
    try {
      let letter = await api.createCoverLetter({ analysis_id: analysisId, tone });
      const started = Date.now();
      while (letter.status === "queued" || letter.status === "generating") {
        if (Date.now() - started > 5 * 60 * 1000) {
          throw new Error("Cover letter generation timed out.");
        }
        await new Promise((r) => setTimeout(r, 1200));
        letter = await api.getCoverLetter(letter.id);
      }
      if (letter.status === "failed") {
        throw new Error(letter.error_message || "Cover letter generation failed");
      }
      setActive(letter);
      setDraft(letter.body || "");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    } finally {
      setBusy(false);
    }
  }

  async function onSave() {
    if (!active) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await api.updateCoverLetter(active.id, draft);
      setActive(saved);
      setDraft(saved.body || "");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDownload(format: "pdf" | "docx") {
    if (!active) return;
    setBusy(true);
    setError(null);
    try {
      await api.downloadCoverLetter(active.id, format);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel stack">
      <h2>Cover letter</h2>
      <p className="muted" style={{ margin: 0 }}>
        Generate a tailored letter from this analysis (resume + job description), then edit and save.
      </p>
      {error && <p className="error">{error}</p>}

      <label>
        Tone
        <select value={tone} onChange={(e) => setTone(e.target.value)} disabled={busy}>
          <option value="professional">Professional</option>
          <option value="confident">Confident</option>
          <option value="concise">Concise</option>
        </select>
      </label>

      <div className="cta-row">
        <button className="btn btn-primary" type="button" disabled={busy} onClick={onGenerate}>
          {busy ? "Generating…" : "Generate cover letter"}
        </button>
        {active?.status === "completed" && (
          <>
            <button className="btn btn-secondary" type="button" disabled={busy} onClick={onSave}>
              Save edits
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              disabled={busy}
              onClick={() => onDownload("pdf")}
            >
              Download PDF
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              disabled={busy}
              onClick={() => onDownload("docx")}
            >
              Download DOCX
            </button>
          </>
        )}
      </div>

      {active && (
        <div className="stack">
          <p className="muted" style={{ margin: 0 }}>
            Status: {active.status}
            {active.model_name ? ` · ${active.model_name}` : ""}
            {active.prompt_version ? ` · ${active.prompt_version}` : ""}
          </p>
          <label>
            Letter
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={busy || active.status === "generating" || active.status === "queued"}
              style={{ minHeight: 220 }}
            />
          </label>
        </div>
      )}

      {letters.length > 1 && (
        <div className="stack">
          <h3 style={{ margin: 0 }}>Previous versions</h3>
          {letters.slice(1, 4).map((letter) => (
            <button
              key={letter.id}
              type="button"
              className="btn btn-secondary"
              style={{ justifyContent: "flex-start", textAlign: "left" }}
              onClick={() => {
                setActive(letter);
                setDraft(letter.body || "");
              }}
            >
              {letter.tone} · {letter.status} · {new Date(letter.created_at).toLocaleString()}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
