import { Link } from "react-router-dom";

function ContourArt() {
  return (
    <svg className="contour-art" viewBox="0 0 200 200" aria-hidden="true">
      <g className="drift">
        {[86, 70, 55, 41, 28, 17].map((r, i) => (
          <ellipse
            key={r}
            cx={100 + i * 3}
            cy={100 - i * 2}
            rx={r}
            ry={r * 0.72}
            style={{ opacity: 0.15 + i * 0.06 }}
          />
        ))}
      </g>
    </svg>
  );
}

function EmptyPage({ title, body, cta }) {
  return (
    <div className="empty-page">
      <ContourArt />
      <h2>{title}</h2>
      <p>{body}</p>
      {cta && (
        <Link to={cta.to} className="chip">
          <span className="dot" />{cta.label}
        </Link>
      )}
    </div>
  );
}

export function Conversations() {
  return (
    <EmptyPage
      title="Your Water Intelligence journey begins here."
      body="Conversations you hold with Poseidon will collect here — each one a saved current of analysis you can return to."
      cta={{ to: "/", label: "Start a conversation" }}
    />
  );
}

export function Analytics() {
  return (
    <EmptyPage
      title="Analytics emerge from conversation."
      body="Ask Poseidon a question and the charts, rankings and trends it generates will surface here as a living analytics workspace."
      cta={{ to: "/", label: "Ask Poseidon" }}
    />
  );
}

export function Reports() {
  return (
    <EmptyPage
      title="Executive reports, on demand."
      body='Ask Poseidon to "generate an executive report" and export-ready briefings will assemble here.'
      cta={{ to: "/", label: "Generate a report" }}
    />
  );
}
