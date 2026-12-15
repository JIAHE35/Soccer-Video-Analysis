import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download } from "lucide-react";
import { fileURL, request, sample, isExample, type Job, type ReportData } from "./model";
import { colors, kitName, Meta, Modal, title } from "./common";
import { CoachReview } from "./CoachReview";

function Ball({ data }: { data: ReportData }) {
  const { detected, predicted, missing } = data.ball;
  const groups = [
    ["Detected", detected, "#1953ff"],
    ["Predicted", predicted, "#ff922e"],
    ["Missing", missing, "#b4bdce"],
  ] as const;
  return (
    <div className="ball">
      <h3>Ball tracking</h3>
      <div className="stack" aria-hidden="true">
        {groups.map(([label, n, color]) => (
          <div key={label} style={{ flex: n, background: color }} />
        ))}
      </div>
      <div className="keys">
        {groups.map(([label, n, color]) => (
          <span key={label}>
            <i style={{ background: color }} />
            {label} <strong>{n.toLocaleString()}</strong>{" "}
            <small>{((100 * n) / data.frames).toFixed(1)}%</small>
          </span>
        ))}
      </div>
      <p className="note">
        Frame counts show when the ball tracker produced a result. Predictions fill short gaps and may
        drift.
      </p>
      <p className="note">
        The tracker assigned {data.temporary_ids} temporary IDs. A player can receive a new ID after
        an occlusion, so this total can differ from the number of players.
      </p>
    </div>
  );
}

function Heatmaps({ data }: { data: ReportData }) {
  const pitch = data.space === "pitch";
  const max = Math.max(0, ...data.heat.flat().map((c) => c[2]));
  return (
    <section>
      <h3>{pitch ? "Right penalty area" : "Positions in the video frame"}</h3>
      <p className="note">
        {pitch
          ? "Calibrated area only. Each cell shows cumulative observations per nominal square meter, including assigned goalkeepers."
          : "These 32 × 18 grids follow the camera, not field coordinates. Camera movement affects the pattern. Pitch mapping requires a matching calibration."}
      </p>
      <div className="maps">
        {data.heat.map((grid, i) => {
          const name = "Team " + (i ? "B" : "A");
          const total = grid.reduce((s, c) => s + c[2], 0) / data.fps;
          return (
            <div key={name}>
              <div className="line">
                <strong>
                  <i className="swatch" style={{ background: colors[data.kits[i]] }} />
                  {name} · {kitName(data.kits[i])}
                </strong>
                <span>{total.toFixed(2)} person-s</span>
              </div>
              <svg
                role="img"
                aria-label={name}
                className="map"
                viewBox={pitch ? "0 0 43 24" : "0 0 32 18"}
              >
                {grid.map(([x, y, n]) => (
                  <rect
                    key={x + "-" + y}
                    x={pitch ? y - 12.5 : x}
                    y={pitch ? 106.5 - x : y}
                    width={pitch ? Math.min(1, 54.16 - y) : 1}
                    height={pitch && x === 88 ? 0.5 : 1}
                    fill="#ffe051"
                    opacity={n / max}
                  >
                    <title>{(n / data.fps).toFixed(2)} person-s</title>
                  </rect>
                ))}
                {pitch && (
                  <g stroke="white" opacity=".8" strokeWidth=".12" fill="none">
                    <path d="M0 2.5H43 M1.34 2.5V19H41.66V2.5 M12.34 2.5V8H30.66V2.5 M17.84 2.5V.6H25.16V2.5 M14.19 19A9.15 9.15 0 0 0 28.81 19" />
                    <circle cx="21.5" cy="13.5" r=".2" fill="white" />
                  </g>
                )}
              </svg>
              {!grid.length && <p className="note">No samples for this kit color.</p>}
            </div>
          );
        })}
      </div>
      <div className="keyline">
        0 <span /> {(max / data.fps).toFixed(2)} person-seconds / cell
      </div>
      <p className="note">
        One player observed for one second adds one person-second. Totals include simultaneous
        observations and do not measure possession.
      </p>
    </section>
  );
}

