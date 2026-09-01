import { useState } from "react";
import { NavLink } from "react-router-dom";
import PoseidonMark from "./PoseidonMark.jsx";

const ITEMS = [
  { to: "/", icon: "◉", label: "Home", end: true },
  { to: "/conversations", icon: "◌", label: "Conversations" },
  { to: "/knowledge", icon: "≋", label: "Knowledge Hub" },
  { to: "/analytics", icon: "∿", label: "Analytics" },
  { to: "/reports", icon: "▤", label: "Reports" },
  { to: "/settings", icon: "⚙", label: "Settings" },
];

export default function NavRail() {
  const [open, setOpen] = useState(false); // collapsed by default

  return (
    <aside className={`nav-rail${open ? " open" : ""}`}>
      <div className="rail-brand">
        <span className="rail-logo"><PoseidonMark size={30} /></span>
        <span className="rail-title">POSEIDON</span>
      </div>

      {ITEMS.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) => `rail-item${isActive ? " active" : ""}`}
          title={item.label}
        >
          <span className="rail-icon">{item.icon}</span>
          <span className="rail-label">{item.label}</span>
        </NavLink>
      ))}

      <button
        className="rail-toggle"
        onClick={() => setOpen(!open)}
        title={open ? "Collapse" : "Expand"}
        aria-label={open ? "Collapse navigation" : "Expand navigation"}
      >
        {open ? "«" : "»"}
      </button>
    </aside>
  );
}
