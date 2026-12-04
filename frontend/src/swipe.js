// Detects a fast, straight, horizontal hand movement.
// Rule-based: motion needs many frames, so a per-frame classifier can't do it.

const WINDOW_MS = 600;      // look at the last 0.6 seconds
const MIN_DISTANCE = 0.12;  // must travel 18% of the image width
const MIN_SPEED = 0.4;      // image-widths per second (filters slow drifts)
const MAX_VERTICAL = 0.6;   // vertical move must be < 60% of horizontal move
const MIN_STRAIGHT = 0.7;   // 70% of steps must go the same way
const COOLDOWN_MS = 1000;   // ignore motion for 1 s after a swipe

export function createSwipeDetector() {
  let buffer = [];
  let lastFire = -Infinity;

  function update(x, y, t) {
    buffer.push({ t, x, y });
    while (buffer.length && t - buffer[0].t > WINDOW_MS) buffer.shift();

    if (t - lastFire < COOLDOWN_MS) return null;
    if (buffer.length < 5) return null;

    // Start of the move = the point with the lowest x in the window.
    let startIdx = 0;
    for (let i = 1; i < buffer.length; i++) {
      if (buffer[i].x < buffer[startIdx].x) startIdx = i;
    }
    const start = buffer[startIdx];
    const end = buffer[buffer.length - 1];
    const seg = buffer.slice(startIdx);
    if (seg.length < 4) return null;

    const dx = end.x - start.x;                 // your LEFT swipe = x increases
    const dy = Math.abs(end.y - start.y);
    const seconds = (end.t - start.t) / 1000;
    if (seconds <= 0) return null;

    // Straightness: how many steps moved in the swipe direction?
    let forward = 0;
    for (let i = 1; i < seg.length; i++) {
      if (seg[i].x > seg[i - 1].x) forward++;
    }
    const straight = forward / (seg.length - 1);

    if (
      dx > MIN_DISTANCE &&
      dx / seconds > MIN_SPEED &&
      dy < dx * MAX_VERTICAL &&
      straight >= MIN_STRAIGHT
    ) {
      lastFire = t;
      buffer = [];
      return "swipe_left";
    }
    return null;
  }

  // Call when the hand disappears so old points don't mix with new ones.
  update.reset = () => { buffer = []; };
  return update;
}