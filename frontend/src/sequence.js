// Helpers that turn a stretch of palm positions into a fixed-size sample.

export const WINDOW_MS = 600;  // a swipe sample covers 0.6 seconds
export const STEPS = 20;       // every sample has exactly 20 time steps

// +1 means: a swipe to YOUR left makes image x INCREASE
// (true when the video is not mirrored, as in our page).
// If your rule-based swipe needed the sign flipped, set this to -1.
export const LEFT_SIGN = 1;

// points: [{ t, x, y }, ...] in time order.
// Returns 40 numbers: x0,y0,x1,y1,... relative to the first point.
export function resample(points) {
  const t0 = points[0].t;
  const t1 = points[points.length - 1].t;
  const out = [];
  let j = 0;
  for (let i = 0; i < STEPS; i++) {
    // The moment in time where we want sample number i.
    const target = t0 + ((t1 - t0) * i) / (STEPS - 1);
    // Move j forward until target lies between points[j] and points[j+1].
    while (j < points.length - 2 && points[j + 1].t < target) j++;
    const a = points[j];
    const b = points[j + 1];
    // How far between a and b (0 to 1). Linear interpolation.
    const f = b.t === a.t ? 0 : Math.min(1, Math.max(0, (target - a.t) / (b.t - a.t)));
    out.push(a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f);
  }
  // Make everything relative to the first point.
  const x0 = out[0];
  const y0 = out[1];
  return out.map((v, k) => v - (k % 2 === 0 ? x0 : y0));
}

// From a longer recording (about 1 s), pick the 0.6 s stretch with the
// largest movement in the swipe-left direction. Returns points or null.
export function bestWindow(points) {
  let best = null;
  let bestMove = 0;
  for (let i = 0; i < points.length; i++) {
    // j = last point still inside 0.6 s of point i.
    let j = i;
    while (j + 1 < points.length && points[j + 1].t - points[i].t <= WINDOW_MS) j++;
    if (points[j].t - points[i].t < 400) continue;   // too short to be a swipe
    const move = LEFT_SIGN * (points[j].x - points[i].x);
    if (move > bestMove) {
      bestMove = move;
      best = points.slice(i, j + 1);
    }
  }
  return bestMove > 0.1 ? best : null;   // must have moved at least 10% of the width
}