import { useRef, useState } from "react";
import {
  Upload,
  ShieldCheck,
  ArrowRight,
  CircleCheck,
  Trash2,
  Film,
  ChevronDown,
  FileVideo,
  CircleAlert,
} from "lucide-react";
import { active, fileURL, isExample, sample, validate, type Job, type Kit } from "./model";
import { colors, describe, kitName, Meta, Modal, title } from "./common";

export function UploadBox({ onSelect }: { onSelect: (file: File) => void }) {
  const picker = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState("");
  function select(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    const reason = files.length === 1 ? validate(file) : "multiple";
    setError(reason);
    if (!reason) onSelect(file);
  }
  return (
    <>
      <h1>Video analysis</h1>
      <p className="intro">Upload a match clip to track players and review ball movement.</p>
      <div
        className={"drop" + (drag ? " dragging" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrag(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          select(e.dataTransfer.files);
        }}
      >
        <div className="art" aria-hidden="true" />
        <div className="copy">
          <h2>{drag ? "Release to upload" : "Drop your video here"}</h2>
          <p>MP4, MOV or WebM · Up to 250 MB and 3 minutes</p>
          <input
            hidden
            ref={picker}
            type="file"
            accept=".mp4,.mov,.webm"
            aria-label="Video file"
            onChange={(e) => {
              select(e.target.files);
              e.target.value = "";
            }}
          />
          <button className="primary" onClick={() => picker.current?.click()}>
            <Upload />
            Choose video
          </button>
        </div>
      </div>
      <div className="privacy">
        <ShieldCheck size={21} />
        Videos stay on this device.
      </div>
      {error && (
        <p role="alert">{error === "multiple" ? "Select one video at a time." : describe(error)}</p>
      )}
    </>
  );
}

function KitPicker({ team, kit, change }: { team: string; kit: Kit; change: (color: Kit) => void }) {
  return (
    <label>
      {"Team " + team + " kit color"}
      <span className="kit-select">
        <i style={{ background: colors[kit] }} />
        <select value={kit} onChange={(e) => change(e.target.value as Kit)}>
          {(Object.keys(colors) as Kit[]).map((c) => (
            <option key={c} value={c}>
              {kitName(c)}
            </option>
          ))}
        </select>
        <ChevronDown size={18} />
      </span>
    </label>
  );
}

export function Setup({
  file,
  start,
  close,
}: {
  file: File;
  start: (a: Kit, b: Kit) => void;
  close: () => void;
}) {
  const [a, setA] = useState<Kit>("red"),
    [b, setB] = useState<Kit>("white");
  return (
    <Modal heading="New analysis" close={close}>
      <p>Video file</p>
      <div className="file">
        <FileVideo size={20} />
        <bdi>{file.name}</bdi>
        <span>{(file.size / 1e6).toFixed(1)} MB</span>
      </div>
      <div className="kits">
        <KitPicker team="A" kit={a} change={setA} />
        <KitPicker team="B" kit={b} change={setB} />
      </div>
      {a === b && <p role="alert">{describe("kits")}</p>}
      <button className="primary wide" disabled={a === b} onClick={() => start(a, b)}>
        Start analysis
      </button>
    </Modal>
  );
}

export function Progress({ job, close, cancel }: { job: Job; close: () => void; cancel: () => void }) {
  return (
    <Modal heading="Analyzing video" close={close}>
      <p role="status">{describe(job.status)}</p>
      <div className="line">
        <progress value={job.progress} max={100} aria-label="Progress" />
        {job.progress}%
      </div>
      <button className="wide secondary" disabled={job.status === "stopping"} onClick={cancel}>
        Cancel
      </button>
    </Modal>
  );
}

function PitchThumb() {
  return (
    <svg className="thumb" viewBox="0 0 176 84" aria-hidden="true">
      <defs>
        <radialGradient id="hot">
          <stop stopColor="#f9470a" />
          <stop offset=".33" stopColor="#ffca0d" />
          <stop offset=".6" stopColor="#72df15" stopOpacity=".87" />
          <stop offset="1" stopColor="#32ef4b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="grass" x2="1" y2="1">
          <stop stopColor="#00472c" />
          <stop offset=".5" stopColor="#08774e" />
          <stop offset="1" stopColor="#003b26" />
        </linearGradient>
      </defs>
      <rect width="176" height="84" fill="url(#grass)" />
      <ellipse cx="144" cy="43" rx="44" ry="33" fill="url(#hot)" />
      <circle cx="124" cy="23" r="20" fill="url(#hot)" opacity=".68" />
      <g stroke="#fff" opacity=".96" strokeWidth="1.15" fill="none">
        <path d="M10 5H166V79H10Z M88 5V79M10 21H33V63H10M10 33H19V51H10M166 21H143V63H166M166 33H157V51H166 M33 34 Q42 42 33 50 M143 34 Q134 42 143 50" />
        <circle cx="88" cy="42" r="14" />
      </g>
    </svg>
  );
}

export function Library({
  jobs,
  open,
  remove,
}: {
  jobs: Job[];
  open: (j: Job) => void;
  remove: (j: Job) => void;
}) {
  const [filter, setFilter] = useState(0);
  const shown = jobs
    .filter((j) => j.id !== "archive" && (!filter || (filter === 2) === isExample(j)))
    .sort((a, b) => Number(b.id === sample) - Number(a.id === sample));
  return (
    <section className="library">
      <div className="line">
        <h2>Analysis library</h2>
        <div className="segmented" role="group" aria-label="Filter reports">
          {["All", "Uploads", "Sample"].map((f, i) => (
            <button key={i} aria-pressed={filter === i} onClick={() => setFilter(i)}>
              {f}
            </button>
          ))}
        </div>
      </div>
      {shown.map((j) => {
        const demo = isExample(j),
          failed = j.status === "failed";
        return (
          <article key={j.id} className="row">
            <button className="row-main" onClick={() => open(j)}>
              {demo && !j.poster ? (
                <PitchThumb />
              ) : j.video || j.poster ? (
                <img className="thumb" alt="" src={fileURL(j.id, "poster.jpg")} />
              ) : (
                <span className="thumb">{failed ? <CircleAlert /> : <Film />}</span>
              )}
              <div className="description">
                <div className="name">
                  <bdi>{title(j)}</bdi>
                  {demo && <span className="tag">V1.0 sample</span>}
                </div>
                <Meta job={j} />
                {active(j) && (
                  <div className="muted">
                    {describe(j.status)} · {j.progress}%
                  </div>
                )}
                {failed && <div className="error">{describe(j.error)}</div>}
              </div>
              {demo ? (
                <span className="view">
                  View report
                  <ArrowRight size={21} />
                </span>
              ) : j.video ? (
                <span className="finished">
                  <CircleCheck size={20} />
                  Complete
                </span>
              ) : (
                <ArrowRight size={20} />
              )}
            </button>
            {!demo && !active(j) && (
              <button className="icon delete" aria-label={"Delete " + j.name} onClick={() => remove(j)}>
                <Trash2 size={21} />
              </button>
            )}
          </article>
        );
      })}
      {!shown.length && <p className="empty">No videos here yet. Choose a clip above to get started.</p>}
    </section>
  );
}
