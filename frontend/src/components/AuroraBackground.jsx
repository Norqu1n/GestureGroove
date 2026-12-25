import "./AuroraBackground.css";

// Pure-CSS animated background. No canvas, no WebGL, so it stays cheap.
// intensity: 0 to 1. Lower it if it ever feels too busy.
// colors: "r,g,b" strings, one per blob (up to 4).
export default function AuroraBackground({
  intensity = 0.85,
  colors = ["30,215,96", "0,180,170", "110,80,255", "226,33,52"],
}) {
  return (
    <div className="aurora" style={{ opacity: intensity }}>
      {colors.slice(0, 4).map((c, i) => (
        <div
          key={i}
          className={"aurora-blob aurora-blob-" + (i + 1)}
          style={{ background: "radial-gradient(circle, rgba(" + c + ",0.55) 0%, rgba(" + c + ",0) 65%)" }}
        />
      ))}
      <div className="aurora-sweep" />
      <div className="aurora-grid" />
      <div className="aurora-vignette" />
    </div>
  );
}