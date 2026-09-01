import { useEffect, useMemo, useRef, useState } from "react";
import Globe from "react-globe.gl";
import * as THREE from "three";
import * as topojson from "topojson-client";
import worldTopology from "../assets/countries-110m.json";

/* ============================================================
   The Living Water Globe — Poseidon's visual identity.
   A digital twin of Earth's water systems: hex landmasses in the
   brand palette, site clusters from the ingested portfolio,
   soft risk pulses, slow flow arcs, and query-reactive focus.
   ============================================================ */

export const COUNTRY_CENTROIDS = {
  vietnam: [14.1, 108.3], china: [35.0, 103.8], indonesia: [-2.5, 118.0],
  taiwan: [23.7, 121.0], "united states": [39.8, -98.6], thailand: [15.8, 101.0],
  "sri lanka": [7.9, 80.8], cambodia: [12.5, 104.9], "south korea": [36.5, 127.9],
  brazil: [-10.8, -53.1], italy: [42.8, 12.6], india: [22.9, 79.6],
  egypt: [26.6, 29.8], japan: [36.6, 138.0], turkey: [39.0, 35.3],
  bangladesh: [23.7, 90.4], pakistan: [30.0, 69.0], mexico: [23.9, -102.5],
  germany: [51.1, 10.4], france: [46.6, 2.3], spain: [40.2, -3.6],
  "united kingdom": [54.1, -2.9], portugal: [39.6, -8.0], morocco: [31.9, -6.9],
  ethiopia: [8.6, 39.6], kenya: [0.5, 37.9], nigeria: [9.6, 8.1],
  "south africa": [-29.0, 25.1], australia: [-25.7, 134.5], philippines: [12.9, 122.9],
  malaysia: [3.8, 109.7], myanmar: [21.2, 96.5], laos: [18.5, 103.8],
  nepal: [28.3, 84.1], peru: [-9.2, -74.4], chile: [-37.7, -71.4],
  colombia: [3.9, -73.1], argentina: [-35.4, -65.2], canada: [61.4, -98.3],
  russia: [61.5, 96.7], "saudi arabia": [24.1, 44.5], iran: [32.6, 54.3],
  iraq: [33.0, 43.8], israel: [31.2, 34.8], jordan: [31.2, 36.8],
  netherlands: [52.2, 5.6], poland: [52.1, 19.4], greece: [39.3, 22.9],
  switzerland: [46.8, 8.2], austria: [47.6, 14.1], "czech republic": [49.8, 15.3],
  ghana: [7.9, -1.2], tanzania: [-6.3, 34.8], uganda: [1.3, 32.4],
  "new zealand": [-41.8, 172.8], singapore: [1.35, 103.8], "hong kong": [22.3, 114.2],
  "united arab emirates": [23.9, 54.3], qatar: [25.3, 51.2], kuwait: [29.3, 47.6],
  ecuador: [-1.4, -78.4], bolivia: [-16.7, -64.7], venezuela: [7.1, -66.2],
};

export function findCountryInText(text) {
  const lower = ` ${String(text ?? "").toLowerCase()} `;
  const hits = [];
  for (const [name, [lat, lng]] of Object.entries(COUNTRY_CENTROIDS)) {
    if (lower.includes(` ${name} `) || lower.includes(` ${name}?`) ||
        lower.includes(` ${name},`) || lower.includes(` ${name}.`) ||
        lower.includes(`'${name}'`)) {
      hits.push({ name, lat, lng });
    }
  }
  // special-case common aliases
  if (/\busa?\b|\bamerica\b/.test(lower)) hits.push({ name: "united states", lat: 39.8, lng: -98.6 });
  if (/\buk\b|\bbritain\b/.test(lower)) hits.push({ name: "united kingdom", lat: 54.1, lng: -2.9 });
  return hits;
}

const countryFeatures = topojson.feature(worldTopology, worldTopology.objects.countries).features;

// deterministic jitter so site clusters look organic but stable
function jitter(seed, spread) {
  const x = Math.sin(seed * 127.1) * 43758.5453;
  return (x - Math.floor(x) - 0.5) * spread;
}

