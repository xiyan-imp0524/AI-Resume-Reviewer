"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ImprovedResumeResponse,
  RewriteResponse,
  RewriteSection,
  RewriteWorkspace,
  api,
} from "@/lib/api";

type Props = {
  analysisId: string;
};

export function RewriteWorkspacePanel({ analysisId }: Props) {
  const [workspace, setWorkspace] = useState<RewriteWorkspace | null>(null);
  const [improved, setImproved] = useState<ImprovedResumeResponse | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeProposal, setActiveProposal] = useState<RewriteResponse | null>(null);

  const load = useCallback(async () => {
    const [ws, imp] = await Promise.all([
      api.getRewriteWorkspace(analysisId),
      api.getImprovedResume(analysisId),
    ]);
    setWorkspace(ws);
    setImproved(imp);
    if (!selectedKey && ws.sections.length > 0) {
      setSelectedKey(ws.sections[0].section_key);
    }
  }, [analysisId, selectedKey]);

  useEffect(() => {
    load().catch((err) => setError(err instanceof Error ? err.message : "Failed to load workspace"));
  }, [load]);

  const selected: RewriteSection | undefined = workspace?.sections.find((s) => s.section_key === selectedKey);

  async function onPropose() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const proposal = await api.rewrite({
        analysis_id: analysisId,
        section_type: selected.section_type,
        original_text: selected.original_text,
        section_key: selected.section_key,
        label: selected.label,
        instruction: "Add measurable impact and stronger action verbs",
      });
      setActiveProposal(proposal);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rewrite failed");
    } finally {
      setBusy(false);
    }
  }

  async function onAccept(id: string) {
    setBusy(true);
    setError(null);
    try {
      await api.acceptRewrite(id);
      setActiveProposal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Accept failed");
    } finally {
      setBusy(false);
    }
  }

  async function onReject(id: string) {
    setBusy(true);
    setError(null);
    try {
      await api.rejectRewrite(id);
      setActiveProposal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDownloadResume(format: "pdf" | "docx") {
    setBusy(true);
    setError(null);
    try {
      await api.downloadImprovedResume(analysisId, format);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    } finally {
      setBusy(false);
    }
  }

  const pending = (workspace?.proposals || []).filter((p) => p.status === "proposed");
  const accepted = (workspace?.proposals || []).filter((p) => p.status === "accepted");

  return (
    <section className="panel stack">
      <h2>Rewrite workspace</h2>
      <p className="muted" style={{ margin: 0 }}>
        Improve one section at a time. Accept to apply into your improved resume version
        {improved ? ` (v${improved.version_number})` : ""}.
      </p>
      {error && <p className="error">{error}</p>}

      {improved && (
        <div className="cta-row">
          <button
            className="btn btn-secondary"
            type="button"
            disabled={busy}
            onClick={() => onDownloadResume("pdf")}
          >
            Download improved resume (PDF)
          </button>
          <button
            className="btn btn-secondary"
            type="button"
            disabled={busy}
            onClick={() => onDownloadResume("docx")}
          >
            Download improved resume (DOCX)
          </button>
        </div>
      )}
      {!workspace || workspace.sections.length === 0 ? (
        <p className="muted">
          No structured sections yet. Re-run analysis so the resume can be parsed into summary,
          experience bullets, and projects.
        </p>
      ) : (
        <div className="grid-2">
          <div className="stack">
            <h3 style={{ margin: 0 }}>Sections</h3>
            <div className="stack">
              {workspace.sections.map((s) => (
                <button
                  key={s.section_key}
                  type="button"
                  className="btn btn-secondary"
                  style={{
                    justifyContent: "flex-start",
                    textAlign: "left",
                    opacity: selectedKey === s.section_key ? 1 : 0.75,
                    boxShadow:
                      selectedKey === s.section_key ? "inset 0 0 0 2px var(--accent)" : undefined,
                  }}
                  onClick={() => {
                    setSelectedKey(s.section_key);
                    setActiveProposal(null);
                  }}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          <div className="stack">
            {selected && (
              <>
                <h3 style={{ margin: 0 }}>{selected.label}</h3>
                <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{selected.original_text}</pre>
                <button className="btn btn-primary" type="button" disabled={busy} onClick={onPropose}>
                  {busy ? "Generating…" : "Generate rewrite"}
                </button>
              </>
            )}

            {activeProposal && activeProposal.status === "proposed" && (
              <div className="stack">
                <div className="before-after">
                  <div>
                    <p className="muted">Before</p>
                    <pre>{activeProposal.original_text}</pre>
                  </div>
                  <div>
                    <p className="muted">After</p>
                    <pre>{activeProposal.rewritten_text}</pre>
                  </div>
                </div>
                <div className="cta-row">
                  <button
                    className="btn btn-primary"
                    type="button"
                    disabled={busy}
                    onClick={() => onAccept(activeProposal.id)}
                  >
                    Accept
                  </button>
                  <button
                    className="btn btn-secondary"
                    type="button"
                    disabled={busy}
                    onClick={() => onReject(activeProposal.id)}
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            {pending.length > 0 && !activeProposal && (
              <div className="stack">
                <h3 style={{ margin: 0 }}>Pending proposals</h3>
                {pending.map((p) => (
                  <div key={p.id} className="rec important stack">
                    <strong>{p.label || p.section_type}</strong>
                    <div className="before-after">
                      <pre>{p.original_text}</pre>
                      <pre>{p.rewritten_text}</pre>
                    </div>
                    <div className="cta-row">
                      <button className="btn btn-primary" type="button" disabled={busy} onClick={() => onAccept(p.id)}>
                        Accept
                      </button>
                      <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => onReject(p.id)}>
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {accepted.length > 0 && (
              <div className="stack">
                <h3 style={{ margin: 0 }}>Accepted ({accepted.length})</h3>
                {accepted.slice(0, 5).map((p) => (
                  <div key={p.id} className="rec optional">
                    <strong>{p.label || p.section_type}</strong>
                    <div className="muted" style={{ marginTop: "0.35rem" }}>
                      {p.rewritten_text}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
