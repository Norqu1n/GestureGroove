
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import AuroraBackground from "./components/AuroraBackground";
import ShinyText from "./components/ShinyText";
import SpotlightCard from "./components/SpotlightCard";
import TechText from "./components/TechText";
import { bestWindow, resample, WINDOW_MS } from "./sequence";
import { createSwipeDetector } from "./swipe";

const CLASSES = ["open_palm", "thumbs_up", "two_fingers", "pinch", "none"];

const KEY_TO_CLASS = {
  1: "open_palm",
  2: "thumbs_up",
  3: "two_fingers",
  4: "pinch",
  5: "none",
};

const SAVE_INTERVAL_MS = 100;
const API = "http://127.0.0.1:8000";
const PREDICT_INTERVAL_MS = 66;
const SWIPE_INTERVAL_MS = 50;
const SWIPE_CONSEC = 1;
const SWIPE_COOLDOWN_MS = 800;

const GUIDE = [
  { key: "open_palm", icon: "✋", name: "Open palm", action: "Play / Pause" },
  { key: "thumbs_up", icon: "👍", name: "Thumbs up", action: "Like song" },
  { key: "two_fingers", icon: "✌️", name: "Two fingers", action: "Next track" },
  { key: "swipe_left", icon: "👈", name: "Swipe left", action: "Previous track" },
  { key: "pinch", icon: "🤏", name: "Pinch", action: "Mute / Unmute" },
];

const GREEN = "#1ed760";
const RED = "#e22134";
const SPOT = "rgba(30, 215, 96, 0.18)";
const LABEL = { fontSize: 12, color: "#b3b3b3", letterSpacing: 1 };

