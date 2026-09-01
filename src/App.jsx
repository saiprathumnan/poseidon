import { useEffect } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Background from "./components/Background.jsx";
import NavRail from "./components/NavRail.jsx";
import HomePage from "./pages/HomePage.jsx";
import KnowledgeHub from "./pages/KnowledgeHub.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import { Conversations, Analytics, Reports } from "./pages/Stubs.jsx";

/** Every click lands like a droplet — a subtle expanding ripple. */
function useClickRipple() {
  useEffect(() => {
    function onClick(e) {
      const ripple = document.createElement("span");
      ripple.className = "click-ripple";
      ripple.style.left = `${e.clientX}px`;
      ripple.style.top = `${e.clientY}px`;
      document.body.appendChild(ripple);
      setTimeout(() => ripple.remove(), 800);
    }
    window.addEventListener("click", onClick);
    return () => window.removeEventListener("click", onClick);
  }, []);
}

export default function App() {
  useClickRipple();

  return (
    <BrowserRouter>
      <div className="shell">
        <Background />
        <NavRail />
        <main className="shell-main">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/conversations" element={<Conversations />} />
            <Route path="/knowledge" element={<KnowledgeHub />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
