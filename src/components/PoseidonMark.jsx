/**
 * The Poseidon brand mark — a trident rising from waves, recreated as a
 * vector in the product's water palette. Renders in `currentColor` so it
 * inherits any ink. (To use a raster logo instead, drop the file at
 * src/assets/logo.png and swap this component's body for an <img>.)
 */
export default function PoseidonMark({ size = 30 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="currentColor"
      aria-label="Poseidon"
      role="img"
    >
      {/* trident */}
      <path d="M30.6 4.4c.5-1.2 2.3-1.2 2.8 0l2.2 5.2c.3.8.1 1.7-.6 2.2-1 .8-1.6 2-1.6 3.4v22.4h-2.8V15.2c0-1.4-.6-2.6-1.6-3.4-.7-.5-.9-1.4-.6-2.2l2.2-5.2z" />
      <path d="M19.4 10.2c.2-1 1.6-1.3 2.2-.4l2.8 4.2c.4.6.4 1.4 0 2-.6 1-.8 2.2-.5 3.4l3 11.6-2.6.8-3.1-11.5c-.4-1.3-1.2-2.3-2.3-2.9-.7-.3-1.1-1-1-1.8l1.5-5.4z" />
      <path d="M44.6 10.2c-.2-1-1.6-1.3-2.2-.4l-2.8 4.2c-.4.6-.4 1.4 0 2 .6 1 .8 2.2.5 3.4l-3 11.6 2.6.8 3.1-11.5c.4-1.3 1.2-2.3 2.3-2.9.7-.3 1.1-1 1-1.8l-1.5-5.4z" />
      {/* cross guard */}
      <path d="M24 26.5h16v3H24z" opacity="0.9" />
      {/* wave curls */}
      <path d="M8 44.5c2.6-3.6 6.9-5.6 10.9-4.3 3.1 1 4.9 3.6 4.4 6.3-.4 2-2.3 3.4-4.2 3.1-1.5-.2-2.6-1.5-2.5-3 .1-.9.7-1.6 1.5-1.9-1.2-.6-2.8-.4-4 .4-1.9 1.2-2.8 3.3-2.5 5.5H8v-6.1z" />
      <path d="M56 44.5c-2.6-3.6-6.9-5.6-10.9-4.3-3.1 1-4.9 3.6-4.4 6.3.4 2 2.3 3.4 4.2 3.1 1.5-.2 2.6-1.5 2.5-3-.1-.9-.7-1.6-1.5-1.9 1.2-.6 2.8-.4 4 .4 1.9 1.2 2.8 3.3 2.5 5.5H56v-6.1z" />
      {/* rolling base waves */}
      <path d="M4 54.2c3.4 0 3.4-2.4 6.8-2.4s3.4 2.4 6.8 2.4 3.4-2.4 6.8-2.4 3.4 2.4 6.9 2.4c3.4 0 3.4-2.4 6.8-2.4s3.4 2.4 6.8 2.4 3.4-2.4 6.8-2.4 3.4 2.4 6.8 2.4v3.4c-3.4 0-3.4-2.4-6.8-2.4s-3.4 2.4-6.8 2.4-3.4-2.4-6.8-2.4-3.4 2.4-6.8 2.4c-3.5 0-3.5-2.4-6.9-2.4s-3.4 2.4-6.8 2.4-3.4-2.4-6.8-2.4-3.4 2.4-6.8 2.4v-3.4z" />
    </svg>
  );
}