function webglAvailable() {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

const OCEAN_MATERIAL = new THREE.MeshPhongMaterial({
  color: "#0b2033",
  transparent: true,
  opacity: 1,
});

// world-atlas names → our country names
function normName(n) {
  const s = String(n ?? "").toLowerCase();
  if (s === "united states of america") return "united states";
  if (s === "viet nam") return "vietnam";
  if (s === "republic of korea" || s === "korea, south") return "south korea";
  if (s === "czechia") return "czech republic";
  return s;
}

function riskColor(risk) {
  if (risk == null) return "#38bdf8";
  if (risk >= 3.5) return "#fb7185";   // high
  if (risk >= 2.8) return "#fbbf24";   // moderate
  return "#34d399";                    // low
}

function riskLabel(risk) {
  if (risk == null) return "unscored";
  if (risk >= 3.5) return "High";
  if (risk >= 2.8) return "Moderate";
  return "Low";
}

export default function WaterGlobe({
  countries = [],   // [{country, sites, avg_risk, max_risk}]
  focus = null,     // {lat, lng, name} — query-reactive focus target
  highlight = [],   // country names to illuminate
  height = 480,
  onCountrySelect = null, // ({name, lat, lng}) => void — fired on country click
}) {
  const globeRef = useRef(null);
  const wrapRef = useRef(null);
  const [width, setWidth] = useState(0);
  const [hovered, setHovered] = useState(null);
  const supported = useMemo(webglAvailable, []);

  const highlightSet = useMemo(
    () => new Set(highlight.map((h) => String(h).toLowerCase())),
    [highlight]
  );

  /* --- site clusters: dots jittered around each country centroid --- */
  const points = useMemo(() => {
    const out = [];
    countries.forEach((c, ci) => {
      const centroid = COUNTRY_CENTROIDS[c.country.toLowerCase()];
      if (!centroid) return;
      // tight cluster hugging the centroid — no ocean drift, no 3D towers
      const n = Math.min(Math.max(Math.round(Math.sqrt(c.sites) * 0.8), 1), 6);
      const spread = 1.2 + Math.min(c.sites / 120, 1.6);
      const lit = highlightSet.has(c.country.toLowerCase());
      const size = 0.3 + Math.min(c.sites / 400, 0.25);
      for (let i = 0; i < n; i++) {
        out.push({
          lat: centroid[0] + jitter(ci * 31 + i * 7 + 1, spread),
          lng: centroid[1] + jitter(ci * 53 + i * 13 + 2, spread),
          color: lit ? "#9ff6ff" : riskColor(c.avg_risk),
          radius: lit ? size + 0.2 : size,
          alt: 0.008,
          country: c.country,
          sites: c.sites,
          risk: c.avg_risk,
        });
      }
    });
    return out;
  }, [countries, highlightSet]);

  /* --- soft pulses on high-risk basins + highlighted regions --- */
  const rings = useMemo(() => {
    const out = [];
    for (const c of countries) {
      const centroid = COUNTRY_CENTROIDS[c.country.toLowerCase()];
      if (!centroid) continue;
      const lit = highlightSet.has(c.country.toLowerCase());
      const hot = (c.avg_risk ?? 0) >= 3.5;
      if (lit || hot) {
        out.push({
          lat: centroid[0],
          lng: centroid[1],
          color: lit ? "rgba(127, 243, 255, 0.55)" : "rgba(217, 119, 6, 0.35)",
          maxR: lit ? 7 : 5,
          speed: lit ? 1.6 : 1.0,
        });
      }
    }
    return out;
  }, [countries, highlightSet]);

  /* --- slow water-flow arcs threading the portfolio --- */
  const arcs = useMemo(() => {
    const located = countries
      .filter((c) => COUNTRY_CENTROIDS[c.country.toLowerCase()])
      .slice(0, 9)
      .map((c) => ({ ...c, ll: COUNTRY_CENTROIDS[c.country.toLowerCase()] }))
      .sort((a, b) => a.ll[1] - b.ll[1]);
    const out = [];
    for (let i = 0; i < located.length - 1; i++) {
      out.push({
        startLat: located[i].ll[0], startLng: located[i].ll[1],
        endLat: located[i + 1].ll[0], endLng: located[i + 1].ll[1],
      });
    }
    return out;
  }, [countries]);

  /* --- container-driven sizing --- */
  useEffect(() => {
    if (!wrapRef.current) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(wrapRef.current);
    return () => ro.disconnect();
  }, []);

  /* --- slow rotation, gentle start --- */
  useEffect(() => {
    const g = globeRef.current;
    if (!g) return;
    const controls = g.controls();
    controls.autoRotate = true;
    controls.autoRotateSpeed = 0.38;
    controls.enablePan = false;
    controls.minDistance = 130;
    g.pointOfView({ lat: 18, lng: 95, altitude: 2.1 }, 0);
  }, [supported, width]);

  /* --- query-reactive focus: rotate + zoom, then HOLD on the region --- */
  useEffect(() => {
    const g = globeRef.current;
    if (!g || !focus) return;
    g.controls().autoRotate = false; // stays fixed until the next question
    g.pointOfView({ lat: focus.lat, lng: focus.lng, altitude: 1.1 }, 1900);
  }, [focus]);

  if (!supported) {
    return (
      <div ref={wrapRef} className="globe-fallback" style={{ height }}>
        <span>Living Water Globe requires WebGL.</span>
      </div>
    );
  }

  return (
    <div ref={wrapRef} className="globe-wrap" style={{ height }}>
      {width > 0 && (
        <Globe
          ref={globeRef}
          width={width}
          height={height}
          backgroundColor="rgba(0,0,0,0)"
          globeMaterial={OCEAN_MATERIAL}
          atmosphereColor="#2ea8d8"
          atmosphereAltitude={0.16}
          polygonsData={countryFeatures}
          polygonCapColor={(d) =>
            highlightSet.has(normName(d.properties.name))
              ? "rgba(133, 226, 255, 0.82)"
              : d === hovered
                ? "rgba(110, 196, 238, 0.6)"
                : "rgba(58, 128, 176, 0.42)"
          }
          polygonSideColor={() => "rgba(26, 74, 110, 0.25)"}
          polygonStrokeColor={(d) =>
            highlightSet.has(normName(d.properties.name))
              ? "rgba(190, 245, 255, 0.9)"
              : "rgba(140, 214, 245, 0.4)"
          }
          polygonAltitude={(d) =>
            highlightSet.has(normName(d.properties.name)) ? 0.016 : 0.006
          }
          polygonsTransitionDuration={400}
          onPolygonHover={setHovered}
          onPolygonClick={(d, ev, { lat, lng }) => {
            const g = globeRef.current;
            g.controls().autoRotate = false;
            g.pointOfView({ lat, lng, altitude: 1.15 }, 1400);
            onCountrySelect?.({ name: d.properties.name, lat, lng });
          }}
          polygonLabel={(d) => `<div class="globe-label">${d.properties.name}</div>`}
          pointsData={points}
          pointLat="lat"
          pointLng="lng"
          pointColor="color"
          pointAltitude="alt"
          pointRadius="radius"
          pointLabel={(d) =>
            `<div class="globe-label"><b>${d.country}</b>${d.sites} sites${
              d.risk != null ? ` · avg risk ${d.risk} (${riskLabel(d.risk)})` : ""}</div>`
          }
          ringsData={rings}
          ringColor="color"
          ringMaxRadius="maxR"
          ringPropagationSpeed="speed"
          ringRepeatPeriod={2400}
          arcsData={arcs}
          arcColor={() => "rgba(45, 168, 216, 0.32)"}
          arcAltitude={0.22}
          arcStroke={0.32}
          arcDashLength={0.3}
          arcDashGap={0.72}
          arcDashAnimateTime={5200}
          rendererConfig={{ antialias: true, alpha: true }}
        />
      )}
      <div className="globe-legend">
        <span><i style={{ background: "#34d399" }} />Low</span>
        <span><i style={{ background: "#fbbf24" }} />Moderate</span>
        <span><i style={{ background: "#fb7185" }} />High risk</span>
        <span><i style={{ background: "#9ff6ff" }} />In focus</span>
      </div>
    </div>
  );
}
