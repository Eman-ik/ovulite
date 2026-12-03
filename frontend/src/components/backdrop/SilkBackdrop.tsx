/*
 * Site-wide background: plain white.
 *
 * It is a fixed layer at -z-10, so it stays put while the page scrolls. Its
 * parent must create a stacking context (use the `isolate` class), otherwise
 * the layer would fall behind the page background. The layer is decorative:
 * aria-hidden and pointer-events none.
 */

export function SilkBackdrop() {
  return <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 bg-white" />;
}
