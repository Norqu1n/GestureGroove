
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { supabase } from "./lib/supabase";

import AuroraBackground from "./components/AuroraBackground";
import ShinyText from "./components/ShinyText";
import SpotlightCard from "./components/SpotlightCard";
import TechText from "./components/TechText";
import { bestWindow, resample, WINDOW_MS } from "./sequence";
import { createSwipeDetector } from "./swipe";

const CLASSES = ["open_palm", "thumbs_up", "two_fingers", "pinch", "none"];
const CONFIRM_EXIT = true;

const KEY_TO_CLASS = {
  1: "open_palm",
  2: "thumbs_up",
  3: "two_fingers",
  4: "pinch",
  5: "none",
};

const SAVE_INTERVAL_MS = 100;

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const WS = import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000";

// Get the current Supabase access token for protected HTTP requests.
async function getAuthHeaders(extra = {}) {
  const { data, error } = await supabase.auth.getSession();

  if (error) throw error;

  const token = data?.session?.access_token;

  if (!token) {
    throw new Error("Login session expired. Please sign in again.");
  }

  return {
    ...extra,
    Authorization: `Bearer ${token}`,
  };
}

// Get the current Supabase access token for WebSocket authentication.
async function getAccessToken() {
  const { data, error } = await supabase.auth.getSession();

  if (error) throw error;

  const token = data?.session?.access_token;

  if (!token) {
    throw new Error("Login session expired. Please sign in again.");
  }

  return token;
}

const SWIPE_INTERVAL_MS = 50;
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

const LABEL = {
  fontSize: 12,
  color: "#b3b3b3",
  letterSpacing: 1,
};

