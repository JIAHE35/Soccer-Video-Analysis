export type Kit = "red" | "white" | "blue" | "yellow";
export type Cell = [number, number, number];
export type Job = {
  id: string;
  name: string;
  status: string;
  progress: number;
  error?: string;
  video?: boolean;
  poster?: boolean;
  frames?: number;
  fps?: number;
  space?: "pitch" | "image";
};
export type ReportData = {
  frames: number;
  fps: number;
  version: string;
  space: "pitch" | "image";
  kits: [Kit, Kit];
  width?: number;
  height?: number;
  heat: [Cell[], Cell[]];
  temporary_ids: number;
  ball: { detected: number; predicted: number; missing: number };
  calibration?: { method: "automatic" | "reference" | "camera"; keyframes: number };
  outside_ball?: Record<number, "detected" | "predicted">;
};
export const sample = "sample";
export const isExample = (job: Job) =>
  job.id === sample || job.id === "original" || job.id === "archive";
export const maxBytes = 250_000_000;
export const fileURL = (id: string, file: string) => "/api/jobs/" + id + "/" + file;
export const active = (job: Job) => !["complete", "failed"].includes(job.status);
export function validate(file: Pick<File, "name" | "size">) {
  if (!/\.(mp4|mov|webm)$/i.test(file.name) || file.name.length > 200) return "format";
  if (!file.size) return "invalid";
  if (file.size > maxBytes) return "size";
  return "";
}
export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, { ...options, headers: { "X-PitchInsight": "1", ...options?.headers } });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "failed");
  }
  return res.status === 204 || res.headers.get("content-length") === "0" ? (undefined as T) : res.json();
}
export function sendClip(file: File, a: Kit, b: Kit, signal: AbortSignal, update: (n: number) => void) {
  return new Promise<string>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const params = new URLSearchParams({ name: file.name, a, b });
    xhr.open("POST", "/api/jobs?" + params);
    xhr.setRequestHeader("X-PitchInsight", "1");
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) update(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () =>
      xhr.status === 202
        ? resolve(xhr.response.id)
        : reject(new Error(xhr.response?.detail || "failed"));
    xhr.onerror = () => reject(new Error("offline"));
    xhr.onabort = () => reject(new Error("cancelled"));
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(file);
  });
}
