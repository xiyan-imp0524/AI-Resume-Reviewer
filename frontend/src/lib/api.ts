const API_URL = typeof window === "undefined"
  ? process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
  : ""; // browser: same-origin via Next.js rewrite → cookies work

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return res.json() as Promise<T>;
}

async function downloadBlob(path: string, fallbackName: string): Promise<void> {
  const res = await fetch(`${API_URL}${path}`, { credentials: "include" });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : "Download failed");
  }
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = /filename="?([^"]+)"?/i.exec(disposition);
  const filename = match?.[1] || fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export type HealthResponse = {
  status: string;
  app: string;
  llm_provider: string;
  storage_backend: string;
  disclaimer: string;
};

export type ResumeUploadResponse = {
  id: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  extracted_text_preview: string;
  created_at: string;
};

export type JobDescriptionResponse = {
  id: string;
  title?: string | null;
  raw_text: string;
  created_at: string;
};

export type Recommendation = {
  id: string;
  priority: "critical" | "important" | "optional";
  section: string;
  message: string;
};

export type CategoryScores = {
  content_quality: number;
  job_relevance: number;
  achievements: number;
  skills_match: number;
  readability: number;
  ats_compatibility: number;
  overall_score: number;
  job_match_score: number;
  ats_score: number;
};

export type AnalysisResponse = {
  id: string;
  status: string;
  resume_id: string;
  job_description_id?: string | null;
  target_role?: string | null;
  experience_level?: string | null;
  model_name?: string | null;
  progress_message?: string | null;
  progress_pct?: number;
  job_id?: string | null;
  scores?: CategoryScores | null;
  strengths: string[];
  weaknesses: string[];
  missing_keywords: string[];
  matched_skills: string[];
  recommendations: Recommendation[];
  disclaimer: string;
  created_at: string;
  completed_at?: string | null;
  error_message?: string | null;
};

export type AnalysisSummary = {
  id: string;
  status: string;
  target_role?: string | null;
  overall_score?: number | null;
  job_match_score?: number | null;
  ats_score?: number | null;
  created_at: string;
};

export type RewriteResponse = {
  id: string;
  analysis_run_id: string;
  section_type: string;
  section_key?: string | null;
  label?: string | null;
  status: string;
  original_text: string;
  rewritten_text: string;
  instruction?: string | null;
  created_at: string;
  decided_at?: string | null;
};

export type RewriteSection = {
  section_key: string;
  section_type: string;
  label: string;
  original_text: string;
};

export type RewriteWorkspace = {
  analysis_id: string;
  version_id: string;
  version_number: number;
  sections: RewriteSection[];
  proposals: RewriteResponse[];
  structured_data: Record<string, unknown>;
};

export type ImprovedResumeResponse = {
  version_id: string;
  analysis_id: string;
  version_number: number;
  label: string;
  structured_data: Record<string, unknown>;
  updated_at: string;
};

export type ExportResponse = {
  analysis_id: string;
  markdown: string;
  disclaimer: string;
};

export type CoverLetter = {
  id: string;
  analysis_run_id: string;
  status: string;
  tone: string;
  body?: string | null;
  prompt_version?: string | null;
  model_name?: string | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
};

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ResumeUploadResponse>("/api/resumes/upload", { method: "POST", body: form });
  },
  deleteResume: (id: string) =>
    request<{ message: string }>(`/api/resumes/${id}`, { method: "DELETE" }),
  createJobDescription: (raw_text: string, title?: string) =>
    request<JobDescriptionResponse>("/api/job-descriptions", {
      method: "POST",
      body: JSON.stringify({ raw_text, title }),
    }),
  createAnalysis: (payload: {
    resume_id: string;
    job_description_id?: string;
    target_role?: string;
    experience_level?: string;
  }) =>
    request<AnalysisResponse>("/api/analyses", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAnalysis: (id: string) => request<AnalysisResponse>(`/api/analyses/${id}`),
  listAnalyses: () => request<AnalysisSummary[]>("/api/analyses"),
  exportAnalysis: (id: string) => request<ExportResponse>(`/api/analyses/${id}/export?format=md`),
  downloadAnalysisExport: (id: string, format: "pdf" | "docx") =>
    downloadBlob(`/api/analyses/${id}/export?format=${format}`, `resume-signal-report-${id}.${format}`),
  downloadImprovedResume: (id: string, format: "pdf" | "docx") =>
    downloadBlob(
      `/api/analyses/${id}/improved-resume/export?format=${format}`,
      `improved-resume-${id}.${format}`,
    ),
  getRewriteWorkspace: (analysisId: string) =>
    request<RewriteWorkspace>(`/api/analyses/${analysisId}/rewrite-workspace`),
  getImprovedResume: (analysisId: string) =>
    request<ImprovedResumeResponse>(`/api/analyses/${analysisId}/improved-resume`),
  rewrite: (payload: {
    analysis_id: string;
    section_type: string;
    original_text: string;
    instruction?: string;
    section_key?: string;
    label?: string;
  }) =>
    request<RewriteResponse>("/api/rewrites", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  acceptRewrite: (id: string) =>
    request<RewriteResponse>(`/api/rewrites/${id}/accept`, { method: "POST" }),
  rejectRewrite: (id: string) =>
    request<RewriteResponse>(`/api/rewrites/${id}/reject`, { method: "POST" }),
  createCoverLetter: (payload: { analysis_id: string; tone?: string }) =>
    request<CoverLetter>("/api/cover-letters", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCoverLetter: (id: string) => request<CoverLetter>(`/api/cover-letters/${id}`),
  listCoverLetters: (analysisId: string) =>
    request<CoverLetter[]>(`/api/analyses/${analysisId}/cover-letters`),
  updateCoverLetter: (id: string, body: string) =>
    request<CoverLetter>(`/api/cover-letters/${id}`, {
      method: "PUT",
      body: JSON.stringify({ body }),
    }),
  downloadCoverLetter: (id: string, format: "pdf" | "docx") =>
    downloadBlob(`/api/cover-letters/${id}/export?format=${format}`, `cover-letter-${id}.${format}`),
};

export { API_URL };
