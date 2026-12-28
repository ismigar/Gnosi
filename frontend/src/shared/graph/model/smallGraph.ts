// Limit both the higher initial magnification and pairwise text checks to
// small projections. Zoom and filtering should not move the user's sliders.
export function isSmallGraph(nodeCount: number): boolean {
  return nodeCount > 0 && nodeCount <= 32;
}

export function createLabelLayout() {
  const placed: { left: number; right: number; y: number }[] = [];
  return {
    reset() { placed.length = 0; },
    reserve(left: number, y: number, width: number, height: number) {
      const right = left + width;
      if (placed.some(box => Math.abs(box.y - y) < height + 3
        && box.left < right + 4 && left < box.right + 4)) return false;
      placed.push({ left, right, y });
      return true;
    },
  };
}