function GestureGrooveApp() {
  const [status, setStatus] = useState("Loading hand model...");
  const [fx, setFx] = useState(true);
  const [exiting, setExiting] = useState(false);
  const [stopped, setStopped] = useState(false);

  // Developer tools
  const [showDev, setShowDev] = useState(false);
  const showDevRef = useRef(false);

  // Static gesture recording
  const activeLabelRef = useRef(null);
  const samplesRef = useRef([]);

  const [counts, setCounts] = useState(
    Object.fromEntries(CLASSES.map((c) => [c, 0]))
  );

  const [recording, setRecording] = useState(null);

  // Live state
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
  const [flash, setFlash] = useState(null);

  // Camera connection
  const [isConnected, setIsConnected] = useState(true);
  const isConnectedRef = useRef(true);
  const [connectionBusy, setConnectionBusy] = useState(false);

  // Browser webcam and WebSocket
  const [processedFrameUrl, setProcessedFrameUrl] = useState("");

  const cameraStreamRef = useRef(null);
  const visionSocketRef = useRef(null);
  const visionSessionRef = useRef(null);
  const captureCanvasRef = useRef(null);
  const frameInFlightRef = useRef(false);

  // Picture-in-picture camera
  const [pipWindow, setPipWindow] = useState(null);
  const pipWindowRef = useRef(null);

  // Swipe sequence recording
  const seqBufferRef = useRef([]);
  const capturingRef = useRef(null);
  const negHeldRef = useRef(false);
  const seqSamplesRef = useRef([]);

  const [seqCounts, setSeqCounts] = useState({
    swipe_left: 0,
    no_swipe: 0,
  });

  const [seqMsg, setSeqMsg] = useState(
    "Press 6 then swipe left. Hold 7 for non-swipes."
  );

  // CONNECT / DISCONNECT
  function toggleConnection() {
    if (connectionBusy || exiting) return;

    setConnectionBusy(true);

    if (isConnectedRef.current) {
      isConnectedRef.current = false;
      setIsConnected(false);

      activeLabelRef.current = null;
      setRecording(null);
      capturingRef.current = null;
      negHeldRef.current = false;
      seqBufferRef.current = [];

      setFlash(null);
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

      setStatus("Starting browser camera...");
      setLastAction("Connecting...");

      isConnectedRef.current = true;
      setIsConnected(true);
    }

    setConnectionBusy(false);
  }

  // OPEN / CLOSE FLOATING CAMERA WINDOW
  async function togglePictureInPicture() {
    if (pipWindowRef.current && !pipWindowRef.current.closed) {
      pipWindowRef.current.close();
      return;
    }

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

  // CAMERA, GESTURE AND WEBSOCKET LIFECYCLE
  useEffect(() => {
    let cancelled = false;
    let pollTimer = null;
    let trackTimer = null;
    let frameTimer = null;

    let video = null;
    let canvas = null;
    let lastObjectUrl = null;
    let manuallyStopped = false;

    let busy = false;
    let firstPoll = true;
    let lastEventId = 0;
    let lastFrameTs = -1;
    let lastHandSeen = 0;
    let lockUntil = 0;
    let lastSwipeCheck = 0;
    let lastSwipeFire = 0;
    let lastNegSave = 0;
    let lastSample = 0;
    let swipeBusy = false;

    const detectSwipe = createSwipeDetector();

    // Send confirmed gesture to backend.
    // Spotify control is not active until per-user Spotify OAuth is implemented.
    async function sendControl(gesture) {
      if (!isConnectedRef.current) return;

      setFlash(gesture);
      setTimeout(() => setFlash(null), 900);

      try {
        const r = await fetch(API + "/control", {
          method: "POST",
          headers: await getAuthHeaders({
            "Content-Type": "application/json",
          }),
          body: JSON.stringify({ gesture }),
        });

        const d = await r.json();

        if (!r.ok) {
          setLastAction(
            gesture + ": " + (d.detail || "Spotify integration unavailable")
          );
          return;
        }

        const hints = {
          ok: "done",
          not_logged_in: "not logged in",
          no_active_device: "no active device",
          no_device_or_unsupported: "this device does not support that",
          forbidden_or_premium_required: "Spotify refused the request",
          rate_limited: "too many requests, slow down",
        };

        setLastAction(
          gesture + ": " + (hints[d.status] || d.status || "completed")
        );

        if (d.current_track) {
          setTrack(d.current_track);
        }
      } catch (error) {
        console.error("Gesture control request failed:", error);
        setLastAction(gesture + ": backend unavailable");
      }
    }

    // Trigger swipe
    function fireSwipe(source, confidence) {
      const now = performance.now();

      if (!isConnectedRef.current) return;
      if (now - lastSwipeFire < SWIPE_COOLDOWN_MS) return;

      lastSwipeFire = now;
      lockUntil = now + 1000;

      seqBufferRef.current = [];

      console.log(
        "FIRE: swipe_left via",
        source,
        confidence ?? ""
      );

      sendControl("swipe_left");
    }

    // Developer keyboard controls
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

    // Poll the current visitor's vision session.
    async function pollVision() {
      if (cancelled || busy || !isConnectedRef.current) return;

      busy = true;

      try {
        const sessionId = visionSessionRef.current;
        if (!sessionId) return;

        const response = await fetch(
          API + "/vision/session/" + sessionId + "/latest",
          {
            headers: await getAuthHeaders(),
          }
        );

        if (!response.ok) {
          throw new Error("Vision API unavailable: " + response.status);
        }

        const data = await response.json();

        if (cancelled || !isConnectedRef.current) return;

        if (firstPoll) {
          lastEventId = data.event_id;
          firstPoll = false;
        }

        if (data.error) {
          setStatus(data.error);
          return;
        }

        const now = performance.now();
        const isNewFrame = data.timestamp_ms !== lastFrameTs;

        lastFrameTs = data.timestamp_ms;

        // Confirmed static gesture
        if (data.event_id > lastEventId) {
          lastEventId = data.event_id;

          if (data.fired) {
            if (now < lockUntil) {
              console.log(
                "suppressed during swipe:",
                data.fired
              );
            } else {
              sendControl(data.fired);
            }
          }
        }

        if (data.hand_detected && data.features) {
          lastHandSeen = now;

          setStatus("Hand detected (" + data.handedness + ")");

          setPrediction({
            gesture: data.raw_gesture,
            confidence: data.confidence,
          });

          setStable({
            gesture: data.gesture,
            progress: data.progress,
          });

          // Record static gesture samples
          const label = activeLabelRef.current;

          if (
            label &&
            isNewFrame &&
            now - lastSample >= SAVE_INTERVAL_MS
          ) {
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

          // Swipe processing
          if (data.palm && isNewFrame) {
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

            // Start-to-end swipe rule
            if (detectSwipe(point.x, point.y, now)) {
              fireSwipe("rule");
            }

            // Record one left swipe
            const cap = capturingRef.current;

            if (cap) {
              cap.points.push(point);

              if (now - cap.startT >= 1000) {
                capturingRef.current = null;

                const captured = bestWindow(cap.points);

                if (captured) {
                  seqSamplesRef.current.push({
                    label: "swipe_left",
                    features: resample(captured),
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

            // Record non-swipes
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

            // LSTM swipe check
            const recent = buf.filter(
              (p) => now - p.t <= WINDOW_MS
            );

            if (
              recent.length > 5 &&
              recent[recent.length - 1].t -
                recent[0].t >= WINDOW_MS - 100 &&
              !swipeBusy &&
              now - lastSwipeCheck >= SWIPE_INTERVAL_MS &&
              now - lastSwipeFire >= SWIPE_COOLDOWN_MS
            ) {
              swipeBusy = true;
              lastSwipeCheck = now;

              fetch(API + "/predict_swipe", {
                method: "POST",
                headers: await getAuthHeaders({
                  "Content-Type": "application/json",
                }),
                body: JSON.stringify({
                  sequence: resample(recent),
                }),
              })
                .then((r) => {
                  if (!r.ok) {
                    throw new Error("Swipe prediction failed: " + r.status);
                  }

                  return r.json();
                })
                .then((d) => {
                  if (!isConnectedRef.current) return;

                  if (d.gesture === "swipe_left") {
                    fireSwipe("lstm", d.confidence);
                  }
                })
                .catch((err) => console.error(err))
                .finally(() => {
                  swipeBusy = false;
                });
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

          // Clear swipe history after the hand has been gone
          if (now - lastHandSeen > 400) {
            seqBufferRef.current = [];
            detectSwipe.reset();
          }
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

    // Spotify track polling is intentionally disabled.
    // The backend does not yet have per-user Spotify OAuth.
    async function updateTrack() {
      // Multi-user Spotify integration will be enabled separately.
    }

    // Start browser webcam and backend vision session.
    async function startBrowserVision() {
      manuallyStopped = false;

      try {
        setStatus("Requesting webcam permission...");

        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error(
            "Browser webcam access requires HTTPS or localhost."
          );
        }

        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            width: { ideal: 640 },
            height: { ideal: 480 },
            frameRate: { ideal: 10, max: 15 },
          },
          audio: false,
        });

        if (cancelled || manuallyStopped) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }

        cameraStreamRef.current = stream;

        video = document.createElement("video");
        video.srcObject = stream;
        video.muted = true;
        video.playsInline = true;

        await video.play();

        if (cancelled || manuallyStopped) return;

        canvas = document.createElement("canvas");
        canvas.width = 640;
        canvas.height = 480;

        captureCanvasRef.current = canvas;

        setStatus("Creating vision session...");

        const sessionResponse = await fetch(API + "/vision/session", {
          method: "POST",
          headers: await getAuthHeaders(),
        });

        if (!sessionResponse.ok) {
          const errorData = await sessionResponse.json().catch(() => ({}));
          throw new Error(
            errorData.detail || "Could not create vision session"
          );
        }

        const sessionData = await sessionResponse.json();
        const sessionId = sessionData.session_id;

        if (cancelled || manuallyStopped) {
          getAuthHeaders()
            .then((headers) =>
              fetch(API + "/vision/session/" + sessionId, {
                method: "DELETE",
                headers,
              })
            )
            .catch(console.error);

          return;
        }

        visionSessionRef.current = sessionId;

        const socket = new WebSocket(
          WS + "/vision/ws/" + sessionId
        );

        visionSocketRef.current = socket;
        socket.binaryType = "blob";

        // Send one webcam frame at a time.
        function sendFrame() {
          if (
            cancelled ||
            manuallyStopped ||
            socket.readyState !== WebSocket.OPEN ||
            frameInFlightRef.current ||
            !video ||
            video.readyState < 2 ||
            !canvas
          ) {
            return;
          }

          frameInFlightRef.current = true;

          canvas.getContext("2d").drawImage(
            video,
            0,
            0,
            canvas.width,
            canvas.height
          );

          canvas.toBlob(
            (blob) => {
              if (
                cancelled ||
                manuallyStopped ||
                !blob ||
                socket.readyState !== WebSocket.OPEN
              ) {
                frameInFlightRef.current = false;
                return;
              }

              socket.send(blob);
            },
            "image/jpeg",
            0.7
          );
        }

        // Authenticate the WebSocket before sending any camera frames.
        socket.onopen = async () => {
          if (cancelled || manuallyStopped) {
            socket.close();
            return;
          }

          try {
            const token = await getAccessToken();

            if (
              cancelled ||
              manuallyStopped ||
              socket.readyState !== WebSocket.OPEN
            ) {
              socket.close();
              return;
            }

            socket.send(JSON.stringify({
              type: "auth",
              token,
            }));

            setStatus("Authenticating camera session...");
          } catch (error) {
            console.error("WebSocket authentication failed:", error);
            setStatus("Authentication failed");
            socket.close();
          }
        };

        socket.onmessage = (event) => {
          if (cancelled || manuallyStopped) return;

          // The backend first sends a text authentication response.
          if (typeof event.data === "string") {
            let message;

            try {
              message = JSON.parse(event.data);
            } catch {
              console.error("Invalid WebSocket message:", event.data);
              return;
            }

            if (message.type === "authenticated") {
              setStatus("Camera connected");
              setLastAction("Connected");

              pollTimer = setInterval(pollVision, 40);
              trackTimer = setInterval(updateTrack, 3000);

              updateTrack();
              sendFrame();
            } else if (message.type === "error") {
              setStatus(message.message || "Camera authentication failed");
              socket.close();
            }

            return;
          }

          // Binary messages contain the processed camera frame.
          const newUrl = URL.createObjectURL(event.data);

          if (lastObjectUrl) {
            URL.revokeObjectURL(lastObjectUrl);
          }

          lastObjectUrl = newUrl;
          setProcessedFrameUrl(newUrl);

          frameInFlightRef.current = false;

          frameTimer = setTimeout(sendFrame, 1);
        };

        socket.onerror = (event) => {
          console.error("WebSocket error:", event);

          if (!cancelled && !manuallyStopped) {
            setStatus("WebSocket connection error");
          }
        };

        socket.onclose = (event) => {
          frameInFlightRef.current = false;

          if (!cancelled && !manuallyStopped) {
            setStatus(
              event.code === 4401
                ? "Authentication failed. Please sign in again."
                : "Camera connection closed"
            );
          }
        };
      } catch (error) {
        console.error("Browser webcam startup failed:", error);

        if (!cancelled && !manuallyStopped) {
          setStatus("Camera error: " + error.message);
          setLastAction("Connection failed");

          isConnectedRef.current = false;
          setIsConnected(false);
        }
      }
    }

    // Stop browser webcam and backend session.
    function stopBrowserVision() {
      manuallyStopped = true;

      clearInterval(pollTimer);
      clearInterval(trackTimer);
      clearTimeout(frameTimer);

      frameInFlightRef.current = false;

      if (visionSocketRef.current) {
        visionSocketRef.current.onclose = null;
        visionSocketRef.current.close();
        visionSocketRef.current = null;
      }

      if (cameraStreamRef.current) {
        cameraStreamRef.current
          .getTracks()
          .forEach((track) => track.stop());

        cameraStreamRef.current = null;
      }

      if (video) {
        video.pause();
        video.srcObject = null;
        video = null;
      }

      const sessionId = visionSessionRef.current;

      if (sessionId) {
        getAuthHeaders()
          .then((headers) =>
            fetch(API + "/vision/session/" + sessionId, {
              method: "DELETE",
              headers,
            })
          )
          .catch(console.error);

        visionSessionRef.current = null;
      }

      if (lastObjectUrl) {
        URL.revokeObjectURL(lastObjectUrl);
        lastObjectUrl = null;
      }

      canvas = null;
      captureCanvasRef.current = null;

      setProcessedFrameUrl("");
    }

    if (isConnected) {
      startBrowserVision();
    }

    return () => {
      cancelled = true;

      stopBrowserVision();

      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [isConnected]);

  // EXIT: stop this visitor's camera and close the page.
  async function exitApp() {
    if (exiting) return;

    if (
      CONFIRM_EXIT &&
      !window.confirm(
        "Exit GestureGroove? This closes the page and stops your camera."
      )
    ) {
      return;
    }

    setExiting(true);

    isConnectedRef.current = false;
    setIsConnected(false);

    try {
      pipWindowRef.current?.close();
    } catch {
      // Ignore
    }

    setStopped(true);
    setExiting(false);
  }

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
    setCounts(Object.fromEntries(CLASSES.map((c) => [c, 0])));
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

  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  const activeKey =
    flash || (stable.gesture !== "none" ? stable.gesture : null);

  const noHand = status === "No hand detected";
  const videoSrc = processedFrameUrl;

  if (stopped) {
    return (
      <div
        style={{
          minHeight: "100vh",
          background: "#0b0b0b",
          color: "#ffffff",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 12,
          textAlign: "center",
          padding: 24,
        }}
      >
        <div
          style={{
            fontSize: 28,
            fontWeight: 700,
            color: GREEN,
          }}
        >
          GestureGroove has stopped
        </div>

        <div style={{ color: "#b3b3b3" }}>
          Your camera session has stopped. You can close this tab.
        </div>
      </div>
    );
  }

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
        {/* EXIT BUTTON */}
        <button
          onClick={exitApp}
          disabled={exiting}
          title="Close this page and stop your camera"
          style={{
            position: "fixed",
            top: 16,
            right: 20,
            zIndex: 20,
            padding: "8px 18px",
            borderRadius: 24,
            border: "1px solid " + RED,
            background: "rgba(226, 33, 52, 0.15)",
            color: "#ff6b78",
            fontSize: 14,
            fontWeight: 700,
            cursor: exiting ? "wait" : "pointer",
            opacity: exiting ? 0.6 : 1,
          }}
        >
          {exiting ? "Stopping..." : " Exit"}
        </button>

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
            text="Gesture-controlled music experience"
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
              {videoSrc ? (
                <img
                  src={videoSrc}
                  alt="Live webcam feed"
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                  }}
                />
              ) : (
                <div
                  style={{
                    width: "100%",
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: "#777",
                    fontSize: 16,
                  }}
                >
                  {isConnected
                    ? "Waiting for camera..."
                    : "Camera disconnected"}
                </div>
              )}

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

            {/* CONNECT / DISCONNECT */}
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
                disabled={connectionBusy || exiting}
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

            {/* FLOATING CAMERA */}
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
                  border: "1px solid " + GREEN,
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
                {track ? track.name : "Spotify integration coming soon"}
              </div>

              <div style={{ fontSize: 14, color: "#b3b3b3" }}>
                {track
                  ? track.artist + (track.is_playing ? "" : "  (paused)")
                  : "Per-user Spotify connection is not configured yet."}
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
              <div style={{ ...LABEL, marginBottom: 8 }}>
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

                  <span style={{ fontSize: 13, color: "#b3b3b3" }}>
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
                <label style={{ cursor: "pointer", fontSize: 14 }}>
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
                    seqCounts.swipe_left + seqCounts.no_swipe === 0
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
            {videoSrc && (
              <img
                src={videoSrc}
                alt="GestureGroove floating webcam"
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "contain",
                }}
              />
            )}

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

function App() {
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authBusy, setAuthBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let mounted = true;
    let authEventReceived = false;

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, newSession) => {
      authEventReceived = true;

      if (!mounted) return;

      setSession(newSession);
      setLoading(false);
      setError("");
    });

    supabase.auth.getSession()
      .then(({ data, error }) => {
        if (!mounted) return;

        if (error) {
          setError(error.message);
        }

        if (!authEventReceived) {
          setSession(data?.session ?? null);
        }

        setLoading(false);
      })
      .catch((err) => {
        if (!mounted) return;

        setError(err.message || "Could not check login session.");
        setLoading(false);
      });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, []);

  async function signInWithGoogle() {
    if (authBusy) return;

    setAuthBusy(true);
    setError("");

    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: import.meta.env.PROD
            ? new URL(
                import.meta.env.BASE_URL,
                window.location.origin
              ).toString()
            : window.location.origin,
        },
      });

      if (error) {
        setError(error.message);
        setAuthBusy(false);
      }
    } catch (err) {
      setError(err.message || "Google sign-in failed.");
      setAuthBusy(false);
    }
  }

  async function signOut() {
    if (authBusy) return;

    setAuthBusy(true);
    setError("");

    try {
      const { error } = await supabase.auth.signOut();

      if (error) {
        setError(error.message);
      }
    } catch (err) {
      setError(err.message || "Sign-out failed.");
    } finally {
      setAuthBusy(false);
    }
  }

  if (loading) {
    return (
      <div
        style={{
          minHeight: "100vh",
          background: "#090909",
          color: "white",
          display: "grid",
          placeItems: "center",
          fontFamily: "Arial",
        }}
      >
        Checking login...
      </div>
    );
  }

  if (!session) {
    return (
      <div
        style={{
          minHeight: "100vh",
          background: "#090909",
          color: "white",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          fontFamily: "Arial",
          gap: 20,
        }}
      >
        <h1 style={{ fontSize: 38 }}>
          Gesture Groove
        </h1>

        <p style={{ color: "#aaa" }}>
          Sign in to continue
        </p>

        <button
          onClick={signInWithGoogle}
          disabled={authBusy}
          style={{
            padding: "14px 24px",
            borderRadius: 8,
            border: "none",
            background: "#1ed760",
            color: "#000",
            fontWeight: 700,
            cursor: "pointer",
            opacity: authBusy ? 0.6 : 1,
          }}
        >
          {authBusy ? "Connecting..." : "Continue with Google"}
        </button>

        {error && (
          <p style={{ color: "#ff5555" }}>
            {error}
          </p>
        )}
      </div>
    );
  }

  return (
    <>
      <GestureGrooveApp />

      <button
        onClick={signOut}
        disabled={authBusy}
        style={{
          position: "fixed",
          top: 12,
          right: 12,
          zIndex: 99999,
          padding: "9px 14px",
          borderRadius: 8,
          border: "1px solid #555",
          background: "#181818",
          color: "white",
          cursor: "pointer",
        }}
      >
        {authBusy ? "Please wait..." : "Sign out"}
      </button>

      {error && (
        <div
          style={{
            position: "fixed",
            top: 55,
            right: 12,
            zIndex: 99999,
            color: "#ff5555",
            background: "#181818",
            padding: 10,
          }}
        >
          {error}
        </div>
      )}
    </>
  );
}

export default App;
