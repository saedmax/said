// Pure tracking + path helpers. No DOM access, so tests can import them.

/** Convert RGB (0-255) to HSV: h in [0,360), s and v in [0,1]. */
export function rgbToHsv(r, g, b) {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  let h = 0;
  if (d !== 0) {
    if (max === rn) h = ((gn - bn) / d) % 6;
    else if (max === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
  }
  h = (h * 60 + 360) % 360;
  return { h, s: max === 0 ? 0 : d / max, v: max };
}

const MIN_SATURATION = 0.3;
const MIN_VALUE = 0.15;

/** True when a pixel is close enough in hue to the target color. */
export function matchesTarget(r, g, b, target, hueTolerance) {
  const { h, s, v } = rgbToHsv(r, g, b);
  if (s < MIN_SATURATION || v < MIN_VALUE) return false;
  const diff = Math.abs(h - target.h);
  return Math.min(diff, 360 - diff) <= hueTolerance;
}

/**
 * Find the marker in an RGBA frame. Returns the centroid of matching pixels
 * (normalized 0..1) or null when too few pixels match.
 */
export function findMarker(data, width, height, target, hueTolerance, minPixels) {
  let sumX = 0;
  let sumY = 0;
  let count = 0;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const i = (y * width + x) * 4;
      if (matchesTarget(data[i], data[i + 1], data[i + 2], target, hueTolerance)) {
        sumX += x;
        sumY += y;
        count += 1;
      }
    }
  }
  if (count < minPixels) return null;
  return { x: sumX / count / width, y: sumY / count / height, size: count };
}

/** Exponential smoothing; returns a new point. */
export function smooth(prev, next, alpha) {
  if (!prev) return { ...next };
  return { ...next, x: prev.x + (next.x - prev.x) * alpha, y: prev.y + (next.y - prev.y) * alpha };
}

/** Split points into strokes. A `gap` flag on a point starts a new stroke. */
export function toStrokes(points) {
  const strokes = [];
  let current = [];
  for (const p of points) {
    if (p.gap && current.length) {
      strokes.push(current);
      current = [];
    }
    current.push(p);
  }
  if (current.length) strokes.push(current);
  return strokes;
}

/** Points with t <= time. */
export function pointsUntil(points, time) {
  return points.filter((p) => p.t <= time);
}

/** Bounding box of points, or null for an empty list. */
export function bounds(points) {
  if (!points.length) return null;
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const p of points) {
    minX = Math.min(minX, p.x);
    minY = Math.min(minY, p.y);
    maxX = Math.max(maxX, p.x);
    maxY = Math.max(maxY, p.y);
  }
  return { minX, minY, maxX, maxY };
}

/**
 * Map points into a box of width x height with padding, keeping aspect ratio.
 * `flipX` / `flipY` mirror the path (front cameras see writing reversed).
 */
export function fitPoints(points, box, width, height, pad, flipX, flipY) {
  if (!box) return [];
  const bw = Math.max(box.maxX - box.minX, 1e-6);
  const bh = Math.max(box.maxY - box.minY, 1e-6);
  const scale = Math.min((width - pad * 2) / bw, (height - pad * 2) / bh);
  const offX = (width - bw * scale) / 2;
  const offY = (height - bh * scale) / 2;
  return points.map((p) => {
    const nx = flipX ? box.maxX - p.x : p.x - box.minX;
    const ny = flipY ? box.maxY - p.y : p.y - box.minY;
    return { ...p, x: offX + nx * scale, y: offY + ny * scale };
  });
}
