import { createSwipeDetector } from "./swipe";
import { createGestureFilter } from "./gestureFilter";
import { resample, bestWindow, WINDOW_MS } from "./sequence";
import { useRef, useEffect, useState } from "react";
import {
  FilesetResolver,
  HandLandmarker,
  DrawingUtils,
} from "@mediapipe/tasks-vision";
import TechText from "./components/TechText";
import { normalizeLandmarks } from "./normalize";

const CLASSES = ["open_palm", "thumbs_up", "two_fingers", "pinch", "none"];
const KEY_TO_CLASS = { 1: "open_palm", 2: "thumbs_up", 3: "two_fingers", 4: "pinch", 5: "none" };

const SAVE_INTERVAL_MS = 100;
const API = "http://127.0.0.1:8000";
const PREDICT_INTERVAL_MS = 66;   // about 15 predictions per second

function App() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const [status, setStatus] = useState("Loading hand model...");

  // --- Static gesture recording ---
  const activeLabelRef = useRef(null);
  const samplesRef = useRef([]);
  const lastSaveRef = useRef(0);
  const [counts, setCounts] = useState(
    Object.fromEntries(CLASSES.map((c) => [c, 0]))
  );
  const [recording, setRecording] = useState(null);

  // --- Live prediction ---
  const predictBusyRef = useRef(false);
  const lastPredictRef = useRef(0);
  const [prediction, setPrediction] = useState({ gesture: "waiting...", confidence: 0 });
  const filterRef = useRef(createGestureFilter());
  const [stable, setStable] = useState({ gesture: "none", progress: 0 });

  // --- Swipe sequence recording ---
  const seqBufferRef = useRef([]);
  const capturingRef = useRef(null);
  const negHeldRef = useRef(false);
  const lastNegSaveRef = useRef(0);
  const seqSamplesRef = useRef([]);
  const [seqCounts, setSeqCounts] = useState({ swipe_left: 0, no_swipe: 0 });
  const [seqMsg, setSeqMsg] = useState("Press 6 then swipe left. Hold 7 for non-swipes.");

  useEffect(() => {
    let handLandmarker = null;
    let rafId = 0;
    let stream = null;
    let cancelled = false;
    let lastVideoTime = -1;
    const detectSwipe = createSwipeDetector();

    function onKeyDown(e) {
      if (e.key === "6" && !e.repeat) {
        capturingRef.current = { startT: performance.now(), points: [] };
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
        setSeqMsg("Press 6 then swipe left. Hold 7 for non-swipes.");
        return;
      }
      if (KEY_TO_CLASS[e.key] === activeLabelRef.current) {
        activeLabelRef.current = null;
        setRecording(null);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);

    async function start() {
      try {
        const vision = await FilesetResolver.forVisionTasks("/mediapipe");
        handLandmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: { modelAssetPath: "/mediapipe/hand_landmarker.task" },
          runningMode: "VIDEO",
          numHands: 1,
        });
        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 640, height: 480 },
        });
        if (cancelled) return;
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
        loop();
      } catch (err) {
        console.error(err);
        setStatus("Error: " + err.message);
      }
    }

    function loop() {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || cancelled) return;

      if (video.currentTime !== lastVideoTime) {
        lastVideoTime = video.currentTime;
        const now = performance.now();
        const result = handLandmarker.detectForVideo(video, now);

        const ctx = canvas.getContext("2d");
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        const drawing = new DrawingUtils(ctx);

        const hand = result.landmarks[0];
        if (hand) {
          // Palm centre: steadier than a single landmark.
          const palm = [0, 5, 9, 13, 17].map((i) => hand[i]);
          const px = palm.reduce((s, p) => s + p.x, 0) / 5;
          const py = palm.reduce((s, p) => s + p.y, 0) / 5;
          const swipe = detectSwipe(px, py, now);
          if (swipe) console.log("SWIPE LEFT", Date.now());

          // ---- Swipe sequence recording ----
          const point = { t: now, x: px, y: py };
          const buf = seqBufferRef.current;
          buf.push(point);
          while (buf.length && now - buf[0].t > WINDOW_MS + 100) buf.shift();

          const cap = capturingRef.current;
          if (cap) {
            cap.points.push(point);
            if (now - cap.startT >= 1000) {
              capturingRef.current = null;
              const win = bestWindow(cap.points);
              if (win) {
                seqSamplesRef.current.push({ label: "swipe_left", features: resample(win) });
                setSeqCounts((c) => ({ ...c, swipe_left: c.swipe_left + 1 }));
                setSeqMsg("Saved a swipe. Press 6 for the next one.");
              } else {
                setSeqMsg("No clear left swipe seen, not saved. Try again.");
              }
            }
          }
          if (
            negHeldRef.current &&
            now - lastNegSaveRef.current >= 150 &&
            buf.length > 5 &&
            buf[buf.length - 1].t - buf[0].t >= WINDOW_MS - 50
          ) {
            seqSamplesRef.current.push({ label: "no_swipe", features: resample(buf) });
            lastNegSaveRef.current = now;
            setSeqCounts((c) => ({ ...c, no_swipe: c.no_swipe + 1 }));
          }

          drawing.drawConnectors(hand, HandLandmarker.HAND_CONNECTIONS, {
            color: "#1ed760",
            lineWidth: 3,
          });
          drawing.drawLandmarks(hand, { color: "#ffffff", radius: 3 });

          const handedness = result.handedness[0]?.[0]?.categoryName;
          setStatus("Hand label: " + handedness);

          // ---- Ask the backend what gesture this is ----
          if (!predictBusyRef.current && now - lastPredictRef.current >= PREDICT_INTERVAL_MS) {
            const f = normalizeLandmarks(hand, handedness);
            if (f) {
              predictBusyRef.current = true;
              lastPredictRef.current = now;
              fetch(API + "/predict", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ features: f }),
              })
                .then((r) => {
                  if (!r.ok) throw new Error("HTTP " + r.status);
                  return r.json();
                })
                .then((d) => {
                  setPrediction({ gesture: d.gesture, confidence: d.confidence });
                  const r = filterRef.current(d.gesture, d.confidence, performance.now());
                  setStable({ gesture: r.stable, progress: r.progress });
                  if (r.fire) console.log("WOULD FIRE:", r.fire);
                })
                .catch((err) => {
                  console.error("predict failed:", err);
                  setPrediction({ gesture: "backend error: " + err.message, confidence: 0 });
                })
                .finally(() => { predictBusyRef.current = false; });
            }
          }

          // ---- Static gesture recording ----
          const label = activeLabelRef.current;
          if (label && now - lastSaveRef.current >= SAVE_INTERVAL_MS) {
            const features = normalizeLandmarks(hand, handedness);
            if (features) {
              samplesRef.current.push({ label, features });
              lastSaveRef.current = now;
              setCounts((prev) => ({ ...prev, [label]: prev[label] + 1 }));
            }
          }
        } else {
          seqBufferRef.current = [];
          detectSwipe.reset();
          filterRef.current.reset();
          setStable({ gesture: "none", progress: 0 });
          setStatus("No hand detected");
          setPrediction((p) => (p.gesture === "no hand" ? p : { gesture: "no hand", confidence: 0 }));
        }
      }
      rafId = requestAnimationFrame(loop);
    }

    start();

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      if (stream) stream.getTracks().forEach((t) => t.stop());
      if (handLandmarker) handLandmarker.close();
    };
  }, []);

  function downloadCsv() {
    const header = ["label", ...Array.from({ length: 63 }, (_, i) => "f" + i)];
    const rows = samplesRef.current.map((s) =>
      [s.label, ...s.features.map((v) => v.toFixed(5))].join(",")
    );
    const csv = [header.join(","), ...rows].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "gesture_data_" + Date.now() + ".csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  function clearAll() {
    if (!window.confirm("Delete all unsaved samples?")) return;
    samplesRef.current = [];
    setCounts(Object.fromEntries(CLASSES.map((c) => [c, 0])));
  }

  function undoLast() {
    const removed = samplesRef.current.splice(-20);
    if (removed.length === 0) return;
    setCounts((prev) => {
      const next = { ...prev };
      for (const s of removed) next[s.label] -= 1;
      return next;
    });
  }

  function downloadSwipeCsv() {
    const header = ["label", ...Array.from({ length: 40 }, (_, i) => "s" + i)];
    const rows = seqSamplesRef.current.map((s) =>
      [s.label, ...s.features.map((v) => v.toFixed(5))].join(",")
    );
    const csv = [header.join(","), ...rows].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "swipe_data_" + Date.now() + ".csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <div style={{ padding: 20, display: "flex", flexDirection: "column", alignItems: "center" }}>
      <div style={{ width: "100%", maxWidth: 640, height: 140, position: "relative" }}>
        <TechText
          text="GestureGroove"
          fontSize={90}
          fontWeight={700}
          letterSpacing={0.02}
          align="center"
          color="#1ed760"
          accentColor="#1ed760"
          reveal="letter"
          intro="type"
          introDuration={2}
          guides={false}
        />
      </div>
      <div style={{ width: 320, margin: "4px 0 8px" }}>
        <div style={{ fontSize: 14, marginBottom: 4 }}>
          Confirmed gesture: <b>{stable.gesture}</b>
        </div>
        <div style={{ height: 8, background: "#ddd", borderRadius: 4 }}>
          <div style={{ height: 8, width: stable.progress * 100 + "%", background: "#1ed760", borderRadius: 4 }} />
        </div>
      </div>

      <p>{status}</p>

      {/* The live gesture label: own background so it is always visible. */}
      <div
        style={{
          minWidth: 320,
          padding: "10px 24px",
          margin: "6px 0",
          borderRadius: 12,
          background: "#191414",
          color: "#1ed760",
          fontSize: 28,
          fontWeight: 700,
          textAlign: "center",
        }}
      >
        {prediction.gesture}
        {prediction.confidence > 0 && (
          <span style={{ fontSize: 16, marginLeft: 10, color: "#ffffff" }}>
            {(prediction.confidence * 100).toFixed(0)}%
          </span>
        )}
      </div>

      <p style={{ minHeight: 24, fontWeight: 700, color: recording ? "#e22134" : "inherit" }}>
        {recording ? "● RECORDING: " + recording : "Hold a key 1-5 to record"}
      </p>

      <div style={{ position: "relative", width: 640, height: 480 }}>
        <video ref={videoRef} playsInline muted width="640" height="480"
          style={{ position: "absolute", left: 0, top: 0 }} />
        <canvas ref={canvasRef} width="640" height="480"
          style={{ position: "absolute", left: 0, top: 0 }} />
      </div>

      <table style={{ marginTop: 16, borderCollapse: "collapse" }}>
        <tbody>
          {CLASSES.map((c, i) => (
            <tr key={c}>
              <td style={{ padding: "2px 12px" }}>Key {i + 1}</td>
              <td style={{ padding: "2px 12px" }}>{c}</td>
              <td style={{ padding: "2px 12px", textAlign: "right" }}>{counts[c]}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={2} style={{ padding: "2px 12px", fontWeight: 700 }}>Total</td>
            <td style={{ padding: "2px 12px", textAlign: "right", fontWeight: 700 }}>{total}</td>
          </tr>
        </tbody>
      </table>

      <p style={{ fontWeight: 700, color: seqMsg.startsWith("●") ? "#e22134" : "inherit" }}>
        {seqMsg}
      </p>
      <p>
        swipe_left: {seqCounts.swipe_left} | no_swipe: {seqCounts.no_swipe}{" "}
        <button onClick={downloadSwipeCsv}
          disabled={seqCounts.swipe_left + seqCounts.no_swipe === 0}>
          Download swipe CSV
        </button>
      </p>

      <div style={{ marginTop: 12, display: "flex", gap: 12 }}>
        <button onClick={downloadCsv} disabled={total === 0}>Download CSV</button>
        <button onClick={clearAll} disabled={total === 0}>Clear all</button>
        <button onClick={undoLast} disabled={total === 0}>Undo last 20</button>
      </div>
    </div>
  );
}

export default App;