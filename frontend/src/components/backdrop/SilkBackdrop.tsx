/*
 * Site-wide background: a light tint of Soft Sky Blue (#A8BDDF, lightened to #D7E0F0).
 *
 * It is a fixed layer at -z-10, so it stays put while the page scrolls. Its
 * parent must create a stacking context (use the `isolate` class), otherwise
 * the layer would fall behind the page background. The layer is decorative:
 * aria-hidden and pointer-events none.
 */

// 60% blur: 24px of a 40px scale. The layer is oversized so the blur does not fade its edges to white.
const BLUR_PX = 24;

export function SilkBackdrop() {
  return (
    <div
      aria-hidden
      className="pointer-events-none fixed -inset-16 -z-10 bg-cover bg-center"
      style={{ backgroundImage: "url(/backdrop/farm-scene.webp)", filter: `blur(${BLUR_PX}px)` }}
    />
  );
}
