import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download, Pause, Play } from "lucide-react";
import { useFrameClock } from "./CoachReview";
import { useText } from "./common";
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
  const t = useText();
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
        <strong>
          {clip
            ? t("V0.9 · Baseline", "V0.9 · 原算法")
            : t("Original · Penalty area", "原片 · 禁区站位")}
        </strong>
        <strong>
          {clip
            ? t("V1.0 · Small ball tracking", "V1.0 · 小目标追踪")
            : t("New · Cutback & shot", "新片 · 回传与射门")}
        </strong>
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
          aria-label={
            playing ? t("Pause both clips", "暂停两段视频") : t("Play both clips", "同步播放两段视频")
          }
          onClick={toggle}
        />
      </div>
      <div className="pair-controls">
        <button
          className="primary"
          disabled={playbackError}
          onClick={toggle}
          aria-label={playing ? t("Pause", "暂停") : t("Play", "播放")}
        >
          {playing ? <Pause size={16} /> : <Play size={16} />}
        </button>
        <time>{timecode(frame, fps)}</time>
        <input
          aria-label={t("Seek both clips", "同步定位")}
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
          aria-label={t("Download paired replay", "下载对比回放")}
          title={t("Download paired replay", "下载对比回放")}
        >
          <Download size={18} />
        </a>
      </div>
      {playbackError && (
        <p role="alert">{t("Unable to load this pair.", "该版本的对比回放加载失败。")}</p>
      )}
    </>
  );
}

function Upgrade({ result, initial }: { result: Results; initial: Clip }) {
  const t = useText();
  const [clip, setClip] = useState<Clip>(initial);
  const [start, setStart] = useState(180);
  const last = useRef(180);
  const { v09: a, v10: b, alignment: c } = result.upgrade[clip];
  const rows: [string, number, number][] = [
    [t("Detected ball frames", "足球直接检出帧数"), a.detected, b.detected],
    [t("Estimated frames", "短时推算帧数"), a.predicted, b.predicted],
    [t("Missing frames", "无足球输出的帧数"), a.missing, b.missing],
    [t("In-box detections", "禁区内足球直接检出"), a.mapped_detected, b.mapped_detected],
    [t("In-box estimates", "禁区内足球推算"), a.mapped_predicted, b.mapped_predicted],
    [
      t("Spot checks · Hits including estimates", "抽查 · 命中（含推算）") + " / " + b.grid.checked,
      a.grid.detected_hits + a.grid.predicted_hits,
      b.grid.detected_hits + b.grid.predicted_hits,
    ],
    [
      t("Spot checks · Direct hits", "抽查 · 直接检出且命中") + " / " + b.grid.checked,
      a.grid.detected_hits,
      b.grid.detected_hits,
    ],
    [t("Spot checks · Off target", "抽查 · 位置偏差超限"), a.grid.off_target, b.grid.off_target],
  ];
  if (a.shot && b.shot)
    rows.push([
      t("Shot · Direct hits", "射门 · 直接检出且命中") + " / " + b.shot.checked,
      a.shot.detected_hits,
      b.shot.detected_hits,
    ]);
  const sample = clip === "replacement" ? "#sample" : "#original";
  return (
    <section className="comparison">
      <div className="line">
        <a className="back" href={sample}>
          <ArrowLeft size={18} />
          {t("Coach review", "战术复盘")}
        </a>
        <a className="back" href="#comparison">
          {t("V0.1–V0.9 archive", "V0.1–V0.9 历史对比")}
        </a>
      </div>
      <h1>{t("V1.0 · Ball tracking and calibration", "V1.0 · 足球追踪与自动标定")}</h1>
      <p className="note">
        {t(
          "One clip, two versions. Both start from frame one using the same weights.",
          "同一片段、相同模型权重，两版都从首帧重新追踪。",
        )}{" "}
        · 357 {t("frames", "帧")} · 30 fps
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
            {key === "original"
              ? t("Original · Free kick", "原片 · 禁区任意球")
              : t("New · Cutback and shot", "新片 · 右路回传与射门")}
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
          <p className="note">
            {t(
              "Local media unavailable. Measured results are shown below.",
              "本机缺少回放文件，下方为实测结果。",
            )}
          </p>
        )}
        <table>
          <thead>
            <tr>
              <th>{t("Ball tracking", "足球追踪")}</th>
              <th>V0.9</th>
              <th>V1.0</th>
              <th>{t("Change", "变化")}</th>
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
          {t(
            "Checks use a 15 px radius around visually marked centers every 0.5 s, skipping unclear frames. Detection counts measure coverage. Both clips informed development.",
            "每 0.5 秒抽查一次，跳过球心不清楚的画面。距离目测球心不超过 15 像素计为命中。检出帧数表示覆盖情况，两段视频均参与了调试。",
          )}
        </p>
        {b.shot && (
          <p className="note">
            {t("Shot at 5.60–6.23 s", "射门区间 5.60–6.23 秒")} · {b.shot.detected_hits}{" "}
            {t("direct hits", "帧直接命中")} · {b.shot.predicted_hits}{" "}
            {t("estimated hits", "帧推算命中")} · {b.shot.off_target} {t("off target", "帧偏差超限")} ·{" "}
            {b.shot.missing} {t("missing", "帧无输出")}
          </p>
        )}
      </div>
      <div className="wide-control">
        <strong>
          {t("Pitch line alignment", "禁区标线对齐")} · {(100 * c.line_support_v09).toFixed(2)}% →{" "}
          {(100 * c.line_support_v10).toFixed(2)}%
        </strong>
        <p>
          {t(
            "Share of shared visible model points within 4 px of likely pitch markings. The median difference from previous reference points is",
            "两版共同可见的标线采样点中，距离白线候选区不超过 4 像素的占比。自动标定与原参考点的偏差中位数为",
          )}{" "}
          {c.median_px} px{t(".", "。")}
        </p>
        <a href={sample}>{t("Inspect the alignment in coach review", "在战术复盘中查看标定线")} →</a>
      </div>
    </section>
  );
}

