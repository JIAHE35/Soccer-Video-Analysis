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