function App() {
  const [status, setStatus] = useState("Loading hand model...");
  const [fx, setFx] = useState(true);

  const [showDev, setShowDev] = useState(false);
  const showDevRef = useRef(false);

  const activeLabelRef = useRef(null);
  const samplesRef = useRef([]);
  const lastSaveRef = useRef(0);

  const [counts, setCounts] = useState(
    Object.fromEntries(CLASSES.map((c) => [c, 0]))
  );

  const [recording, setRecording] = useState(null);

  const predictBusyRef = useRef(false);
  const lastPredictRef = useRef(0);

  const [prediction, setPrediction] = useState({
    gesture: "waiting...",
    confidence: 0,
  });

  const [stable, setStable] = useState({
    gesture: "none",
    progress: 0,
  });

  const [lastAction, setLastAction] = useState("No action yet");
  const [track, setTrack] = useState(null);

  const [isConnected, setIsConnected] = useState(true);
  const isConnectedRef = useRef(true);
  const [connectionBusy, setConnectionBusy] = useState(false);

  const [flash, setFlash] = useState(null);

  // PICTURE-IN-PICTURE CAMERA
  const [pipWindow, setPipWindow] = useState(null);
  const pipWindowRef = useRef(null);

  const swipeBusyRef = useRef(false);
  const lastSwipeCheckRef = useRef(0);
  const swipeHitsRef = useRef(0);
  const lastSwipeFireRef = useRef(0);
  const lockUntilRef = useRef(0);
  const lastHandSeenRef = useRef(0);

  const seqBufferRef = useRef([]);
  const capturingRef = useRef(null);
  const negHeldRef = useRef(false);
  const lastNegSaveRef = useRef(0);
  const seqSamplesRef = useRef([]);

  const [seqCounts, setSeqCounts] = useState({
    swipe_left: 0,
    no_swipe: 0,
  });

  const [seqMsg, setSeqMsg] = useState(
    "Press 6 then swipe left. Hold 7 for non-swipes."
  );

  // CONNECT / DISCONNECT
  async function toggleConnection() {
    if (connectionBusy) return;

    setConnectionBusy(true);

    const previousState = isConnectedRef.current;

    try {
      if (previousState) {
        // DISCONNECT

        // Immediately block gesture processing and Spotify commands.
        isConnectedRef.current = false;
        setIsConnected(false);

        // Stop developer recording.
        activeLabelRef.current = null;
        setRecording(null);
        capturingRef.current = null;
        negHeldRef.current = false;

        // Clear previous gesture and swipe data.
        seqBufferRef.current = [];
        setFlash(null);

        const response = await fetch(API + "/vision/stop", {
          method: "POST",
        });

        if (!response.ok) {
          throw new Error("Could not stop camera");
        }

        setStatus("Disconnected");

        setPrediction({
          gesture: "waiting...",
          confidence: 0,
        });

        setStable({
          gesture: "none",
          progress: 0,
        });

        setLastAction("Gesture controls disconnected");

        setSeqMsg(
          "Press 6 then swipe left. Hold 7 for non-swipes."
        );
      } else {
        // CONNECT

        const response = await fetch(API + "/vision/start", {
          method: "POST",
        });

        if (!response.ok) {
          throw new Error("Could not start camera");
        }

        // Only mark connected after backend confirms success.
        isConnectedRef.current = true;
        setIsConnected(true);

        // Reset old gesture data.
        seqBufferRef.current = [];
        capturingRef.current = null;
        negHeldRef.current = false;

        setPrediction({
          gesture: "waiting...",
          confidence: 0,
        });

        setStable({
          gesture: "none",
          progress: 0,
        });

        setStatus("Camera starting...");
        setLastAction("Connected");
      }
    } catch (error) {
      console.error("Connection error:", error);

      // Restore the previous connection state if the request failed.
      isConnectedRef.current = previousState;
      setIsConnected(previousState);

      setLastAction("Connection failed: " + error.message);

      if (previousState) {
        setStatus("Camera connection error");
      }
    } finally {
      setConnectionBusy(false);
    }
  }

  // OPEN / CLOSE FLOATING CAMERA WINDOW
  async function togglePictureInPicture() {
    // Close the floating window if it is already open.
    if (pipWindowRef.current && !pipWindowRef.current.closed) {
      pipWindowRef.current.close();
      return;
    }

    // Check browser support.
    if (!window.documentPictureInPicture) {
      alert(
        "Picture-in-Picture is not supported. Please use a recent version of Chrome."
      );
      return;
    }

    try {
      const pip = await window.documentPictureInPicture.requestWindow({
        width: 480,
        height: 360,
      });

      pip.document.title = "GestureGroove - Floating Camera";

      Object.assign(pip.document.body.style, {
        margin: "0",
        padding: "0",
        background: "#0b0b0b",
        color: "#ffffff",
        overflow: "hidden",
        fontFamily: "Arial, sans-serif",
      });

      // Track when the user closes the floating window.
      pip.addEventListener("pagehide", () => {
        pipWindowRef.current = null;
        setPipWindow(null);
      });

      pipWindowRef.current = pip;
      setPipWindow(pip);
    } catch (error) {
      console.error("Could not open floating camera:", error);
      alert("Could not open the floating camera window.");
    }
  }

  useEffect(() => {
    let cancelled = false;
    let pollTimer = null;
    let trackTimer = null;

    let lastEventId = 0;
    let lastSwipeCheck = 0;
    let lastSwipeFire = 0;
    let lastNegSave = 0;
    let lastSample = 0;

    let busy = false;

    const detectSwipe = createSwipeDetector();

    // Spotify controls are automatically enabled while connected.
    async function sendControl(gesture) {
      if (!isConnectedRef.current) return;

      setFlash(gesture);
      setTimeout(() => setFlash(null), 900);

      try {
        const r = await fetch(API + "/control", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ gesture }),
        });

        const d = await r.json();

        const hints = {
          ok: "done",
          not_logged_in: "not logged in: visit /login",
          no_active_device: "no active device: press play in Spotify once",
          no_device_or_unsupported: "this device does not support that",
          forbidden_or_premium_required: "Spotify refused (403)",
          rate_limited: "too many requests, slow down",
        };

        setLastAction(
          gesture + ": " + (hints[d.status] || d.status)
        );

        if (d.current_track) {
          setTrack(d.current_track);
        }
      } catch {
        setLastAction(gesture + ": backend offline");
      }
    }

    function fireSwipe(source, confidence) {
      const now = performance.now();

      if (!isConnectedRef.current) return;
      if (now - lastSwipeFire < SWIPE_COOLDOWN_MS) return;

      lastSwipeFire = now;
      seqBufferRef.current = [];

      console.log(
        "FIRE: swipe_left via",
        source,
        confidence ?? ""
      );

      sendControl("swipe_left");
    }

    function onKeyDown(e) {
      if (!showDevRef.current || !isConnectedRef.current) return;

      if (e.key === "6" && !e.repeat) {
        capturingRef.current = {
          startT: performance.now(),
          points: [],
        };

        setSeqMsg("● SWIPE LEFT NOW");
        return;
      }

      if (e.key === "7") {
        negHeldRef.current = true;
        setSeqMsg("● RECORDING no_swipe");
        return;
      }

      const label = KEY_TO_CLASS[e.key];

      if (label) {
        activeLabelRef.current = label;
        setRecording(label);
      }
    }

    function onKeyUp(e) {
      if (e.key === "7") {
        negHeldRef.current = false;
        setSeqMsg(
          "Press 6 then swipe left. Hold 7 for non-swipes."
        );
        return;
      }

      if (KEY_TO_CLASS[e.key] === activeLabelRef.current) {
        activeLabelRef.current = null;
        setRecording(null);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);

    async function pollVision() {
      if (cancelled || busy || !isConnectedRef.current) return;

      busy = true;

      try {
        const response = await fetch(API + "/vision/latest");

        if (!response.ok) {
          throw new Error("Vision API unavailable");
        }

        const data = await response.json();

        // Ignore responses that arrive after disconnection.
        if (cancelled || !isConnectedRef.current) return;

        if (data.error) {
          setStatus(data.error);
          return;
        }

        const now = performance.now();

        if (data.hand_detected && data.features) {
          setStatus("Hand detected (" + data.handedness + ")");

          setPrediction({
            gesture: data.raw_gesture,
            confidence: data.confidence,
          });

          setStable({
            gesture: data.gesture,
            progress: data.progress,
          });

          if (data.event_id > lastEventId) {
            lastEventId = data.event_id;

            if (data.fired) {
              sendControl(data.fired);
            }
          }

          const label = activeLabelRef.current;

          if (label && now - lastSample >= SAVE_INTERVAL_MS) {
            samplesRef.current.push({
              label,
              features: data.features,
            });

            lastSample = now;

            setCounts((prev) => ({
              ...prev,
              [label]: prev[label] + 1,
            }));
          }

          if (data.palm) {
            const point = {
              t: now,
              x: data.palm.x,
              y: data.palm.y,
            };

            const buf = seqBufferRef.current;
            buf.push(point);

            while (
              buf.length &&
              now - buf[0].t > WINDOW_MS + 100
            ) {
              buf.shift();
            }

            const swipe = detectSwipe(
              point.x,
              point.y,
              now
            );

            if (swipe) {
              fireSwipe("rule");
            }

            const cap = capturingRef.current;

            if (cap) {
              cap.points.push(point);

              if (now - cap.startT >= 1000) {
                capturingRef.current = null;

                const win = bestWindow(cap.points);

                if (win) {
                  seqSamplesRef.current.push({
                    label: "swipe_left",
                    features: resample(win),
                  });

                  setSeqCounts((c) => ({
                    ...c,
                    swipe_left: c.swipe_left + 1,
                  }));

                  setSeqMsg(
                    "Saved a swipe. Press 6 for the next one."
                  );
                } else {
                  setSeqMsg(
                    "No clear left swipe seen, not saved. Try again."
                  );
                }
              }
            }

            if (
              negHeldRef.current &&
              now - lastNegSave >= 150 &&
              buf.length > 5 &&
              buf[buf.length - 1].t - buf[0].t >= WINDOW_MS - 50
            ) {
              seqSamplesRef.current.push({
                label: "no_swipe",
                features: resample(buf),
              });

              lastNegSave = now;

              setSeqCounts((c) => ({
                ...c,
                no_swipe: c.no_swipe + 1,
              }));
            }

            const win = buf.filter(
              (p) => now - p.t <= WINDOW_MS
            );

            if (
              win.length > 5 &&
              win[win.length - 1].t - win[0].t >= WINDOW_MS - 100 &&
              now - lastSwipeCheck >= SWIPE_INTERVAL_MS &&
              now - lastSwipeFire >= SWIPE_COOLDOWN_MS
            ) {
              lastSwipeCheck = now;

              fetch(API + "/predict_swipe", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  sequence: resample(win),
                }),
              })
                .then((r) => {
                  if (!r.ok) {
                    throw new Error("Swipe prediction failed");
                  }

                  return r.json();
                })
                .then((d) => {
                  // Ignore delayed predictions after disconnect.
                  if (!isConnectedRef.current) return;

                  if (d.gesture === "swipe_left") {
                    fireSwipe("lstm", d.confidence);
                  }
                })
                .catch((err) => console.error(err));
            }
          }
        } else {
          setStatus("No hand detected");

          setPrediction({
            gesture: "no hand",
            confidence: 0,
          });

          setStable({
            gesture: "none",
            progress: 0,
          });

          seqBufferRef.current = [];
          detectSwipe.reset();
        }
      } catch (err) {
        if (!cancelled && isConnectedRef.current) {
          console.error("Vision polling failed:", err);
          setStatus("Connecting to Python camera...");
        }
      } finally {
        busy = false;
      }
    }

    async function updateTrack() {
      if (!isConnectedRef.current) return;

      try {
        const r = await fetch(API + "/current");

        if (!isConnectedRef.current) return;

        if (r.ok) {
          const d = await r.json();

          if (isConnectedRef.current && d.current_track) {
            setTrack(d.current_track);
          }
        }
      } catch {
        // Spotify may not be connected yet.
      }
    }

    pollTimer = setInterval(pollVision, 40);
    trackTimer = setInterval(updateTrack, 3000);

    updateTrack();

    return () => {
      cancelled = true;

      clearInterval(pollTimer);
      clearInterval(trackTimer);

      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, []);

  // DOWNLOAD STATIC GESTURE CSV
  function downloadCsv() {
    const header = [
      "label",
      ...Array.from({ length: 63 }, (_, i) => "f" + i),
    ];

    const rows = samplesRef.current.map((s) =>
      [s.label, ...s.features.map((v) => v.toFixed(5))].join(",")
    );

    const csv = [header.join(","), ...rows].join("\n");

    const url = URL.createObjectURL(
      new Blob([csv], { type: "text/csv" })
    );

    const a = document.createElement("a");
    a.href = url;
    a.download = "gesture_data_" + Date.now() + ".csv";
    a.click();

    URL.revokeObjectURL(url);
  }

  function clearAll() {
    if (!window.confirm("Delete all unsaved samples?")) return;

    samplesRef.current = [];

    setCounts(
      Object.fromEntries(CLASSES.map((c) => [c, 0]))
    );
  }

  function undoLast() {
    const removed = samplesRef.current.splice(-20);

    if (removed.length === 0) return;

    setCounts((prev) => {
      const next = { ...prev };

      for (const s of removed) {
        next[s.label] -= 1;
      }

      return next;
    });
  }

  // DOWNLOAD SWIPE CSV
  function downloadSwipeCsv() {
    const header = [
      "label",
      ...Array.from({ length: 40 }, (_, i) => "s" + i),
    ];

    const rows = seqSamplesRef.current.map((s) =>
      [s.label, ...s.features.map((v) => v.toFixed(5))].join(",")
    );

    const csv = [header.join(","), ...rows].join("\n");

    const url = URL.createObjectURL(
      new Blob([csv], { type: "text/csv" })
    );

    const a = document.createElement("a");
    a.href = url;
    a.download = "swipe_data_" + Date.now() + ".csv";
    a.click();

    URL.revokeObjectURL(url);
  }

  const total = Object.values(counts).reduce(
    (a, b) => a + b,
    0
  );

  const activeKey =
    flash || (stable.gesture !== "none" ? stable.gesture : null);

  const noHand = status === "No hand detected";

  return (
    <div
      style={{
        position: "relative",
        minHeight: "100vh",
        background: "#0b0b0b",
        color: "#ffffff",
      }}
    >
      {fx && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 0,
            pointerEvents: "none",
          }}
        >
          <AuroraBackground />
        </div>
      )}

      <div
        style={{
          position: "relative",
          zIndex: 2,
          padding: "16px 20px 40px",
        }}
      >
        {/* HEADER */}
        <div
          style={{
            width: "100%",
            maxWidth: 640,
            height: 120,
            margin: "0 auto",
            position: "relative",
          }}
        >
          <TechText
            text="GestureGroove"
            fontSize={80}
            fontWeight={700}
            letterSpacing={0.02}
            align="center"
            color={GREEN}
            accentColor={GREEN}
            reveal="letter"
            intro="type"
            introDuration={2}
            guides={false}
          />
        </div>

        <div style={{ textAlign: "center", marginTop: 4 }}>
          <ShinyText
            text="Control Spotify with your hands"
            speed={4}
            className="gg-tagline"
          />
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 20,
            justifyContent: "center",
            marginTop: 16,
          }}
        >
          {/* WEBCAM SECTION */}
          <div>
            <div
              style={{
                position: "relative",
                width: 640,
                height: 480,
                borderRadius: 14,
                overflow: "hidden",
                background: "#000",
                border: "1px solid #262626",
              }}
            >
              <img
                src={API + "/video_feed"}
                alt="Live webcam feed"
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                }}
              />

              {/* CAMERA STATUS */}
              <div
                style={{
                  position: "absolute",
                  right: 12,
                  top: 12,
                  padding: "4px 12px",
                  borderRadius: 20,
                  background: "rgba(0,0,0,0.6)",
                  fontSize: 13,
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: 4,
                    background: isConnected
                      ? noHand
                        ? "#777"
                        : GREEN
                      : RED,
                  }}
                />

                {status}
              </div>

              {/* GESTURE PREDICTION */}
              <div
                style={{
                  position: "absolute",
                  left: 12,
                  bottom: 12,
                  padding: "6px 14px",
                  borderRadius: 20,
                  background: "rgba(0,0,0,0.65)",
                  fontSize: 16,
                  fontWeight: 700,
                  color: GREEN,
                }}
              >
                {prediction.gesture}

                {prediction.confidence > 0 && (
                  <span
                    style={{
                      marginLeft: 8,
                      fontSize: 13,
                      color: "#fff",
                    }}
                  >
                    {(prediction.confidence * 100).toFixed(0)}%
                  </span>
                )}
              </div>

              {/* DISCONNECTED OVERLAY */}
              {!isConnected && (
                <div
                  style={{
                    position: "absolute",
                    inset: 0,
                    background: "rgba(0,0,0,0.65)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 22,
                    fontWeight: 700,
                    color: "#fff",
                  }}
                >
                  CAMERA DISCONNECTED
                </div>
              )}
            </div>

            {/* CONNECT / DISCONNECT BUTTON */}
            <div
              style={{
                width: "100%",
                display: "flex",
                justifyContent: "center",
                marginTop: 16,
              }}
            >
              <button
                onClick={toggleConnection}
                disabled={connectionBusy}
                style={{
                  padding: "12px 32px",
                  borderRadius: 30,
                  border: "none",
                  background: isConnected ? RED : GREEN,
                  color: "#fff",
                  fontSize: 15,
                  fontWeight: 700,
                  cursor: connectionBusy ? "wait" : "pointer",
                  opacity: connectionBusy ? 0.6 : 1,
                }}
              >
                {connectionBusy
                  ? "Please wait..."
                  : isConnected
                    ? "Disconnect"
                    : "Connect"}
              </button>
            </div>

            {/* FLOATING CAMERA BUTTON */}
            <div
              style={{
                display: "flex",
                justifyContent: "center",
                marginTop: 10,
              }}
            >
              <button
                onClick={togglePictureInPicture}
                style={{
                  padding: "10px 26px",
                  borderRadius: 30,
                  border: "1px solid #1ed760",
                  background: "rgba(30, 215, 96, 0.12)",
                  color: GREEN,
                  fontSize: 14,
                  fontWeight: 700,
                  cursor: "pointer",
                }}
              >
                {pipWindow && !pipWindow.closed
                  ? "Close Floating Camera"
                  : "Open Floating Camera"}
              </button>
            </div>
          </div>

          {/* RIGHT SIDEBAR */}
          <div
            style={{
              width: 340,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            {/* NOW PLAYING */}
            <SpotlightCard
              className="gg-card"
              spotlightColor={SPOT}
            >
              <div style={LABEL}>NOW PLAYING</div>

              <div
                style={{
                  fontSize: 18,
                  fontWeight: 700,
                  marginTop: 6,
                }}
              >
                {track ? track.name : "Nothing detected"}
              </div>

              <div
                style={{
                  fontSize: 14,
                  color: "#b3b3b3",
                }}
              >
                {track
                  ? track.artist +
                    (track.is_playing ? "" : "  (paused)")
                  : "Play a song in Spotify"}
              </div>
            </SpotlightCard>

            {/* CONFIRMED GESTURE */}
            <SpotlightCard
              className="gg-card"
              spotlightColor={SPOT}
            >
              <div style={LABEL}>CONFIRMED GESTURE</div>

              <div
                style={{
                  fontSize: 22,
                  fontWeight: 700,
                  margin: "6px 0 10px",
                  color: GREEN,
                }}
              >
                {stable.gesture === "none" ? (
                  noHand ? (
                    "-"
                  ) : (
                    <ShinyText
                      text="Show a gesture..."
                      speed={3}
                    />
                  )
                ) : (
                  stable.gesture
                )}
              </div>

              <div
                style={{
                  height: 8,
                  background: "#333",
                  borderRadius: 4,
                }}
              >
                <div
                  style={{
                    height: 8,
                    width: stable.progress * 100 + "%",
                    background: GREEN,
                    borderRadius: 4,
                  }}
                />
              </div>

              <div
                style={{
                  fontSize: 13,
                  color: "#b3b3b3",
                  marginTop: 10,
                }}
              >
                Last action:{" "}
                <span style={{ color: "#fff" }}>
                  {lastAction}
                </span>
              </div>
            </SpotlightCard>

            {/* GESTURE GUIDE */}
            <SpotlightCard
              className="gg-card"
              spotlightColor={SPOT}
            >
              <div
                style={{
                  ...LABEL,
                  marginBottom: 8,
                }}
              >
                GESTURE GUIDE
              </div>

              {GUIDE.map((g) => (
                <div
                  key={g.key}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "6px 8px",
                    borderRadius: 8,
                    background:
                      activeKey === g.key
                        ? "rgba(30,215,96,0.18)"
                        : "transparent",
                    border:
                      activeKey === g.key
                        ? "1px solid " + GREEN
                        : "1px solid transparent",
                  }}
                >
                  <span style={{ fontSize: 20, width: 28 }}>
                    {g.icon}
                  </span>

                  <span style={{ flex: 1, fontSize: 14 }}>
                    {g.name}
                  </span>

                  <span
                    style={{
                      fontSize: 13,
                      color: "#b3b3b3",
                    }}
                  >
                    {g.action}
                  </span>
                </div>
              ))}
            </SpotlightCard>

            {/* SETTINGS */}
            <SpotlightCard
              className="gg-card"
              spotlightColor={SPOT}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  flexWrap: "wrap",
                }}
              >
                <label
                  style={{
                    cursor: "pointer",
                    fontSize: 14,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={fx}
                    onChange={(e) => setFx(e.target.checked)}
                  />{" "}
                  Effects
                </label>

                <span
                  style={{
                    fontSize: 12,
                    color: isConnected ? GREEN : RED,
                  }}
                >
                  {isConnected
                    ? "Python camera connected"
                    : "Camera disconnected"}
                </span>
              </div>
            </SpotlightCard>
          </div>
        </div>

        {/* DEVELOPER TOOLS */}
        <div
          style={{
            maxWidth: 1000,
            margin: "28px auto 0",
            textAlign: "center",
          }}
        >
          <button
            onClick={() => {
              const next = !showDev;
              setShowDev(next);
              showDevRef.current = next;
            }}
          >
            {showDev
              ? "Hide developer tools"
              : "Developer tools (data recorder)"}
          </button>
        </div>

        {showDev && (
          <div
            style={{
              maxWidth: 640,
              margin: "16px auto 0",
              textAlign: "center",
            }}
          >
            <SpotlightCard
              className="gg-card"
              spotlightColor={SPOT}
            >
              <p
                style={{
                  fontWeight: 700,
                  color: recording ? RED : "#b3b3b3",
                  minHeight: 24,
                  margin: "0 0 8px",
                }}
              >
                {recording
                  ? "● RECORDING: " + recording
                  : "Hold a key 1-5 to record a static gesture"}
              </p>

              <table
                style={{
                  margin: "0 auto",
                  borderCollapse: "collapse",
                }}
              >
                <tbody>
                  {CLASSES.map((c, i) => (
                    <tr key={c}>
                      <td style={{ padding: "2px 12px" }}>
                        Key {i + 1}
                      </td>

                      <td style={{ padding: "2px 12px" }}>
                        {c}
                      </td>

                      <td
                        style={{
                          padding: "2px 12px",
                          textAlign: "right",
                        }}
                      >
                        {counts[c]}
                      </td>
                    </tr>
                  ))}

                  <tr>
                    <td
                      colSpan={2}
                      style={{
                        padding: "2px 12px",
                        fontWeight: 700,
                      }}
                    >
                      Total
                    </td>

                    <td
                      style={{
                        padding: "2px 12px",
                        textAlign: "right",
                        fontWeight: 700,
                      }}
                    >
                      {total}
                    </td>
                  </tr>
                </tbody>
              </table>

              {/* STATIC GESTURE RECORDING BUTTONS */}
              <div
                style={{
                  marginTop: 10,
                  display: "flex",
                  gap: 10,
                  justifyContent: "center",
                  flexWrap: "wrap",
                }}
              >
                <button
                  onClick={downloadCsv}
                  disabled={total === 0}
                >
                  Download CSV
                </button>

                <button
                  onClick={clearAll}
                  disabled={total === 0}
                >
                  Clear all
                </button>

                <button
                  onClick={undoLast}
                  disabled={total === 0}
                >
                  Undo last 20
                </button>
              </div>

              {/* SWIPE RECORDING */}
              <p
                style={{
                  fontWeight: 700,
                  marginTop: 16,
                  color: seqMsg.startsWith("●")
                    ? RED
                    : "#b3b3b3",
                }}
              >
                {seqMsg}
              </p>

              <p>
                swipe_left: {seqCounts.swipe_left} | no_swipe:{" "}
                {seqCounts.no_swipe}{" "}
                <button
                  onClick={downloadSwipeCsv}
                  disabled={
                    seqCounts.swipe_left +
                      seqCounts.no_swipe ===
                    0
                  }
                >
                  Download swipe CSV
                </button>
              </p>
            </SpotlightCard>
          </div>
        )}
      </div>

      {/* FLOATING CAMERA WINDOW CONTENT */}
      {pipWindow &&
        !pipWindow.closed &&
        createPortal(
          <div
            style={{
              width: "100%",
              height: "100%",
              position: "relative",
              background: "#000",
              overflow: "hidden",
            }}
          >
            <img
              src={API + "/video_feed"}
              alt="GestureGroove floating webcam"
              style={{
                width: "100%",
                height: "100%",
                objectFit: "contain",
              }}
            />

            {/* FLOATING CAMERA STATUS */}
            <div
              style={{
                position: "absolute",
                top: 10,
                left: 10,
                padding: "6px 12px",
                borderRadius: 20,
                background: "rgba(0,0,0,0.75)",
                color: isConnected ? GREEN : RED,
                fontSize: 12,
                fontWeight: 700,
              }}
            >
              {isConnected ? status : "CAMERA DISCONNECTED"}
            </div>

            {/* FLOATING GESTURE PREDICTION */}
            <div
              style={{
                position: "absolute",
                bottom: 10,
                left: 10,
                padding: "6px 12px",
                borderRadius: 20,
                background: "rgba(0,0,0,0.75)",
                color: GREEN,
                fontSize: 14,
                fontWeight: 700,
              }}
            >
              {prediction.gesture}

              {prediction.confidence > 0 &&
                ` · ${(prediction.confidence * 100).toFixed(0)}%`}
            </div>
          </div>,
          pipWindow.document.body
        )}
    </div>
  );
}

export default App;
