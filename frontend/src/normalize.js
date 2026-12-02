// Turns 21 MediaPipe landmarks into 63 numbers (x, y, z for each point)
// that describe hand SHAPE only, ignoring position, size, and which hand.
//
// hand       = array of 21 objects like { x, y, z }
// handedness = "Left" or "Right", the label MediaPipe gives that hand
// Returns an array of 63 numbers, or null if the hand is unusable.
export function normalizeLandmarks(hand, handedness) {
  if (!hand || hand.length !== 21) return null;

  const wrist = hand[0];   // landmark 0: our new origin
  const ref = hand[9];     // landmark 9: base of the middle finger

  // Wrist-to-landmark-9 distance is our "hand size" ruler.
  const scale = Math.hypot(
    ref.x - wrist.x,
    ref.y - wrist.y,
    ref.z - wrist.z
  );
  if (scale < 1e-6) return null;   // broken data, avoid dividing by 0

  // NEW: mirror hands labelled "Left" so they look like "Right" hands.
  // sign is -1 for Left (flips x), +1 otherwise (leaves x alone).
  const sign = handedness === "Left" ? -1 : 1;

  const features = [];
  for (const p of hand) {
    features.push((sign * (p.x - wrist.x)) / scale);
    features.push((p.y - wrist.y) / scale);
    features.push((p.z - wrist.z) / scale);
  }
  return features;
}