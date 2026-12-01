import { useRef, useEffect } from "react";
import TechText from "./components/TechText";

function App() {
  const videoRef = useRef(null);

  useEffect(() => {
    navigator.mediaDevices
      .getUserMedia({ video: true })
      .then((stream) => {
        videoRef.current.srcObject = stream;
      })
      .catch((err) => {
        console.error("Camera error:", err);
      });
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
        style={{
          width: "100%",
          maxWidth: 640,
          height: 140,
          position: "relative",
        }}
      >
        <TechText
          text="Gesture Groove"
          fontSize={90}
          fontWeight={700}
          letterSpacing={0.02}
          align="center"
          color="#1ed760"        // CHANGED: letters and outlines in Spotify green
          accentColor="#1ed760"  // CHANGED: frame, specks and labels in green too
          reveal="letter"
          intro="type"
          introDuration={2}
          guides={false}
        />
      </div>

      <video ref={videoRef} autoPlay playsInline width="640" height="480" />
    </div>
  );
}

export default App;




// // export default App;
// import { useRef, useEffect } from "react";
// // Swapped: SplitFlapText replaces TechText.
// import SplitFlapText from "./components/SplitFlapText";

// function App() {
//   const videoRef = useRef(null);

//   useEffect(() => {
//     navigator.mediaDevices
//       .getUserMedia({ video: true })
//       .then((stream) => {
//         videoRef.current.srcObject = stream;
//       })
//       .catch((err) => {
//         console.error("Camera error:", err);
//       });
//   }, []);

//   return (
//     <div
//       style={{
//         padding: 20,
//         display: "flex",
//         flexDirection: "column",
//         alignItems: "center",
//       }}
//     >
//       {/* Unlike TechText, SplitFlapText needs no sized wrapper:
//           it sizes itself from fontSize and the number of tiles. */}
//       <div style={{ marginBottom: 20, maxWidth: "100%", overflowX: "auto" }}>
//         <SplitFlapText
//           text="GESTUREGROOVE"   // flap boards use capitals; 13 characters
//           padTo={13}             // board width = 13 tiles, so it fits the word exactly
//           fontSize={44}          // tile text size in px
//           tileColor="#191414"    // Spotify's dark background colour
//           textColor="#1ed760"    // Spotify green
//           align="center"
//           order="left"           // flips cascade from left to right
//           flipsPerChar={8}       // each tile flips through 8 random glyphs first
//           intro                  // board starts blank, then flips into the word
//         />
//       </div>

//       <video ref={videoRef} autoPlay playsInline width="640" height="480" />
//     </div>
//   );
// }

// export default App;