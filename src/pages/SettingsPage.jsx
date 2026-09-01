import { useEffect, useState } from "react";
import { api } from "../api.js";

/* ============================================================
   SettingsPage — Data Providers configuration.
   Lists providers from GET /api/providers and toggles them via
   POST /api/providers. Premium empty-state aesthetic preserved.
   ============================================================ */

const STATUS_BADGE = {
  ok: { cls: "live", label: "Live" },
  degraded: { cls: "critical", label: "Degraded" },
  disabled: { cls: "dry", label: "Disabled" },
};

const AI_BADGE = {
  online: { cls: "live", label: "Online" },
  model_missing: { cls: "critical", label: "Model Missing" },
  timeout: { cls: "critical", label: "Timeout" },
  offline: { cls: "dry", label: "Offline" },
};

function AiEngineStatus() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState(null);

  async function load() {
    try {
      const res = await api.getHealth();
      setHealth(res);
      setError(null);
    } catch (e) {
      setError(e.message || "Failed to reach the backend.");
    }
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, []);

  const ai = health?.ai;
  const badge = AI_BADGE[ai?.status] ?? AI_BADGE.offline;

  return (
    <section className="glass panel span-12" style={{ marginBottom: 24 }}>
      <div className="panel-title">🧠 AI Copilot Engine</div>
      {error && (
        <div className="basin-error">
          <p className="msg-error">Backend at localhost:8420 is unreachable — {error}</p>
          <button className="chip" onClick={load}><span className="dot" />Retry</button>
        </div>
      )}
      {!error && !health && <div className="basin-skeleton"><div className="skeleton skeleton-block" /></div>}
      {!error && health && (
        <div className="provider-row glass floaty">
          <div className="provider-info">
            <div className="provider-head">
              <span className="provider-name">Ollama · {ai.model}</span>
              <span className={`badge ${badge.cls}`}>{badge.label}</span>
            </div>
            <p className="provider-desc">
              {ai.detail ?? `Responding normally${ai.latency_ms != null ? ` · ${ai.latency_ms} ms` : ""}.`}
            </p>
          </div>
          {ai.status !== "online" && (
            <button className="chip" onClick={load}><span className="dot" />Retry</button>
          )}
        </div>
      )}
    </section>
  );
}

function ContourArt() {
  return (
    <svg className="contour-art" viewBox="0 0 200 200" aria-hidden="true">
      <g className="drift">
        {[86, 70, 55, 41, 28, 17].map((r, i) => (
          <ellipse key={r} cx={100 + i * 3} cy={100 - i * 2} rx={r} ry={r * 0.72} style={{ opacity: 0.15 + i * 0.06 }} />
        ))}
      </g>
    </svg>
  );
}

function Toggle({ checked, onChange, disabled }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      className={`toggle-switch${checked ? " on" : ""}`}
      onClick={() => !disabled && onChange(!checked)}
      disabled={disabled}
    >
      <span className="toggle-knob" />
    </button>
  );
}

function ProviderRow({ provider, onToggle, busy }) {
  const badge = STATUS_BADGE[provider.status] ?? STATUS_BADGE.disabled;
  return (
    <div className="provider-row glass floaty">
      <div className="provider-info">
        <div className="provider-head">
          <span className="provider-name">{provider.name}</span>
          <span className={`badge ${badge.cls}`}>{badge.label}</span>
        </div>
        <p className="provider-desc">{provider.description}</p>
        {provider.requires_token && (
          <p className="provider-note">Uses EarthData token</p>
        )}
      </div>
      <Toggle
        checked={!!provider.enabled}
        disabled={busy}
        onChange={(next) => onToggle(provider.id, next)}
      />
    </div>
  );
}

export default function SettingsPage() {
  const [providers, setProviders] = useState(null);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);

  async function load() {
    setError(null);
    try {
      const res = await api.getProviders();
      setProviders(res);
    } catch (e) {
      setError(e.message || "Failed to load data providers.");
    }
  }

  useEffect(() => { load(); }, []);

  async function toggle(id, enabled) {
    setBusyId(id);
    try {
      // POST returns the single updated provider record — merge it into the
      // list instead of replacing the array (which blanked the whole panel).
      const res = await api.setProvider(id, enabled);
      setProviders((list) =>
        Array.isArray(list) ? list.map((p) => (p.id === res.id ? res : p)) : list
      );
    } catch (e) {
      setError(e.message || "Failed to update provider.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="hub">
      <h1 className="page-title">Settings</h1>
      <p className="page-sub">
        Engine endpoint, model selection and workspace preferences live here. The engine currently
        runs locally at localhost:8420.
      </p>

      <AiEngineStatus />

      <section className="glass panel span-12" style={{ marginBottom: 24 }}>
        <div className="panel-title">⛁ Data Providers</div>

        {error && (
          <div className="basin-error" style={{ marginBottom: 16 }}>
            <p className="msg-error">{error}</p>
            <button className="chip" onClick={load}><span className="dot" />Retry</button>
          </div>
        )}

        {!error && providers === null && (
          <div className="basin-skeleton">
            {Array.from({ length: 3 }).map((_, i) => (
              <div className="skeleton skeleton-block" key={i} style={{ marginBottom: 12 }} />
            ))}
          </div>
        )}

        {!error && providers?.length === 0 && (
          <div className="empty-page" style={{ padding: "30px 0" }}>
            <ContourArt />
            <h2>No providers configured.</h2>
            <p>External data providers will appear here once the engine registers them.</p>
          </div>
        )}

        {!error && providers?.length > 0 && (
          <div className="provider-list">
            {providers.map((p) => (
              <ProviderRow key={p.id} provider={p} onToggle={toggle} busy={busyId === p.id} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
