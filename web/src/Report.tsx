import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download } from "lucide-react";
import { fileURL, request, sample, isExample, type Job, type ReportData } from "./model";
import { colors, kitName, Meta, Modal, title, useText } from "./common";
import { CoachReview } from "./CoachReview";

function Ball({ data }: { data: ReportData }) {
  const t = useText();
  const { detected, predicted, missing } = data.ball;
  const groups = [
    [t("Detected", "实际检测"), detected, "#1953ff"],
    [t("Predicted", "短时预测"), predicted, "#ff922e"],
    [t("Missing", "无输出"), missing, "#b4bdce"],
  ] as const;
  return (
    <div className="ball">
      <h3>{t("Ball tracking", "足球追踪")}</h3>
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
        {t(
          "Frame counts show when the ball tracker produced a result. Predictions fill short gaps and may drift.",
          "帧数表示足球追踪器的输出情况，不能代表识别准确率。短时预测可能偏移。",
        )}
      </p>
      <p className="note">
        {t("Temporary person IDs", "临时人员 ID")} · {data.temporary_ids}　
        {t(
          "IDs can switch after occlusion. They do not count unique players.",
          "遮挡可能引起 ID 切换，不能据此统计球员人数。",
        )}
      </p>
    </div>
  );
}

function Heatmaps({ data }: { data: ReportData }) {
  const t = useText();
  const pitch = data.space === "pitch";
  const max = Math.max(0, ...data.heat.flat().map((c) => c[2]));
  return (
    <section>
      <h3>
        {pitch
          ? t("Right penalty area", "右侧禁区")
          : t("Positions in the video frame", "视频画面中的位置分布")}
      </h3>
      <p className="note">
        {pitch
          ? t(
              "Calibrated area only. Each cell shows cumulative observations per nominal square meter, including assigned goalkeepers.",
              "只显示已标定区域。每格约一平方米，累计观测时间包含已分队的门将。",
            )
          : t(
              "These 32 × 18 grids follow the camera, not field coordinates. Camera movement affects the pattern. Pitch mapping requires a matching calibration.",
              "当前片段没有匹配的球场标定。32 × 18 网格表示画面内的位置，分布会随镜头移动而变化。",
            )}
      </p>
      <div className="maps">
        {data.heat.map((grid, i) => {
          const name = t("Team ", "球队 ") + (i ? "B" : "A");
          const total = grid.reduce((s, c) => s + c[2], 0) / data.fps;
          return (
            <div key={name}>
              <div className="line">
                <strong>
                  <i className="swatch" style={{ background: colors[data.kits[i]] }} />
                  {name} · {kitName(t, data.kits[i])}
                </strong>
                <span>
                  {total.toFixed(2)} {t("person-s", "人秒")}
                </span>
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
                    <title>
                      {(n / data.fps).toFixed(2)} {t("person-s", "人秒")}
                    </title>
                  </rect>
                ))}
                {pitch && (
                  <g stroke="white" opacity=".8" strokeWidth=".12" fill="none">
                    <path d="M0 2.5H43 M1.34 2.5V19H41.66V2.5 M12.34 2.5V8H30.66V2.5 M17.84 2.5V.6H25.16V2.5 M14.19 19A9.15 9.15 0 0 0 28.81 19" />
                    <circle cx="21.5" cy="13.5" r=".2" fill="white" />
                  </g>
                )}
              </svg>
              {!grid.length && (
                <p className="note">
                  {t("No samples for this kit color.", "没有该球衣颜色的有效样本。")}
                </p>
              )}
            </div>
          );
        })}
      </div>
      <div className="keyline">
        0 <span /> {(max / data.fps).toFixed(2)} {t("person-seconds / cell", "人秒 / 格")}
      </div>
      <p className="note">
        {t(
          "One player observed for one second adds one person-second. Totals include simultaneous observations and do not measure possession.",
          "观测到一名球员一秒计为一人秒。多人同时出现时会分别累计，不能据此推断控球率。",
        )}
      </p>
    </section>
  );
}

