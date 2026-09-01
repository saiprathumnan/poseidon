import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Orb from "../components/Orb.jsx";
import PoseidonMark from "../components/PoseidonMark.jsx";
import Dashboard from "../components/Dashboard.jsx";
import BasinPanel from "../components/BasinPanel.jsx";
import WaterGlobe, { findCountryInText, COUNTRY_CENTROIDS } from "../components/WaterGlobe.jsx";
import { parseSummary, stripMd } from "../lib/analyze.js";

const SUGGESTED = [
  "Which country has the highest flood risk?",
  "Compare India vs Vietnam",
  "Show portfolio health",
  "Which sites have the highest withdrawal?",
  "Generate an executive report",
];

const LOAD_STEPS = [
  { icon: "🌊", label: "Reading Portfolio…" },
  { icon: "💧", label: "Computing Basin Intelligence…" },
  { icon: "📊", label: "Generating Analytics…" },
  { icon: "🧠", label: "Building Executive Insights…" },
  { icon: "📍", label: "Rendering Visualizations…" },
];

function LoadingSteps({ step }) {
  return (
    <div className="loading-steps">
      {LOAD_STEPS.map((s, i) => (
        <div key={i} className={`load-step ${i < step ? "done" : i === step ? "active" : ""}`}>
          <span className="load-icon">{s.icon}</span>
          <span>{s.label}</span>
          {i === step && <span className="load-bar" />}
        </div>
      ))}
    </div>
  );
}

/** Reservoir loader — the analysis pane fills like a water tank as steps complete. */
function LoadingReservoir({ step }) {
  const pct = 14 + (step / (LOAD_STEPS.length - 1)) * 72;
  return (
    <div className="reservoir large">
      <div className="reservoir-water" style={{ height: `${pct}%` }} />
    </div>
  );
}

function KbStrip() {
  const [status, setStatus] = useState(null);

  useEffect(() => {
    api.getStatus().then(setStatus).catch(() => setStatus(undefined));
  }, []);

  if (status === undefined) {
    return (
      <div className="kb-strip">
        <div className="kb-stat glass"><b style={{ color: "var(--status-critical)" }}>Offline</b><span>Engine at :8420 unreachable</span></div>
      </div>
    );
  }
  if (!status) return null;

  const entries = Object.values(status);
  const live = entries.filter((e) => e.ingested);
  const rows = live.reduce((s, e) => s + (e.rows ?? 0), 0);
  const tables = live.reduce((s, e) => s + (e.tables ?? 0), 0);
  const healthy = live.length > 0;

  return (
    <div className="kb-strip">
      <div className="kb-stat glass"><b>{rows.toLocaleString()}</b><span>Rows Loaded</span></div>
      <div className="kb-stat glass"><b>{live.length} / {entries.length}</b><span>Data Sources</span></div>
      <div className="kb-stat glass"><b>{tables}</b><span>Tables</span></div>
      <div className={`kb-stat glass${healthy ? " healthy" : ""}`}>
        <b>{healthy ? "Healthy" : "Awaiting Data"}</b><span>Knowledge Base</span>
      </div>
    </div>
  );
}

function AskBar({ onAsk, disabled, autoFocus, placeholder }) {
  const [value, setValue] = useState("");

  function submit() {
    const q = value.trim();
    if (!q || disabled) return;
    setValue("");
    onAsk(q);
  }

  return (
    <div className="ask-bar">
      <input
        value={value}
        autoFocus={autoFocus}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && submit()}
        placeholder={placeholder ?? "Ask Poseidon anything…"}
        disabled={disabled}
      />
      <button className="ask-send" onClick={submit} disabled={disabled || !value.trim()} aria-label="Ask">
        ➤
      </button>
    </div>
  );
}

// Module-level session store: the conversation survives route changes
// (the component unmounts when you visit the Knowledge Hub and back).
const session = {
  messages: [],
  analyses: [],
  history: [],
  globeFocus: null,
  globeHighlight: [],
};

