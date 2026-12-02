import { useRef, useEffect, useState } from "react";
// FilesetResolver loads the WASM runtime; HandLandmarker is the model;
// DrawingUtils draws points and lines on a canvas for us.
import {
  FilesetResolver,
  HandLandmarker,
  DrawingUtils,
} from "@mediapipe/tasks-vision";
import TechText from "./components/TechText";

function App() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const [status, setStatus] = useState("Loading hand model...");

  useEffect(() => {
    let handLandmarker = null;
    let rafId = 0;
    let stream = null;
    let cancelled = false;
    let lastVideoTime = -1;

    async function start() {
      try {
        // 1. Load the WASM runtime from OUR server (/mediapipe), not a CDN.
        const vision = await FilesetResolver.forVisionTasks("/mediapipe");

        // 2. Create the hand landmarker from the local model file.
        //    runningMode "VIDEO" is for processing a stream frame by frame.
        handLandmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: { modelAssetPath: "/mediapipe/hand_landmarker.task" },
          runningMode: "VIDEO",
          numHands: 1, // MVP: one hand only
        });

        // 3. Open the webcam.
        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 640, height: 480 },
        });
        if (cancelled) return;
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
        setStatus("Show your hand to the camera");

        loop();
      } catch (err) {
        console.error(err);
        setStatus("Error: " + err.message);
      }
    }

    // The per-frame loop: runs about 60 times a second.
    function loop() {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || cancelled) return;

      // Only process when the camera has delivered a NEW frame.
      if (video.currentTime !== lastVideoTime) {
        lastVideoTime = video.currentTime;

        // Ask MediaPipe for landmarks in this frame.
        const result = handLandmarker.detectForVideo(video, performance.now());
        // Show the handedness label MediaPipe gives the first hand.
        const label = result.handedness[0]?.[0]?.categoryName;
        setStatus(label ? "Hand label: " + label : "Show your hand to the camera");

        const ctx = canvas.getContext("2d");
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        const drawing = new DrawingUtils(ctx);

        // result.landmarks is a list of hands; each hand is 21 points
        // with x, y (0 to 1 across the image) and z (depth).
        for (const hand of result.landmarks) {
          drawing.drawConnectors(hand, HandLandmarker.HAND_CONNECTIONS, {
            color: "#1ed760",
            lineWidth: 3,
          });
          drawing.drawLandmarks(hand, { color: "#ffffff", radius: 3 });
        }
      }
      rafId = requestAnimationFrame(loop);
    }

    start();

    // Cleanup when the component unmounts: stop the loop and the camera.
    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      if (stream) stream.getTracks().forEach((t) => t.stop());
      if (handLandmarker) handLandmarker.close();
    };
  }, []);

  return (
    <div
      style={{
        padding: 20,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
      }}
    >
      <div
        style={{ width: "100%", maxWidth: 640, height: 140, position: "relative" }}
      >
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

      <p>{status}</p>

      {/* The canvas sits exactly on top of the video (position absolute). */}
      <div style={{ position: "relative", width: 640, height: 480 }}>
        <video
          ref={videoRef}
          playsInline
          muted
          width="640"
          height="480"
          style={{ position: "absolute", left: 0, top: 0 }}
        />
        <canvas
          ref={canvasRef}
          width="640"
          height="480"
          style={{ position: "absolute", left: 0, top: 0 }}
        />
      </div>
    </div>
  );
}

export default App;