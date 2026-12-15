import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { sample, type Job, type Kit } from "./model";

export const colors: Record<Kit, string> = {
  red: "#cc2132",
  white: "#fff",
  blue: "#2260cf",
  yellow: "#ffcd31",
};
export function kitName(key: Kit) {
  return {
    red: "Red",
    white: "White",
    blue: "Blue",
    yellow: "Yellow",
  }[key];
}
export const title = (job: Job) =>
  job.id === sample
    ? "Bundesliga · Right-wing cutback"
    : job.id === "original"
      ? "Penalty area · Free kick"
      : job.id === "archive"
        ? "Original penalty area review"
        : job.name;
export function describe(key?: string) {
  const messages: Record<string, string> = {
    uploading: "Uploading video",
    preparing: "Checking and converting video",
    calibrating: "Finding the penalty area",
    searching: "Checking close-up crops for missed balls",
    tracking: "Tracking players and ball",
    encoding: "Encoding replay",
    mapping: "Mapping the penalty area",
    heatmaps: "Rendering trajectories and heatmaps",
    finishing: "Saving report",
    stopping: "Stopping after the current step…",
    invalid: "No playable video found. Try a different clip.",
    format: "Use an MP4, MOV or WebM file with a shorter name (up to 200 characters).",
    size: "Select a file up to 250 MB.",
    dimensions: "Choose a video between 32 × 32 and 4K.",
    duration: "Trim the clip to 3 minutes or less.",
    decode: "Video decoding failed. Re-export the clip as H.264 MP4.",
    encode: "Replay encoding failed. Check FFmpeg and disk space.",
    kits: "Choose different kit colors.",
    busy: "An analysis is running. Wait for it to finish or cancel it first.",
    missing: "That report is no longer available.",
    dependencies: "Check FFmpeg, ffprobe and the local model weights.",
    offline: "Cannot reach the local analysis service. Retrying…",
    incomplete: "Some frames could not be processed. Try re-exporting your clip.",
  };
  return messages[key || ""] || "Analysis failed. Check the server log and try again.";
}
export function Meta({ job }: { job: Job }) {
  if (!job.fps || !job.frames) return null;
  return (
    <div className="meta">
      <span>{Number((job.frames / job.fps).toFixed(2))} s</span>
      <span>{job.frames.toLocaleString()} frames</span>
      <span>{job.fps} fps</span>
    </div>
  );
}
export function Modal({
  heading,
  close,
  children,
}: {
  heading: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      aria-label={heading}
    >
      <div className="line">
        <h2>{heading}</h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