export default function HomePage() {
  const [messages, setMessages] = useState(session.messages);
  const [analyses, setAnalyses] = useState(session.analyses);
  const [loading, setLoading] = useState(false);
  const [loadStep, setLoadStep] = useState(0);
  const [orbState, setOrbState] = useState("idle");
  const [globeData, setGlobeData] = useState([]);     // per-country site aggregates
  const [globeFocus, setGlobeFocus] = useState(session.globeFocus);
  const [globeHighlight, setGlobeHighlight] = useState(session.globeHighlight);
  const [selectedBasin, setSelectedBasin] = useState(null);
  const scrollRef = useRef(null);
  const historyRef = useRef(session.history);         // messages sent to the engine

  useEffect(() => { session.messages = messages; }, [messages]);
  useEffect(() => { session.analyses = analyses; }, [analyses]);
  useEffect(() => { session.globeFocus = globeFocus; }, [globeFocus]);
  useEffect(() => { session.globeHighlight = globeHighlight; }, [globeHighlight]);
  useEffect(() => { session.history = historyRef.current; });

  useEffect(() => {
    api.getGlobe().then(setGlobeData).catch(() => {});
  }, []);

  const inWorkspace = messages.length > 0;
  const latest = analyses[analyses.length - 1];

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, loading]);

  // advance the themed loading steps while the engine works
  useEffect(() => {
    if (!loading) return;
    setLoadStep(0);
    const timer = setInterval(
      () => setLoadStep((s) => Math.min(s + 1, LOAD_STEPS.length - 1)),
      14000
    );
    return () => clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    if (!loading) return;
    setOrbState(loadStep < 2 ? "thinking" : "generating");
  }, [loading, loadStep]);

  async function ask(question) {
    setMessages((m) => [...m, { role: "user", content: question }]);
    historyRef.current = [...historyRef.current, { role: "user", content: question }];
    setLoading(true);

    // the globe reacts immediately: rotate + zoom to regions in the question
    const asked = findCountryInText(question);
    if (asked.length) {
      setGlobeFocus({ lat: asked[0].lat, lng: asked[0].lng, name: asked[0].name });
      setGlobeHighlight(asked.map((a) => a.name));
    }

    try {
      const res = await api.chat(historyRef.current);

      // when the answer names regions, illuminate them
      const countryCol = (res.columns ?? []).find((c) => /country/i.test(c));
      if (countryCol && res.rows?.length) {
        const named = [...new Set(res.rows.map((r) => String(r[countryCol] ?? "")))]
          .filter((n) => COUNTRY_CENTROIDS[n.toLowerCase()]);
        if (named.length) {
          setGlobeHighlight(named);
          const [lat, lng] = COUNTRY_CENTROIDS[named[0].toLowerCase()];
          setGlobeFocus({ lat, lng, name: named[0] });
        }
      }
      const parsed = parseSummary(res.summary);
      const brief = stripMd(parsed.executive || res.summary || "").split("\n")[0];

      historyRef.current = [
        ...historyRef.current,
        { role: "assistant", content: stripMd(res.summary ?? "") },
      ];

      setMessages((m) => [...m, { role: "ai", content: brief, ok: true }]);
      if (res.rows || res.sql || res.summary) {
        setAnalyses((a) => [
          ...a,
          { id: a.length + 1, question, response: res },
        ]);
      }
      setOrbState("complete");
    } catch (e) {
      const friendly =
        e.message === "Failed to fetch"
          ? "I couldn't reach the Poseidon engine at localhost:8420 — it may be starting up. Give it a moment and retry."
          : e.message;
      setMessages((m) => [...m, { role: "ai", content: friendly, ok: false, retry: question }]);
      setOrbState("idle");
    } finally {
      setLoading(false);
    }
  }

  /* ---------------- Landing ---------------- */
  if (!inWorkspace) {
    return (
      <div className="landing">
        <span className="hero-logo"><PoseidonMark size={92} /></span>
        <h1 className="hero-wordmark" style={{ marginTop: 26 }}>POSEIDON</h1>
        <p className="hero-sub">AI Water Stewardship Operating System</p>

        <div className="hero-verbs">
          <span>Ask.</span><span>Analyze.</span><span>Act.</span>
        </div>

        <AskBar onAsk={ask} autoFocus />

        <div className="suggest-row">
          <div className="suggest-title">Suggested Questions</div>
          {SUGGESTED.map((q) => (
            <button key={q} className="chip" onClick={() => ask(q)}>
              <span className="dot" />{q}
            </button>
          ))}
        </div>

        <KbStrip />
      </div>
    );
  }

  /* ---------------- Workspace: chat + dashboard ---------------- */
  return (
    <div className="workspace">
      <div className="chat-pane">
        <div className="chat-scroll" ref={scrollRef}>
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div className="msg user" key={i}>{m.content}</div>
            ) : (
              <div className="msg ai" key={i}>
                <Orb small state="idle" />
                <div className="msg-body">
                  <div className="msg-label">Poseidon</div>
                  {m.ok ? (
                    <p className="msg-summary">{m.content}</p>
                  ) : (
                    <>
                      <p className="msg-error">{m.content}</p>
                      {m.retry && !loading && (
                        <button
                          className="chip"
                          style={{ marginTop: 10 }}
                          onClick={() => ask(m.retry)}
                        >
                          <span className="dot" />Retry — {m.retry.slice(0, 42)}{m.retry.length > 42 ? "…" : ""}
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
            )
          )}

          {loading && (
            <div className="msg ai">
              <Orb small state={orbState} />
              <div className="msg-body">
                <div className="msg-label">Poseidon</div>
                <LoadingSteps step={loadStep} />
              </div>
            </div>
          )}
        </div>

        <div className="composer">
          <AskBar onAsk={ask} disabled={loading} placeholder="Ask a follow-up…" />
        </div>
      </div>

      <div className="dash-pane">
        <section className="glass panel globe-panel">
          <div className="panel-title">
            ◍ Living Water Globe
            {globeFocus && <span className="globe-focus-name">— {globeFocus.name}</span>}
          </div>
          <WaterGlobe
            countries={globeData}
            focus={globeFocus}
            highlight={globeHighlight}
            height={320}
            onCountrySelect={setSelectedBasin}
          />
        </section>

        {selectedBasin && (
          <BasinPanel
            name={selectedBasin.name}
            lat={selectedBasin.lat}
            lng={selectedBasin.lng}
            onClose={() => setSelectedBasin(null)}
          />
        )}

        {latest ? (
          <Dashboard analysis={latest} onAsk={ask} />
        ) : loading ? (
          <div className="empty-page">
            <LoadingReservoir step={loadStep} />
            <h2>{LOAD_STEPS[loadStep].label.replace("…", "")}</h2>
            <p>The reservoir fills as Poseidon builds your analysis.</p>
          </div>
        ) : (
          <div className="empty-page">
            <Orb state="idle" />
            <h2>Analysis surfaces here</h2>
            <p>Charts, maps and recommendations will emerge from the conversation like information surfacing from water.</p>
          </div>
        )}
      </div>
    </div>
  );
}