function Exports({ job, close, data }: { job: Job; close: () => void; data: ReportData }) {
  const t = useText();
  const files = [[t("Report", "分析报告"), "report.json"]];
  if (job.video)
    files.push(
      [t("Coach's notes & drawings", "教练批注和绘图"), "review.json"],
      [t("Annotated replay", "标注回放"), "video.mp4"],
    );
  if (job.video && data.calibration?.method === "automatic")
    files.push([t("Automatic calibration", "自动标定参数"), "calibration.json"]);
  if (job.video && job.id !== "archive") {
    files.push([t("Detections", "逐帧检测"), "detections.csv"]);
    if (job.space === "pitch") files.push([t("Pitch positions", "球场坐标"), "positions.csv"]);
    if (job.space === "pitch" && !isExample(job))
      files.push(
        [t("Team heatmaps", "球队热力图"), "v07_team_heatmaps.png"],
        [t("V0.7 summary", "V0.7 统计"), "v07_summary.json"],
      );
  }
  return (
    <Modal heading={t("Export data", "导出数据")} close={close}>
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
  const t = useText();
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
        {t("Analysis library", "分析记录")}
      </a>
      <div className="line report-title">
        <div>
          <h1>
            <bdi>{title(job, t)}</bdi>
          </h1>
          <Meta job={job} />
        </div>
        <button className="primary" onClick={() => setShow(true)}>
          <Download size={20} />
          {t("Export data", "导出数据")}
        </button>
      </div>
      {error && (
        <p role="alert">
          {t("Unable to load the report. Refresh to retry.", "报告加载失败，请刷新重试。")}
        </p>
      )}
      {data && (
        <article className="report">
          {(job.video || isExample(job)) && (
            <div className="tabs">
              {job.video && (
                <button aria-pressed={!maps} onClick={() => setMaps(false)}>
                  {t("Coach review", "战术复盘")}
                </button>
              )}
              <button
                aria-pressed={maps || !job.video}
                onClick={() => {
                  player.current?.pause();
                  setMaps(true);
                }}
              >
                {t("Heatmaps", "热力图")}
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
                  {t("Compare versions", "版本对比")}
                </a>
              )}
            </div>
          )}
          {data.calibration && (
            <p className="calibration-status">
              <strong>V1.0</strong>
              {data.calibration.method === "automatic" ? (
                <>
                  {t("Auto-calibrated · Right penalty area", "自动标定 · 右侧禁区")} ·{" "}
                  {data.calibration.keyframes} {t("keyframes", "个关键帧")}
                </>
              ) : data.calibration.method === "reference" ? (
                t("Using the saved reference calibration", "使用已保存的参考标定")
              ) : (
                t("Pitch geometry uncertain · Camera view", "未能可靠识别禁区 · 使用画面坐标")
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
                {t(
                  "This example includes summary data. Replay requires the matching local video.",
                  "此示例提供汇总数据，回放需要本机有对应的分析视频。",
                )}
              </p>
            ) : job.id === sample ? (
              <p className="note">
                {t(
                  "At 6.0 s, check the moving ball against the board. The shot starts with motion blur. Dashed boxes indicate estimates.",
                  "点「射门途中」看球进入禁区。起脚时有运动模糊，虚线框表示推算位置。",
                )}
              </p>
            ) : job.id === "archive" ? (
              <p className="note">
                {t(
                  "V0.7 archive · Original match footage is excluded from the public repository.",
                  "V0.7 存档 · 公开仓库不包含原始比赛视频。",
                )}
              </p>
            ) : (
              <p className="note">
                {t(
                  "Red boxes mark Team A, cyan boxes mark Team B. Dashed ball boxes indicate estimates.",
                  "红框表示 A 队，青框表示 B 队，虚线足球框表示预测位置。",
                )}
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
