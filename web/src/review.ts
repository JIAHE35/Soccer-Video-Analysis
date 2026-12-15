export type Dot = [role: string, x: number, y: number, id: string];
export type Tool = "arrow" | "ring";
export type Drawing = { tool: Tool; x1: number; y1: number; x2: number; y2: number };
export const kinds = ["general", "attack", "defense", "setPiece"] as const;
export type Kind = (typeof kinds)[number];
export type Moment = { frame: number; kind: Kind; text: string; drawings: Drawing[] };
export type Review = { revision: number; moments: Moment[] };

// A fast replay can skip over a marked frame between two paint callbacks.
export const crossedMarker = (moments: Moment[], from: number, to: number) =>
  moments.find((m) => m.frame > from && m.frame <= to);

export const clampFrame = (value: number, frames: number) =>
  Math.max(0, Math.min(Math.floor(value), frames - 1));
export const atTime = (seconds: number, fps: number, frames: number) =>
  clampFrame(seconds * fps + 0.0001, frames);
// Seek just inside the frame to avoid timestamp rounding to the preceding frame.
export const seekTime = (frame: number, fps: number) => (frame + 0.1) / fps;
// Keep the previous pixels during a seek or a decoder stall. A transparent
// canvas leaves the native player visible if this browser lacks a 2D context.
export function drawReplayFrame(video: HTMLVideoElement, canvas: HTMLCanvasElement) {
  const { videoWidth: width, videoHeight: height } = video;
  // Some players report "ended" even after seeking into the last valid frame.
  if (video.readyState < 2 || video.seeking || video.currentTime >= video.duration || !width || !height)
    return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  ctx.drawImage(video, 0, 0, width, height);
}
export function timecode(frame: number, fps: number) {
  const ms = Math.round((1000 * frame) / fps);
  return (
    [Math.floor(ms / 60000), Math.floor(ms / 1000) % 60]
      .map((n) => String(n).padStart(2, "0"))
      .join(":") +
    "." +
    String(ms % 1000).padStart(3, "0")
  );
}
export const boardWidth = 600,
  boardHeight = 336;
export function locationOnBoard(dot: Dot, pitch: boolean) {
  const [, x, y] = dot;
  // Match the V0.7 heatmap's orientation with the goal centered at the top.
  return pitch ? [300 + (y - 34) * 14, 36 + (105 - x) * 14] : [x * boardWidth, y * boardHeight];
}
export const markerColors: Record<Kind, string> = {
  general: "#2457e9",
  attack: "#b84c23",
  defense: "#007b68",
  setPiece: "#7745c9",
};
export function changeMoment(review: Review, moment: Moment, remove: boolean): Review {
  const moments = review.moments.filter((m) => m.frame !== moment.frame);
  if (!remove) moments.push(moment);
  return { revision: review.revision, moments: moments.sort((a, b) => a.frame - b.frame) };
}

export type Corner = [number, number];
export type Key = { frame: number; projected_roi: Corner[] };

// Interpolate the image corners just like PitchCalibration.matrix_at, then
// project nominal pitch coordinates through the unit square's homography.
export function pitchOverlay(keys: Key[], frame: number): string[] {
  const end = keys.findIndex((key) => key.frame >= frame);
  if (end < 0 || frame < keys[0].frame) return [];
  const a = keys[Math.max(0, end - 1)],
    b = keys[end];
  const t = (frame - a.frame) / Math.max(1, b.frame - a.frame);
  const [p, q, r, s] = a.projected_roi.map((p, i) =>
    p.map((n, j) => n + t * (b.projected_roi[i][j] - n)),
  );
  const u = q[0] - r[0],
    v = s[0] - r[0],
    z = p[0] - q[0] + r[0] - s[0];
  const U = q[1] - r[1],
    V = s[1] - r[1],
    Z = p[1] - q[1] + r[1] - s[1];
  const determinant = u * V - v * U;
  if (Math.abs(determinant) < 1e-6) return [];
  const g = (z * V - v * Z) / determinant,
    h = (u * Z - z * U) / determinant;
  const at = (x: number, y: number) => {
    const ax = (x - 88.5) / 16.5,
      ay = (y - 13.84) / 40.32;
    const d = 1 + g * ax + h * ay;
    return p.map((n, i) => (n + (q[i] * (1 + g) - n) * ax + (s[i] * (1 + h) - n) * ay) / d).join(",");
  };
  const start = Math.acos(-5.5 / 9.15);
  return [
    [p, q, r, s, p].map((pt) => pt.join(",")).join(" "),
    [at(105, 24.84), at(99.5, 24.84), at(99.5, 43.16), at(105, 43.16)].join(" "),
    Array.from({ length: 41 }, (_, i) => {
      const angle = start + ((2 * Math.PI - 2 * start) * i) / 40;
      return at(94 + 9.15 * Math.cos(angle), 34 + 9.15 * Math.sin(angle));
    }).join(" "),
  ];
}
