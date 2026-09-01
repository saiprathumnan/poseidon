import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const PIPE_STAGES = ["Workbook", "Extraction", "Conversion", "Validation", "Knowledge Base", "AI Ready"];

/** Animated ingestion pipeline shown while a file is being processed. */
function Pipeline({ stage }) {
  return (
    <div className="pipeline glass">
      {PIPE_STAGES.map((label, i) => (
        <span key={label} style={{ display: "contents" }}>
          {i > 0 && (
            <span className={`pipe-link${i === stage ? " flowing" : i < stage ? " filled" : ""}`} />
          )}
          <span className={`pipe-stage${i === stage ? " active" : i < stage ? " done" : ""}`}>
            <span className="pipe-dot" />
            {label}
          </span>
        </span>
      ))}
    </div>
  );
}

function Reservoir({ status }) {
  const entries = Object.values(status ?? {});
  const live = entries.filter((e) => e.ingested);
  const pct = entries.length ? Math.round((live.length / entries.length) * 100) : 0;
  const rows = live.reduce((s, e) => s + (e.rows ?? 0), 0);
  const tables = live.reduce((s, e) => s + (e.tables ?? 0), 0);

  return (
    <div className="reservoir-panel glass">
      <div className="reservoir">
        <div className="reservoir-water" style={{ height: `${Math.max(pct, 4)}%` }} />
      </div>
      <div className="reservoir-label">
        <b>Knowledge Reservoir — {pct}% charged</b>
        <span>
          {live.length
            ? `${live.length} of ${entries.length} intelligence sources are feeding the engine.`
            : "Upload your first source to begin charging Poseidon's intelligence."}
        </span>
      </div>
      <div className="reservoir-stats">
        <div><b>{rows.toLocaleString()}</b><span>Rows</span></div>
        <div><b>{tables}</b><span>Tables</span></div>
        <div><b>{live.length}</b><span>Sources</span></div>
      </div>
    </div>
  );
}

function SourceCard({ id, meta, onUpload, uploading, error }) {
  const fileRef = useRef(null);
  const live = meta.ingested;

  return (
    <div
      className={`source-card glass floaty${uploading ? " uploading" : ""}`}
      onClick={() => fileRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()}
    >
      <input
        ref={fileRef}
        type="file"
        accept=".csv,.xlsx,.xls"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onUpload(id, file);
          e.target.value = "";
        }}
      />
      <div className="source-head">
        <span className="source-name">{meta.label}</span>
        <span style={{ display: "flex", gap: 6 }}>
          {meta.critical && <span className="badge critical">Critical</span>}
          <span className={`badge ${live ? "live" : "dry"}`}>{live ? "Streaming" : "Dry"}</span>
        </span>
      </div>
      {live ? (
        <div className="source-meta">
          <span>{(meta.rows ?? 0).toLocaleString()} rows</span>
          <span>{meta.tables ?? 1} table{(meta.tables ?? 1) > 1 ? "s" : ""}</span>
        </div>
      ) : (
        <div className="source-meta"><span>No data yet</span></div>
      )}
      <div className="source-hint">
        {uploading ? "≋ Flowing into the reservoir…" : "＋ Drop in a .csv or .xlsx"}
      </div>
      {error && <div className="upload-error">{error}</div>}
    </div>
  );
}

export default function KnowledgeHub() {
  const [status, setStatus] = useState({});
  const [uploadingKey, setUploadingKey] = useState(null);
  const [pipeStage, setPipeStage] = useState(-1);
  const [errors, setErrors] = useState({});
  const [audit, setAudit] = useState([]);
  const [days, setDays] = useState(365);
  const [retentionMsg, setRetentionMsg] = useState("");
  const [loadError, setLoadError] = useState(false);

  async function refresh() {
    try {
      const [stat, log] = await Promise.all([api.getStatus(), api.getAudit(50)]);
      setStatus(stat);
      setAudit(log);
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }

  useEffect(() => { refresh(); }, []);

  async function handleUpload(key, file) {
    setUploadingKey(key);
    setErrors((e) => ({ ...e, [key]: null }));
    setPipeStage(0);

    // walk the pipeline stages while the backend works
    const walker = setInterval(
      () => setPipeStage((s) => Math.min(s + 1, PIPE_STAGES.length - 2)),
      700
    );

    try {
      await api.upload(key, file);
      clearInterval(walker);
      setPipeStage(PIPE_STAGES.length); // everything done
      await refresh();
      setTimeout(() => setPipeStage(-1), 2600);
    } catch (e) {
      clearInterval(walker);
      setPipeStage(-1);
      setErrors((prev) => ({ ...prev, [key]: e.message }));
    } finally {
      setUploadingKey(null);
    }
  }

  async function retention(execute) {
    setRetentionMsg("Scanning reservoir…");
    try {
      const res = execute ? await api.retentionExecute(days) : await api.retentionPreview(days);
      setRetentionMsg(
        `${res.dry_run ? "Preview" : "Executed"} — ${res.files_scanned} files scanned, ${res.rows_purged} non-critical rows ${res.dry_run ? "would be" : ""} purged.`
      );
      if (execute) refresh();
    } catch (e) {
      setRetentionMsg(`Failed: ${e.message}`);
    }
  }

  return (
    <div className="hub">
      <h1 className="page-title">Knowledge Hub</h1>
      <p className="page-sub">
        The control room. Every source you stream in becomes part of Poseidon's queryable intelligence.
      </p>

      {loadError && (
        <div className="upload-error" style={{ marginBottom: 20 }}>
          Engine at localhost:8420 is unreachable — start the backend to manage sources.
        </div>
      )}

      <Reservoir status={status} />

      {pipeStage >= 0 && <Pipeline stage={pipeStage} />}

      <div className="source-grid">
        {Object.entries(status).map(([key, meta]) => (
          <SourceCard
            key={key}
            id={key}
            meta={meta}
            onUpload={handleUpload}
            uploading={uploadingKey === key}
            error={errors[key]}
          />
        ))}
      </div>

      <div className="hub-lower">
        <section className="glass panel">
          <div className="panel-title">≡ Activity Ledger</div>
          <div className="ledger-list">
            {audit.length === 0 && <p className="row-note">No activity recorded yet.</p>}
            {audit.map((entry, i) => (
              <div className="ledger-row" key={i}>
                <span>
                  {entry.event === "ingest" ? "≋ Ingested" : "♻ Purged"}{" "}
                  <strong>{entry.source_file ?? entry.file ?? ""}</strong>
                  {entry.rows != null && ` — ${entry.rows} rows`}
                  {entry.rows_purged != null && ` — ${entry.rows_purged} rows`}
                </span>
                <span className="ts">{String(entry.ts ?? "").slice(0, 19).replace("T", " ")}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="glass panel">
          <div className="panel-title">♻ Retention Policy</div>
          <p style={{ fontSize: 13, color: "var(--ink-secondary)" }}>
            Purge non-critical rows older than a cutoff. Critical sources are never touched.
          </p>
          <div className="retention-controls">
            <input
              type="number"
              min="1"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              aria-label="Retention days"
            />
            <span style={{ fontSize: 13, color: "var(--ink-muted)" }}>days</span>
            <button className="btn" onClick={() => retention(false)}>Preview</button>
            <button className="btn danger" onClick={() => retention(true)}>Execute</button>
          </div>
          {retentionMsg && <p className="retention-result">{retentionMsg}</p>}
        </section>
      </div>
    </div>
  );
}