export function Comparison({ mode }: { mode: string }) {
  const t = useText();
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
    t("Detection", "基础检测"),
    t("Field filter", "草地过滤"),
    t("Tracking", "球员追踪"),
    t("Teams", "球队分类"),
    t("Ball tracking", "足球追踪"),
    t("Projection", "禁区投影"),
    t("Heatmaps", "轨迹与热力图"),
    t("Web analysis", "网页分析"),
    t("Coach review", "战术复盘"),
  ];
  const back = (
    <div className="line">
      <a className="back" href="#sample">
        <ArrowLeft size={18} />
        {t("New sample", "新版示例")}
      </a>
      <a className="back" href="#archive">
        {t("V0.7 archive", "V0.7 原始存档")}
      </a>
    </div>
  );
  if (!result)
    return (
      <>
        {back}
        <p role="status">
          {failed ? t("Comparison unavailable.", "无法加载对比数据。") : t("Loading…", "正在加载…")}
        </p>
      </>
    );
  if (mode !== "comparison")
    return (
      <Upgrade result={result} initial={mode === "upgrade-original" ? "original" : "replacement"} />
    );
  const a = result.original[version - 1],
    b = result.replacement[version - 1];
  const values: [string, number, number][] = [
    [t("Frames with ball detections", "直接检出足球的帧数"), a.detected, b.detected],
    [t("Frames without a ball result", "无足球输出的帧数"), a.missing, b.missing],
    [t("Person boxes", "人员框总数"), a.person_boxes, b.person_boxes],
  ];
  if (version >= 5)
    values.splice(1, 0, [t("Estimated ball frames", "足球预测帧数"), a.predicted, b.predicted]);
  if (version >= 3)
    values.push([t("Temporary IDs", "临时追踪编号数"), a.temporary_ids, b.temporary_ids]);
  if (version >= 4)
    values.push([t("Both teams visible", "同时检出两队的帧数"), a.both_teams, b.both_teams]);
  if (version >= 6)
    values.push(
      [t("Valid projected points", "禁区内有效投影点"), a.mapped, b.mapped],
      [t("Projected ball points", "其中足球投影点"), a.mapped_ball, b.mapped_ball],
    );
  if (version >= 7)
    values.push(
      [t("Team A heatmap samples", "A 队热力图样本"), a.team_samples[0], b.team_samples[0]],
      [t("Team B heatmap samples", "B 队热力图样本"), a.team_samples[1], b.team_samples[1]],
    );
  return (
    <section className="comparison">
      {back}
      <div className="line">
        <h1>{t("Compare two match clips", "新旧片段对比")}</h1>
        <a className="compare-link" href="#upgrade">
          {t("View V1.0", "查看 V1.0")} →
        </a>
      </div>
      <p className="note">
        {t(
          "Two different attacks, each starting with an empty tracker. Switch versions at the same elapsed time.",
          "两次不同的进攻，均从第一帧重新追踪。切换版本时保留当前时间。",
        )}{" "}
        · 11.9 s · 30 fps · 1280 × 588
      </p>
      <div className="version-picker" role="group" aria-label={t("Version", "版本")}>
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
          <p className="note">
            {t(
              "Local replays are unavailable. The measured results are below.",
              "本机缺少对比视频，以下是实际运行结果。",
            )}
          </p>
        )}
        <table>
          <thead>
            <tr>
              <th>
                V0.{version} · {names[version - 1]}
              </th>
              <th>{t("Original", "原片")}</th>
              <th>{t("New", "新片")}</th>
              <th>{t("Change", "变化")}</th>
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
          {t(
            "Counts measure tracker output, not accuracy. Temporary IDs may switch. The new clip has a yellow goalkeeper and officials, while the original settings expect blue and black.",
            "帧数反映模型输出情况，无法衡量准确率。追踪编号可能切换。新片中门将和裁判均穿黄色，沿用的蓝衣门将和黑衣裁判配置会影响分队。",
          )}
        </p>
        {version >= 6 && (
          <p className="note">
            {t(
              "V0.6 maps only valid positions in the box. V0.7–V0.9 share the trajectory replay. The web and review tools reuse V0.5 tracking.",
              "V0.6 仅投影禁区内的有效坐标。V0.7 至 V0.9 使用相同的轨迹回放，网页和复盘工具沿用 V0.5 的追踪算法。",
            )}
          </p>
        )}
      </div>
      <div className="wide-control">
        <strong>{t("Same play · V0.5", "同一回合 · V0.5 裁切对照")}</strong>
        <p>
          {t("Ball detections in the full view", "全景直接检出足球")} {result.wide.detected} /{" "}
          {result.frames} {t("frames. After cropping to the attack", "帧，裁切到进攻区域后为")}{" "}
          {result.replacement[4].detected} / {result.frames} {t("frames.", "帧。")}
        </p>
      </div>
    </section>
  );
}