function Exports({ job, close, data }: { job: Job; close: () => void; data: ReportData }) {
  const files = [["Report", "report.json"]];
  if (job.video)
    files.push(["Coach's notes & drawings", "review.json"], ["Annotated replay", "video.mp4"]);
  if (job.video && data.calibration?.method === "automatic")
    files.push(["Automatic calibration", "calibration.json"]);
  if (job.video && job.id !== "archive") {
    files.push(["Detections", "detections.csv"]);
    if (job.space === "pitch") files.push(["Pitch positions", "positions.csv"]);
    if (job.space === "pitch" && !isExample(job))
      files.push(["Team heatmaps", "v07_team_heatmaps.png"], ["V0.7 summary", "v07_summary.json"]);
  }
  return (
    <Modal heading="Export data" close={close}>
      {files.map(([label, file]) => (
        <a className="export" key={file} download={file} href={fileURL(job.id, file)}>
          <Download size={18} />
          {label}
          <small>{file.split(".").pop()?.toUpperCase()}</small>
        </a>
      ))}
    </Modal>
  );
}

export function Report({ job, onEditing }: { job: Job; onEditing: (editing: boolean) => void }) {
  const [data, setData] = useState<ReportData>();
  const [error, setError] = useState(false),
    [show, setShow] = useState(false),
    [maps, setMaps] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    request<ReportData>(fileURL(job.id, "report.json"), { signal: controller.signal })
      .then(setData)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [job.id]);
  return (
    <>
      <a className="back" href="#">
        <ArrowLeft size={20} />
        Analysis library
      </a>
      <div className="line report-title">
        <div>
          <h1>
            <bdi>{title(job)}</bdi>
          </h1>
          <Meta job={job} />
        </div>
        <button className="primary" onClick={() => setShow(true)}>
          <Download size={20} />
          Export data
        </button>
      </div>
      {error && <p role="alert">Unable to load the report. Refresh to retry.</p>}
      {data && (
        <article className="report">
          {(job.video || isExample(job)) && (
            <div className="tabs">
              {job.video && (
                <button aria-pressed={!maps} onClick={() => setMaps(false)}>
                  Coach review
                </button>
              )}
              <button
                aria-pressed={maps || !job.video}
                onClick={() => {
                  player.current?.pause();
                  setMaps(true);
                }}
              >
                Heatmaps
              </button>
              {isExample(job) && (
                <a
                  className="compare-link"
                  href={
                    job.id === "original"
                      ? "#upgrade-original"
                      : job.id === "archive"
                        ? "#comparison"
                        : "#upgrade"
                  }
                >
                  Compare versions
                </a>
              )}
            </div>
          )}
          {data.calibration && (
            <p className="calibration-status">
              <strong>V1.0</strong>
              {data.calibration.method === "automatic" ? (
                <>
                  {"Auto-calibrated · Right penalty area"} · {data.calibration.keyframes} {"keyframes"}
                </>
              ) : data.calibration.method === "reference" ? (
                "Using the saved reference calibration"
              ) : (
                "Pitch geometry uncertain · Camera view"
              )}
            </p>
          )}
          {maps && <Heatmaps data={data} />}
          <div hidden={maps}>
            {job.video ? (
              <CoachReview job={job} data={data} player={player} visible={!maps} onEditing={onEditing} />
            ) : (
              <div className="archive">
                <Heatmaps data={data} />
              </div>
            )}
            {!job.video && job.id !== "archive" ? (
              <p className="note">
                This example includes summary data. Replay requires the matching local video.
              </p>
            ) : job.id === sample ? (
              <p className="note">
                At 6.0 s, check the moving ball against the board. The shot starts with motion blur.
                Dashed boxes indicate estimates.
              </p>
            ) : job.id === "archive" ? (
              <p className="note">
                V0.7 archive · Original match footage is excluded from the public repository.
              </p>
            ) : (
              <p className="note">
                Red boxes mark Team A, cyan boxes mark Team B. Dashed ball boxes indicate estimates.
              </p>
            )}
            <Ball data={data} />
          </div>
        </article>
      )}
      {show && data && <Exports data={data} job={job} close={() => setShow(false)} />}
    </>
  );
}
