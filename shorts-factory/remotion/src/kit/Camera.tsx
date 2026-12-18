// Camera: continuous drift + dolly push, distributed across parallax depths.
//
// Rules implemented (docs/ANIMATION-STANDARDS.md):
//  §7 [project]: camera/depth — 3–8% push over a shot, parallax factors
//    0.25/0.6/1.0/1.3× per layer, one blurred background layer.
//  §4 (C §4.1-7): holds keep living — a hold is not a freeze; slow push plus
//    drift means no layer is ever static, even during a reading hold.
//  §3 (B): in-out easing for sustained movement.
import type { CSSProperties, ReactNode } from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

export type CameraState = {
  frame: number;
  scale: number; // global dolly scale (1 = neutral)
  x: number; // px drift
  y: number;
};

// One camera object for the whole shot; every layer reads it at its own depth.
// Deterministic: pure function of the frame number.
export const cameraAt = (frame: number, durationFrames: number): CameraState => {
  const t = interpolate(frame, [0, durationFrames - 1], [0, 1], {
    easing: Easing.inOut(Easing.quad),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  // Dolly push inside the published 3–8% band (§7).
  const scale = 1 + 0.062 * t;
  // Slow sinusoidal wander — amplitude grows with the push so the move reads
  // as one continuous camera operation, never a freeze (§4, C §4.1-7).
  const grow = 0.35 + 0.65 * t;
  const x = 7 * Math.sin(frame * 0.045 + 0.8) * grow;
  const y = 6 * Math.cos(frame * 0.034) * grow - 26 * t;
  return { frame, scale, x, y };
};

// Wraps children in a parallax layer: translate + scale by the depth factor.
// transformOrigin at the contact point keeps the subject anchored while the
// world moves around it.
export const Parallax: React.FC<{
  depth: number;
  originX: number;
  originY: number;
  cam: CameraState;
  blurPx?: number; // depth-of-field blur, 2–6 px band (§7); only the bg layer uses it
  // Freeze the dolly scale on this layer (translate drift only). For DOM TEXT
  // layers: a per-frame scale change dirties the cached glyph tiles of the
  // will-change-composited layer, and headless capture can race the
  // re-rasterization — text flickers in/out between frames (observed 2026-12-17
  // with system Chrome; SVG layers re-rasterize fully each frame and are not
  // affected). Translate-only layers never re-rasterize, so text stays solid.
  freezeScale?: boolean;
  children: ReactNode;
}> = ({ depth, originX, originY, cam, blurPx, freezeScale, children }) => {
  const style: CSSProperties = {
    position: "absolute",
    inset: 0,
    transform: `translate(${cam.x * depth}px, ${cam.y * depth}px) scale(${
      freezeScale ? 1 : 1 + (cam.scale - 1) * depth
    })`,
    transformOrigin: `${originX}px ${originY}px`,
    willChange: "transform",
    ...(blurPx ? { filter: `blur(${blurPx}px)` } : null),
  };
  return <div style={style}>{children}</div>;
};

// Convenience: reads the current frame and hands back the shot's camera state.
export const useShotCamera = (): { cam: CameraState; frame: number; durationFrames: number } => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  void fps;
  const cam = cameraAt(frame, durationInFrames);
  return { cam, frame, durationFrames: durationInFrames };
};