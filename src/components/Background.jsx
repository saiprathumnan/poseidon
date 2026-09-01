import { useEffect, useRef } from "react";

/**
 * Living background: a slow flow-field of drifting particles over an
 * animated mesh-gradient layer. Everything moves like calm water.
 */
export default function Background() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    let raf;
    let particles = [];
    let w, h;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function seed() {
      const count = Math.min(70, Math.floor((w * h) / 26000));
      particles = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: 0.6 + Math.random() * 1.6,
        speed: 0.08 + Math.random() * 0.18,
        drift: Math.random() * Math.PI * 2,
      }));
    }

    // Gentle sine flow field — particles ride slow invisible currents.
    function flowAngle(x, y, t) {
      return (
        Math.sin(x * 0.0018 + t * 0.00012) +
        Math.cos(y * 0.0021 - t * 0.00009)
      ) * Math.PI * 0.5;
    }

    function frame(t) {
      ctx.clearRect(0, 0, w, h);
      for (const p of particles) {
        const a = flowAngle(p.x, p.y, t) + Math.sin(t * 0.0002 + p.drift) * 0.4;
        p.x += Math.cos(a) * p.speed;
        p.y += Math.sin(a) * p.speed;

        if (p.x < -10) p.x = w + 10;
        if (p.x > w + 10) p.x = -10;
        if (p.y < -10) p.y = h + 10;
        if (p.y > h + 10) p.y = -10;

        const twinkle = 0.35 + 0.3 * Math.sin(t * 0.0011 + p.drift * 5);
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(125, 216, 240, ${0.10 * twinkle})`;
        ctx.fill();
      }
      raf = requestAnimationFrame(frame);
    }

    resize();
    seed();
    if (!reduced) raf = requestAnimationFrame(frame);

    const onResize = () => { resize(); seed(); };
    window.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return (
    <div className="living-bg" aria-hidden="true">
      <div className="mesh-layer" />
      <canvas ref={canvasRef} />
    </div>
  );
}
