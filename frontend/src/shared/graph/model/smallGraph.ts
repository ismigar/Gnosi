// Higher initial magnification is reserved for small projections.
export function isSmallGraph(nodeCount: number): boolean {
  return nodeCount > 0 && nodeCount <= 32;
}

interface Box { left: number; right: number; top: number; bottom: number }
interface Viewport { width: number; height: number; obstacles: Box[] }

export function createLabelLayout() {
  const placed: Box[] = [];
  function reserve(left: number, y: number, width: number, height: number) {
    const right = left + width;
    const top = y - height / 2;
    const bottom = y + height / 2;
    if (placed.some(box => top < box.bottom + 3 && bottom > box.top - 3
      && box.left < right + 4 && left < box.right + 4)) return false;
    placed.push({ left, right, top, bottom });
    return true;
  }
  return {
    reset(obstacles: Box[] = []) { placed.length = 0; placed.push(...obstacles); },
    reserve,
    place(node: { x: number; y: number; size: number }, width: number, height: number, view: Viewport) {
      const gap = node.size + 3;
      const middle = Math.max(4, Math.min(view.width - width - 4, node.x - width / 2));
      const offset = gap + height / 2;
      const candidates = [
        { x: node.x + gap, y: node.y },
        { x: node.x - gap - width, y: node.y },
        { x: middle, y: node.y - offset },
        { x: middle, y: node.y + offset },
      ];
      return candidates.find(({ x, y }) =>
        x >= 4 && x + width <= view.width - 4 &&
        y >= height / 2 + 4 && y + height / 2 <= view.height - 4 &&
        reserve(x, y, width, height));
    },
  };
}

// Read the actual controls once per frame, in the same CSS pixels as Sigma.
export function labelViewport(element: HTMLElement): Viewport {
  const { left, top, width, height } = element.getBoundingClientRect();
  const overlays = element.closest('#sigma-container')?.querySelectorAll('.graph-controls, .graph-minimap');
  const obstacles = Array.from(overlays ?? [], overlay => {
    const box = overlay.getBoundingClientRect();
    return { left: box.left - left, right: box.right - left, top: box.top - top, bottom: box.bottom - top };
  });
  return { width, height, obstacles };
}

// A long title should still identify its node on a narrow screen.
export function fitGraphLabel(ctx: CanvasRenderingContext2D, text: string, width: number) {
  if (ctx.measureText(text).width <= width) return text;
  const chars = Array.from(text);
  let low = 0;
  let high = chars.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (ctx.measureText(chars.slice(0, mid).join('') + '…').width <= width) low = mid;
    else high = mid - 1;
  }
  return chars.slice(0, low).join('') + '…';
}
