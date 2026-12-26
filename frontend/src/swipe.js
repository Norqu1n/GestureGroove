// Fast swipe detector: compares where the hand STARTED and where it ENDED
// inside a short window. It needs only 2 points, so it still works when
// MediaPipe loses the hand in the middle of a fast swipe.

const WINDOW_MS = 600;      // look back 0.6 s
const MIN_DISTANCE = 0.25;  // must travel 25% of the image width
const MIN_SPEED = 0.5;      // image widths per second (filters slow drifts)
const MAX_VERTICAL = 0.8;   // up/down movement must be under 80% of sideways
const COOLDOWN_MS = 1000;   // ignore motion for 1 s after a swipe

export function createSwipeDetector() {
  let buffer = [];
  let lastFire = -Infinity;

  function update(x, y, t) {
    buffer.push({ t, x, y });
    while (buffer.length && t - buffer[0].t > WINDOW_MS) buffer.shift();

    if (t - lastFire < COOLDOWN_MS) return null;
    if (buffer.length < 2) return null;

    // START = the point with the lowest x in the window.
    // END = the newest point.
    // Your LEFT swipe makes image x INCREASE (the video is not mirrored).
    let start = buffer[0];
    for (const p of buffer) if (p.x < start.x) start = p;
    const end = buffer[buffer.length - 1];

    const dx = end.x - start.x;
    const dy = Math.abs(end.y - start.y);
    const seconds = (end.t - start.t) / 1000;
    if (seconds < 0.05) return null;

    if (dx > MIN_DISTANCE && dx / seconds > MIN_SPEED && dy < dx * MAX_VERTICAL) {
      lastFire = t;
      buffer = [];
      return "swipe_left";
    }
    return null;
  }

  update.reset = () => { buffer = []; };
  return update;
}


