// Turns noisy per-frame predictions into rare, deliberate events.

  const WINDOW = 7;          // look at the last 7 predictions
  const MIN_VOTES = 5;       // at least 5 of them must agree
  const MIN_CONF = 0.8;      // below this confidence, count the frame as "none"
  const HOLD_MS = 400;       // the gesture must stay stable this long
  const COOLDOWN_MS = 1200;  // minimum gap between two actions

export function createGestureFilter() {
  let votes = [];
  let candidate = null;       // the gesture currently being held
  let candidateSince = 0;     // when it became the candidate
  let lastFire = -Infinity;
  let armed = true;           // false after a fire, until the hand returns to "none"

  function update(gesture, confidence, t) {
    // 1. Unsure predictions count as "none".
    votes.push(confidence >= MIN_CONF ? gesture : "none");
    if (votes.length > WINDOW) votes.shift();

    // 2. Majority vote over the window.
    const counts = {};
    for (const v of votes) counts[v] = (counts[v] || 0) + 1;
    let top = "none";
    let topCount = 0;
    for (const [g, n] of Object.entries(counts)) {
      if (n > topCount) { top = g; topCount = n; }
    }
    const stable = topCount >= MIN_VOTES ? top : "none";

    // 3. Back to "none" re-arms the filter and clears the candidate.
    if (stable === "none") {
      candidate = null;
      armed = true;
      return { stable, progress: 0, fire: null };
    }

    // 4. A new candidate starts its hold timer.
    if (stable !== candidate) {
      candidate = stable;
      candidateSince = t;
    }
    const held = t - candidateSince;
    const progress = Math.min(1, held / HOLD_MS);

    // 5. Fire once: held long enough, re-armed, and out of cooldown.
    if (armed && held >= HOLD_MS && t - lastFire >= COOLDOWN_MS) {
      lastFire = t;
      armed = false;
      return { stable, progress: 1, fire: stable };
    }
    return { stable, progress, fire: null };
  }

  // Call when the hand disappears.
  update.reset = () => {
    votes = [];
    candidate = null;
    armed = true;
  };
  return update;
}