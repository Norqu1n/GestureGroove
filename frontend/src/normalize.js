// Turns 21 MediaPipe landmarks into 63 numbers (x, y, z for each point)
// that describe hand SHAPE only, ignoring position and size.
//
// Input:  hand = array of 21 objects like { x, y, z }
// Output: array of 63 numbers, or null if the hand is unusable.
export function normalizeLandmarks(hand) {
  if (!hand || hand.length !== 21) return null;

  // Landmark 0 is the wrist: our new origin.
  const wrist = hand[0];

  // Landmark 9 is the base of the middle finger.
  // Wrist-to-landmark-9 distance is our "hand size" ruler.
  const ref = hand[9];
  const scale = Math.hypot(
    ref.x - wrist.x,
    ref.y - wrist.y,
    ref.z - wrist.z
  );

  // If the ruler has zero length, the data is broken. Avoid dividing by 0.
  if (scale < 1e-6) return null;

  const features = [];
  for (const point of hand) {
    // Translate (subtract wrist) then scale (divide by ruler).
    features.push((point.x - wrist.x) / scale);
    features.push((point.y - wrist.y) / scale);
    features.push((point.z - wrist.z) / scale);
  }
  return features;
}