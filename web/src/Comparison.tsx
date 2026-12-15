import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download, Pause, Play } from "lucide-react";
import { useFrameClock } from "./CoachReview";
import { request } from "./model";
import { timecode } from "./review";
import "./comparison.css";

type Metrics = {
  person_boxes: number;
  detected: number;
  predicted: number;
  missing: number;
  both_teams: number;
  temporary_ids: number;
  mapped: number;
  mapped_ball: number;
  team_samples: number[];
};
type Clip = "original" | "replacement";
type Check = {
  checked: number;
  detected_hits: number;
  predicted_hits: number;
  off_target: number;
  missing: number;
};
type Counts = {
  detected: number;
  predicted: number;
  missing: number;
  mapped_detected: number;
  mapped_predicted: number;
  grid: Check;
  shot?: Check;
};
type UpgradeData = {
  v09: Counts;
  v10: Counts;
  alignment: {
    median_px: number;
    line_support_v09: number;
    line_support_v10: number;
    automatic_keyframes: number;
    reference_keyframes: number;
  };
};
type Results = {
  upgrade: Record<Clip, UpgradeData> & { available: Clip[] };
  frames: number;
  fps: number;
  original: Metrics[];
  replacement: Metrics[];
  wide: Metrics;
  available: number[];
};

function Pair({
  clip,
  version,
  frames,
  fps,
  start,
  remember,
}: {
  version: number;
  clip?: Clip;
  frames: number;
  fps: number;
  start: number;
  remember: (n: number) => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const { frame, seek, playing, toggle, surface, events, playbackError } = useFrameClock(
    video,
    fps,
    frames,
  );
  useEffect(() => remember(frame), [frame, remember]);
  const url = clip ? "/api/upgrade/" + clip + ".mp4" : "/api/comparison/" + version + ".mp4";
  return (
    <>
      <div className="pair-head">
        <strong>{clip ? "V0.9 · Baseline" : "Original · Penalty area"}</strong>
        <strong>{clip ? "V1.0 · Small ball tracking" : "New · Cutback & shot"}</strong>
      </div>
      <div className="pair-stage" style={{ aspectRatio: clip || version < 6 ? "1920/442" : "1920/314" }}>
        <video
          ref={video}
          playsInline
          muted
          preload="auto"
          src={url}
          onLoadedMetadata={() => seek(start)}
          {...events}
        />
        <canvas ref={surface} aria-hidden="true" />
        <button
          className="video-toggle"
          aria-label={playing ? "Pause both clips" : "Play both clips"}
          onClick={toggle}
        />
      </div>
      <div className="pair-controls">
        <button
          className="primary"
          disabled={playbackError}
          onClick={toggle}
          aria-label={playing ? "Pause" : "Play"}
        >
          {playing ? <Pause size={16} /> : <Play size={16} />}
        </button>
        <time>{timecode(frame, fps)}</time>
        <input
          aria-label="Seek both clips"
          type="range"
          min={0}
          max={frames - 1}
          value={frame}
          onChange={(e) => seek(e.currentTarget.valueAsNumber)}
        />
        <span>
          {frame + 1} / {frames}
        </span>
        <a
          href={url}
          download={clip ? "PitchInsight-V1.0-" + clip + ".mp4" : "PitchInsight-V0." + version + ".mp4"}
          aria-label="Download paired replay"
          title="Download paired replay"
        >
          <Download size={18} />
        </a>
      </div>
      {playbackError && <p role="alert">Unable to load this pair.</p>}
    </>
  );
}

function Upgrade({ result, initial }: { result: Results; initial: Clip }) {
  const [clip, setClip] = useState<Clip>(initial);
  const [start, setStart] = useState(180);
  const last = useRef(180);
  const { v09: a, v10: b, alignment: c } = result.upgrade[clip];
  const rows: [string, number, number][] = [
    ["Detected ball frames", a.detected, b.detected],
    ["Estimated frames", a.predicted, b.predicted],
    ["Missing frames", a.missing, b.missing],
    ["In-box detections", a.mapped_detected, b.mapped_detected],
    ["In-box estimates", a.mapped_predicted, b.mapped_predicted],
    [
      "Spot checks · Hits including estimates" + " / " + b.grid.checked,
      a.grid.detected_hits + a.grid.predicted_hits,
      b.grid.detected_hits + b.grid.predicted_hits,
    ],
    ["Spot checks · Direct hits" + " / " + b.grid.checked, a.grid.detected_hits, b.grid.detected_hits],
    ["Spot checks · Off target", a.grid.off_target, b.grid.off_target],
  ];
  if (a.shot && b.shot)
    rows.push([
      "Shot · Direct hits" + " / " + b.shot.checked,
      a.shot.detected_hits,
      b.shot.detected_hits,
    ]);
  const sample = clip === "replacement" ? "#sample" : "#original";
  return (
    <section className="comparison">
      <div className="line">
        <a className="back" href={sample}>
          <ArrowLeft size={18} />
          Coach review
        </a>
        <a className="back" href="#comparison">
          V0.1–V0.9 archive
        </a>
      </div>
      <h1>V1.0 · Ball tracking and calibration</h1>
      <p className="note">
        One clip, two versions. Both start from frame one using the same weights. · 357 frames · 30 fps
      </p>
      <div className="version-picker clips">
        {(["replacement", "original"] as const).map((key) => (
          <button
            key={key}
            aria-pressed={clip === key}
            onClick={() => {
              setStart(last.current);
              setClip(key);
            }}
          >
            {key === "original" ? "Original · Free kick" : "New · Cutback and shot"}
          </button>
        ))}
      </div>
      <div className="report pair-report">
        {result.upgrade.available.includes(clip) ? (
          <Pair
            key={clip}
            clip={clip}
            version={10}
            fps={result.fps}
            frames={result.frames}
            start={start}
            remember={(f) => {
              last.current = f;
            }}
          />
        ) : (
          <p className="note">Local media unavailable. Measured results are shown below.</p>
        )}
        <table>
          <thead>
            <tr>
              <th>Ball tracking</th>
              <th>V0.9</th>
              <th>V1.0</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([title, x, y]) => (
              <tr key={title}>
                <th scope="row">{title}</th>
                <td>{x}</td>
                <td>{y}</td>
                <td>
                  {y > x ? "+" : ""}
                  {y - x}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="note">
          Checks use a 15 px radius around visually marked centers every 0.5 s, skipping unclear frames.
          Detection counts measure coverage. Both clips informed development.
        </p>
        {b.shot && (
          <p className="note">
            Shot at 5.60–6.23 s · {b.shot.detected_hits} direct hits · {b.shot.predicted_hits} estimated
            hits · {b.shot.off_target} off target · {b.shot.missing} missing
          </p>
        )}
      </div>
      <div className="wide-control">
        <strong>
          Pitch line alignment · {(100 * c.line_support_v09).toFixed(2)}% →{" "}
          {(100 * c.line_support_v10).toFixed(2)}%
        </strong>
        <p>
          Share of shared visible model points within 4 px of likely pitch markings. The median
          difference from previous reference points is {c.median_px} px.
        </p>
        <a href={sample}>Inspect the alignment in coach review →</a>
      </div>
    </section>
  );
}

export function Comparison({ mode }: { mode: string }) {
  const [result, setResult] = useState<Results>();
  const [failed, setFailed] = useState(false);
  const [version, setVersion] = useState(5);
  const lastFrame = useRef(105);
  const [start, setStart] = useState(105);
  useEffect(() => {
    const controller = new AbortController();
    request<Results>("/api/comparison", { signal: controller.signal })
      .then(setResult)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);
  const names = [
    "Detection",
    "Field filter",
    "Tracking",
    "Teams",
    "Ball tracking",
    "Projection",
    "Heatmaps",
    "Web analysis",
    "Coach review",
  ];
  const back = (
    <div className="line">
      <a className="back" href="#sample">
        <ArrowLeft size={18} />
        New sample
      </a>
      <a className="back" href="#archive">
        V0.7 archive
      </a>
    </div>
  );
  if (!result)
    return (
      <>
        {back}
        <p role="status">{failed ? "Comparison unavailable." : "Loading…"}</p>
      </>
    );
  if (mode !== "comparison")
    return (
      <Upgrade result={result} initial={mode === "upgrade-original" ? "original" : "replacement"} />
    );
  const a = result.original[version - 1],
    b = result.replacement[version - 1];
  const values: [string, number, number][] = [
    ["Frames with ball detections", a.detected, b.detected],
    ["Frames without a ball result", a.missing, b.missing],
    ["Person boxes", a.person_boxes, b.person_boxes],
  ];
  if (version >= 5) values.splice(1, 0, ["Estimated ball frames", a.predicted, b.predicted]);
  if (version >= 3) values.push(["Temporary IDs", a.temporary_ids, b.temporary_ids]);
  if (version >= 4) values.push(["Both teams visible", a.both_teams, b.both_teams]);
  if (version >= 6)
    values.push(
      ["Valid projected points", a.mapped, b.mapped],
      ["Projected ball points", a.mapped_ball, b.mapped_ball],
    );
  if (version >= 7)
    values.push(
      ["Team A heatmap samples", a.team_samples[0], b.team_samples[0]],
      ["Team B heatmap samples", a.team_samples[1], b.team_samples[1]],
    );
  return (
    <section className="comparison">
      {back}
      <div className="line">
        <h1>Compare two match clips</h1>
        <a className="compare-link" href="#upgrade">
          View V1.0 →
        </a>
      </div>
      <p className="note">
        Two different attacks, each starting with an empty tracker. Switch versions at the same elapsed
        time. · 11.9 s · 30 fps · 1280 × 588
      </p>
      <div className="version-picker" role="group" aria-label="Version">
        {names.map((n, i) => (
          <button
            key={i}
            aria-pressed={version === i + 1}
            onClick={() => {
              setStart(lastFrame.current);
              setVersion(i + 1);
            }}
          >
            V0.{i + 1}
            <span>{n}</span>
          </button>
        ))}
      </div>
      <div className="report pair-report">
        {result.available.includes(version) ? (
          <Pair
            key={version}
            version={version}
            frames={result.frames}
            fps={result.fps}
            start={start}
            remember={(f) => {
              lastFrame.current = f;
            }}
          />
        ) : (
          <p className="note">Local replays are unavailable. The measured results are below.</p>
        )}
        <table>
          <thead>
            <tr>
              <th>
                V0.{version} · {names[version - 1]}
              </th>
              <th>Original</th>
              <th>New</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {values.map(([name, x, y]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td>{x.toLocaleString()}</td>
                <td>{y.toLocaleString()}</td>
                <td>
                  {y > x ? "+" : ""}
                  {(y - x).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="note">
          Counts measure tracker output, not accuracy. Temporary IDs may switch. The new clip has a
          yellow goalkeeper and officials, while the original settings expect blue and black.
        </p>
        {version >= 6 && (
          <p className="note">
            V0.6 maps only valid positions in the box. V0.7–V0.9 share the trajectory replay. The web and
            review tools reuse V0.5 tracking.
          </p>
        )}
      </div>
      <div className="wide-control">
        <strong>Same play · V0.5</strong>
        <p>
          Ball detections in the full view {result.wide.detected} / {result.frames} frames. After
          cropping to the attack {result.replacement[4].detected} / {result.frames} frames.
        </p>
      </div>
    </section>
  );
}
