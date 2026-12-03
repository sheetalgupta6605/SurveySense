// Route arrow keys to the map when the pointer is over it or it has keyboard focus.
export function enableMapArrowKeys(map) {
  const container = map.getContainer();
  let hovering = false;
  const enter = () => { hovering = true; };
  const leave = () => { hovering = false; };
  const onKey = (event) => {
    const offsets = { ArrowUp: [0, -80], ArrowDown: [0, 80], ArrowLeft: [-80, 0], ArrowRight: [80, 0] };
    const offset = offsets[event.key];
    if (!offset || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const target = event.target;
    if (target instanceof Element && (target.closest("input, textarea, select, [contenteditable='true']") || (target.closest("button, a") && !container.contains(target)))) return;
    if (!hovering && !container.contains(document.activeElement)) return;
    event.preventDefault();
    event.stopPropagation();
    map.panBy(offset, { animate: false });
  };
  container.addEventListener("pointerenter", enter);
  container.addEventListener("pointerleave", leave);
  window.addEventListener("keydown", onKey, true);
  map.on("unload", () => {
    container.removeEventListener("pointerenter", enter);
    container.removeEventListener("pointerleave", leave);
    window.removeEventListener("keydown", onKey, true);
  });
}
