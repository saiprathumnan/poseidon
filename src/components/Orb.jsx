/**
 * The Poseidon AI Orb — a living droplet that is the product's identity.
 * States: idle (breathing) · thinking (rotating currents) ·
 *         generating (concentric ripples) · complete (calm glow)
 */
export default function Orb({ state = "idle", small = false }) {
  return (
    <div className={`orb ${state}${small ? " small" : ""}`} aria-hidden="true">
      <div className="orb-core" />
      <div className="orb-swirl" />
      <div className="orb-ring" />
      <div className="orb-ring" />
      <div className="orb-ring" />
    </div>
  );
}
