import { useEffect, useEffectEvent, useRef, useState, type RefObject } from "react";
import {
  BookmarkPlus,
  ChevronFirst,
  ChevronLast,
  CirclePlay,
  Clapperboard,
  Edit3,
  ExternalLink,
  Pause,
  Play,
  StepBack,
  StepForward,
  Trash2,
  Crosshair,
  PencilLine,
} from "lucide-react";
import { Modal, useText, type Translate } from "./common";
import { fileURL, request, sample, type Job, type ReportData } from "./model";
import {
  atTime,
  pitchOverlay,
  type Key,
  changeMoment,
  clampFrame,
  crossedMarker,
  drawReplayFrame,
  kinds,
  markerColors,
  seekTime,
  timecode,
  type Dot,
  type Kind,
  type Moment,
  type Review,
} from "./review";
import { Tactics } from "./Tactics";
import "./review.css";

const label = (t: Translate, kind: Kind) =>
  ({
    general: t("Key moment", "关键时刻"),
    attack: t("Attack", "进攻"),
    defense: t("Defense", "防守"),
    setPiece: t("Set piece", "定位球"),
  })[kind];

export function useFrameClock(
  player: RefObject<HTMLVideoElement | null>,
  fps: number,
  count: number,
  stops?: Moment[],
) {
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playbackError, setError] = useState(false);
  const surface = useRef<HTMLCanvasElement>(null);
  const display = useEffectEvent((time: number) => {
    const next = atTime(time, fps, count);
    const stop = stops && crossedMarker(stops, frame, next);
    if (stop) seek(stop.frame);
    else setFrame(next);
  });
  useEffect(() => {
    const video = player.current!;
    const canvas = surface.current!;
    // Embedded browsers can lose the native video layer while their media clock
    // keeps ticking. Present the same decoded frame in the page's drawing layer.
    const paint = () => drawReplayFrame(video, canvas);
    const present = (time: number) => {
      if (video.seeking || video.paused) return;
      paint();
      display(time);
    };
    let callback = 0;
    const videoFrame = (_now: number, meta: VideoFrameCallbackMetadata) => {
      present(meta.mediaTime);
      callback = video.requestVideoFrameCallback(videoFrame);
    };
    const tick = () => {
      present(video.currentTime);
      callback = requestAnimationFrame(tick);
    };
    const supported = typeof video.requestVideoFrameCallback === "function";
    const start = () => {
      callback = supported ? video.requestVideoFrameCallback(videoFrame) : requestAnimationFrame(tick);
    };
    const stop = () => {
      if (supported) video.cancelVideoFrameCallback(callback);
      else cancelAnimationFrame(callback);
    };
    video.addEventListener("play", start);
    video.addEventListener("pause", stop);
    video.addEventListener("loadeddata", paint);
    video.addEventListener("seeked", paint);
    video.addEventListener("pause", paint);
    canvas.addEventListener("contextrestored", paint);
    document.addEventListener("visibilitychange", paint);
    paint();
    if (!video.paused) start();
    return () => {
      video.removeEventListener("play", start);
      video.removeEventListener("pause", stop);
      video.removeEventListener("loadeddata", paint);
      video.removeEventListener("seeked", paint);
      video.removeEventListener("pause", paint);
      canvas.removeEventListener("contextrestored", paint);
      document.removeEventListener("visibilitychange", paint);
      stop();
    };
  }, [player, fps, count]);

  function seek(value: number) {
    const video = player.current!;
    const target = clampFrame(value, count);
    video.pause();
    video.currentTime = seekTime(target, fps);
    setFrame(target);
  }
  function toggle() {
    const video = player.current!;
    if (!video.paused) {
      seek(frame);
      return;
    }
    if (frame === count - 1 || video.ended) seek(0);
    video.play().catch((e) => {
      if (e.name !== "AbortError") setError(true);
    });
  }
  return {
    frame,
    surface,
    playing,
    seek,
    toggle,
    playbackError,
    events: {
      onPlay: () => setPlaying(true),
      onPause: () => setPlaying(false),
      onEnded: () => {
        setPlaying(false);
        // The duration itself is beyond the final frame's presentation interval.
        seek(count - 1);
      },
      onError: () => setError(true),
    },
  };
}

function MomentEditor({
  draft,
  update,
  save,
  saving,
  close,
  existing,
  fps,
}: {
  draft: Moment;
  update: (next: Moment) => void;
  save: () => void;
  saving: boolean;
  close: () => void;
  existing: boolean;
  fps: number;
}) {
  const t = useText();
  return (
    <form
      className="editor"
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <div className="editor-head">
        <label htmlFor="moment-text">
          <PencilLine size={18} />
          {t("Coach’s note", "教练批注")} <time>{timecode(draft.frame, fps)}</time>
        </label>
        <div className="moment-kinds" role="group" aria-label={t("Category", "分类")}>
          {kinds.map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={draft.kind === k}
              disabled={saving}
              onClick={() => update({ ...draft, kind: k })}
            >
              {label(t, k)}
            </button>
          ))}
        </div>
      </div>
      <textarea
        id="moment-text"
        rows={2}
        maxLength={600}
        disabled={saving}
        value={draft.text}
        placeholder={t(
          "What should the team notice? Leave blank to save just the marker.",
          "希望队员注意什么？留空可只保存标记。",
        )}
        onChange={(e) => update({ ...draft, text: e.target.value })}
      />
      <div className="editor-foot">
        <small>{draft.text.length} / 600</small>
        <button type="button" className="secondary" disabled={saving} onClick={close}>
          {t("Cancel", "取消")}
        </button>
        <button type="submit" className="primary" disabled={saving}>
          {saving
            ? t("Saving…", "保存中…")
            : existing
              ? t("Save changes", "保存修改")
              : t("Save marker", "保存标记")}
        </button>
      </div>
    </form>
  );
}

type Props = {
  job: Job;
  data: ReportData;
  player: RefObject<HTMLVideoElement | null>;
  visible: boolean;
  onEditing: (editing: boolean) => void;
};
export function CoachReview({ job, data, player, visible, onEditing }: Props) {
  const t = useText();
  const { fps, frames, space } = data;
  const [lines, setLines] = useState<Key[]>([]);
  const [showLines, setShowLines] = useState(false);
  const [dots, setDots] = useState<Dot[][] | null>();
  const [notes, setNotes] = useState<Review>();
  const [pauseOnMarks, setPauseOnMarks] = useState(false);
  const { frame, surface, playing, seek, toggle, events, playbackError } = useFrameClock(
    player,
    fps,
    frames,
    pauseOnMarks ? notes?.moments : undefined,
  );
  const [draft, setDraft] = useState<Moment>();
  const [deletion, setDeletion] = useState<Moment>();
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [speed, setSpeed] = useState(1);
  const shell = useRef<HTMLDivElement>(null);
  const reviewURL = fileURL(job.id, "review.json");
  const moments = notes?.moments || [];
  const current = moments.find((m) => m.frame === frame);
  const before = moments.filter((m) => m.frame < frame).at(-1);
  const after = moments.find((m) => m.frame > frame);
  const frozen = !!draft || saving;
  const ready = !!notes && !playbackError;
  const dataPitch = space === "pitch";
  const hasBoard = !!dots;
  const crop = dataPitch && hasBoard;
  const width = data.width || 1280,
    height = data.height || 588;
  const existing = !!current;

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    if (data.calibration?.method === "automatic") {
      request<{ keyframes: Key[] }>(fileURL(job.id, "calibration.json"), options)
        .then((r) => setLines(r.keyframes))
        .catch(() => {
          if (!controller.signal.aborted) setLines([]);
        });
    }
    request<Dot[][]>(fileURL(job.id, "timeline.json"), options)
      .then(setDots)
      .catch(() => {
        if (!controller.signal.aborted) setDots(null);
      });
    request<Review>(reviewURL, options)
      .then(setNotes)
      .catch(() => {
        if (!controller.signal.aborted) setMessage("load");
      });
    return () => controller.abort();
  }, [job.id, reviewURL, data.calibration?.method]);

  function jump(target: number) {
    seek(target);
    shell.current?.scrollIntoView({ block: "start" });
  }
  function edit(target = frame) {
    if (frozen || !ready) return;
    jump(target);
    setMessage("");
    setDraft(
      moments.find((m) => m.frame === target) || {
        frame: target,
        kind: "general",
        text: "",
        drawings: [],
      },
    );
  }
  async function commit(moment: Moment, remove = false) {
    if (!notes || saving) return;
    setSaving(true);
    const updated = changeMoment(notes, { ...moment, text: moment.text.trim() }, remove);
    try {
      const saved = await request<Review>(reviewURL, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(updated),
      });
      setNotes(saved);
      setDraft(undefined);
      setDeletion(undefined);
      setMessage("");
    } catch (e) {
      setDeletion(undefined);
      const code = (e as Error).message;
      if (code === "conflict") {
        setMessage("conflict");
        try {
          setNotes(await request<Review>(reviewURL));
        } catch {
          setMessage("load");
        }
      } else setMessage("save");
    } finally {
      setSaving(false);
    }
  }

  const keys = useEffectEvent((e: KeyboardEvent) => {
    if (!visible || frozen || deletion) return;
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
    const target = e.target as HTMLElement;
    if (target.closest("input,textarea,select,[contenteditable]")) return;
    if (e.code === "Space" && target.closest("button,a")) return;
    switch (e.code) {
      case "Space":
        toggle();
        break;
      case "ArrowLeft":
        seek(frame - 1);
        break;
      case "ArrowRight":
        seek(frame + 1);
        break;
      case "KeyM":
        edit();
        break;
      default:
        return;
    }
    e.preventDefault();
  });
  useEffect(() => {
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, []);
  useEffect(() => {
    if (!frozen) return;
    onEditing(true);
    function guard(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", guard);
    return () => {
      onEditing(false);
      window.removeEventListener("beforeunload", guard);
    };
  }, [frozen, onEditing]);

  const pct = (n: number) => (100 * n) / Math.max(frames - 1, 1) + "%";
  const limit = momentLimitReached(moments, current);
  return (
    <div ref={shell} className="review-studio">
      <div className={"studio-media" + (dots === null ? " single" : "")}>
        <section className="replay">
          <div className="media-heading">
            <strong>
              <Clapperboard size={17} />
              {t("Match replay", "比赛回放")}
              <a
                href={fileURL(job.id, "video.mp4")}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("Open replay in new tab", "在新标签页打开回放")}
                title={t("Open replay in new tab", "在新标签页打开回放")}
                onClick={() => player.current?.pause()}
              >
                <ExternalLink size={16} />
              </a>
            </strong>
            <span>
              {t("Frame", "帧")} {frame + 1} / {frames}
            </span>
          </div>
          <div className="replay-stage">
            <div
              className={crop ? "pitch-crop" : "whole-frame"}
              style={crop ? { aspectRatio: width + "/" + height } : undefined}
            >
              <video
                style={crop ? { width: ((width + 520) * 100) / width + "%" } : undefined}
                ref={player}
                playsInline
                muted
                preload="auto"
                src={fileURL(job.id, "video.mp4")}
                aria-label={t("Annotated replay", "标注回放")}
                {...events}
              />
              <canvas
                ref={surface}
                aria-hidden="true"
                style={crop ? { width: ((width + 520) * 100) / width + "%" } : undefined}
              />
              {crop && showLines && (
                <svg className="pitch-lines" aria-hidden="true" viewBox={"0 0 " + width + " " + height}>
                  {pitchOverlay(lines, frame).map((line, i) => (
                    <polyline key={i} points={line} />
                  ))}
                </svg>
              )}
            </div>
            {!frozen && (
              <button
                className="video-toggle"
                onClick={toggle}
                aria-label={playing ? t("Pause video", "暂停视频") : t("Play video", "播放视频")}
              >
                {!playing && frame === 0 && !current && <CirclePlay size={52} strokeWidth={1.4} />}
              </button>
            )}
          </div>
          <div className="board-key">
            {crop && lines.length > 0 ? (
              <label className="line-switch">
                <input
                  type="checkbox"
                  checked={showLines}
                  onChange={(e) => setShowLines(e.currentTarget.checked)}
                />
                {t("Show pitch lines", "显示标定线")}
              </label>
            ) : dataPitch ? (
              t("Goal at top on board · Valid area only", "战术板球门朝上 · 仅显示已标定区域")
            ) : (
              t("Image positions follow camera movement", "画面坐标随镜头移动，不代表球场实际距离")
            )}
          </div>
        </section>
        {hasBoard ? (
          <Tactics
            dots={dots?.[frame] || []}
            pitch={dataPitch}
            outside={data.outside_ball?.[frame]}
            editing={!!draft && !saving}
            drawings={draft?.drawings || current?.drawings || []}
            update={(drawings) => draft && setDraft({ ...draft, drawings })}
          />
        ) : (
          dots === undefined && <p role="status">{t("Loading positions…", "正在加载逐帧位置…")}</p>
        )}
      </div>
      {dots === null && (
        <p className="note">
          {t(
            "Position file missing or unmatched. Text markers are still available.",
            "缺少匹配的逐帧坐标文件，仍可添加文字标记。",
          )}
        </p>
      )}
      {playbackError && (
        <p role="alert">
          {t("Replay unavailable. Check the local MP4 file.", "回放不可用，请检查本地 MP4 文件。")}
        </p>
      )}
      <div className="time-track">
        <input
          type="range"
          min={0}
          max={frames - 1}
          step={1}
          value={frame}
          disabled={frozen}
          aria-label={t("Seek by frame", "按帧定位")}
          aria-valuetext={timecode(frame, fps)}
          onChange={(e) => seek(e.target.valueAsNumber)}
          style={{
            backgroundImage:
              "linear-gradient(to right,var(--blue) " + pct(frame) + ",#dce4f1 " + pct(frame) + ")",
          }}
        />
        <div className="pins">
          {moments.map((m) => (
            <button
              key={m.frame}
              style={{ left: pct(m.frame), color: markerColors[m.kind] }}
              aria-current={m.frame === frame}
              aria-label={t("Jump to ", "定位到 ") + timecode(m.frame, fps)}
              title={timecode(m.frame, fps) + " " + m.text}
              disabled={frozen}
              onClick={() => seek(m.frame)}
            >
              <span />
            </button>
          ))}
        </div>
      </div>
      <div className="transport">
        <div className="shuttle">
          <button
            aria-label={t("Previous marker", "上一标记")}
            title={t("Previous marker", "上一标记")}
            disabled={frozen || !before}
            onClick={() => before && seek(before.frame)}
          >
            <ChevronFirst />
          </button>
          <button
            aria-label={t("Previous frame", "上一帧")}
            title={t("Previous frame", "上一帧")}
            disabled={frozen || frame === 0}
            onClick={() => seek(frame - 1)}
          >
            <StepBack />
          </button>
          <button
            className="play-action"
            aria-label={playing ? t("Pause", "暂停") : t("Play", "播放")}
            onClick={toggle}
            disabled={frozen || playbackError}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <button
            aria-label={t("Next frame", "下一帧")}
            title={t("Next frame", "下一帧")}
            disabled={frozen || frame === frames - 1}
            onClick={() => seek(frame + 1)}
          >
            <StepForward />
          </button>
          <button
            aria-label={t("Next marker", "下一标记")}
            title={t("Next marker", "下一标记")}
            disabled={frozen || !after}
            onClick={() => after && seek(after.frame)}
          >
            <ChevronLast />
          </button>
        </div>
        <time>
          {timecode(frame, fps)} <small>/ {timecode(frames, fps)}</small>
        </time>
        <select
          aria-label={t("Playback speed", "播放速度")}
          value={speed}
          disabled={frozen}
          onChange={(e) => {
            const rate = Number(e.target.value);
            setSpeed(rate);
            player.current!.playbackRate = rate;
          }}
        >
          {[0.25, 0.5, 0.75, 1, 1.5, 2].map((n) => (
            <option key={n} value={n}>
              {n}×
            </option>
          ))}
        </select>
        {!!moments.length && !draft && (
          <label className="auto-stop">
            <input
              type="checkbox"
              checked={pauseOnMarks}
              onChange={(e) => setPauseOnMarks(e.target.checked)}
            />
            {t("Pause at markers", "到标记处暂停")}
          </label>
        )}
        {!draft && (
          <button
            className="primary mark-action"
            disabled={!ready || saving || limit}
            onClick={() => edit()}
          >
            {current ? <Edit3 size={17} /> : <BookmarkPlus size={18} />}
            {current ? t("Edit marker", "编辑标记") : t("Mark moment", "标记时刻")}
          </button>
        )}
      </div>
      {job.id === sample && !draft && (
        <div className="sample-cues" role="group" aria-label={t("Sample highlights", "示例片段导航")}>
          {[
            { target: 111, title: t("Cutback", "右路回传") },
            { target: 180, title: t("Shot in flight", "射门途中") },
            { target: 201, title: t("Keeper collects", "门将接球") },
          ].map(({ target, title }) => (
            <button
              key={target}
              aria-current={frame === target}
              disabled={playbackError}
              onClick={() => jump(target)}
            >
              <time>{(target / fps).toFixed(1)}s</time>
              {title}
            </button>
          ))}
        </div>
      )}
      {current?.text && !draft && !playing && (
        <p className="frame-note" style={{ borderColor: markerColors[current.kind] }}>
          <strong style={{ color: markerColors[current.kind] }}>{label(t, current.kind)}</strong>
          {current.text}
        </p>
      )}
      {message && (
        <p role="alert">
          {message === "conflict"
            ? t(
                "Another tab saved changes. Latest markers loaded. Check them before saving again.",
                "其他窗口已修改批注。已加载最新标记，请核对后再保存。",
              )
            : message === "load"
              ? t("Could not load markers. Reload the report.", "标记加载失败，请刷新报告。")
              : t(
                  "Unable to save. Check the local server and try again.",
                  "保存失败，请检查本地服务后重试。",
                )}
        </p>
      )}
      {limit && (
        <p className="note">
          {t("250 markers saved. Remove one to add another.", "已保存 250 个标记。请删除一个再添加。")}
        </p>
      )}
      {draft && (
        <MomentEditor
          draft={draft}
          update={setDraft}
          saving={saving}
          save={() => commit(draft)}
          close={() => {
            setDraft(undefined);
            setMessage("");
          }}
          existing={existing}
          fps={fps}
        />
      )}
      <section className="moments">
        <div className="line">
          <h3>
            {t("Key moments", "关键时刻")} <span>{moments.length}</span>
          </h3>
          <small>{t("Saved on this device", "保存在本机")}</small>
        </div>
        {!moments.length ? (
          <p className="note">
            {t(
              "Pause anywhere and select Mark moment to add a note or draw on the board.",
              "暂停后选择「标记时刻」，即可写下批注或在战术板上绘图。",
            )}
          </p>
        ) : (
          moments.map((m) => (
            <div className="moment-row" key={m.frame} aria-current={frame === m.frame}>
              <button className="jump" disabled={frozen} onClick={() => jump(m.frame)}>
                <time>{timecode(m.frame, fps)}</time>
                <b style={{ color: markerColors[m.kind] }}>{label(t, m.kind)}</b>
                <span>{m.text || t("Marker", "时间标记")}</span>
                {!!m.drawings.length && (
                  <small>
                    <Crosshair size={15} />
                    {m.drawings.length}
                  </small>
                )}
              </button>
              <button
                className="icon"
                disabled={frozen}
                onClick={() => edit(m.frame)}
                aria-label={t("Edit ", "编辑 ") + timecode(m.frame, fps)}
              >
                <Edit3 size={17} />
              </button>
              <button
                className="icon"
                disabled={frozen}
                onClick={() => setDeletion(m)}
                aria-label={t("Delete ", "删除 ") + timecode(m.frame, fps)}
              >
                <Trash2 size={17} />
              </button>
            </div>
          ))
        )}
      </section>
      {deletion && (
        <Modal heading={t("Delete this marker?", "删除这条标记？")} close={() => setDeletion(undefined)}>
          <p>
            {timecode(deletion.frame, fps)} · {label(t, deletion.kind)}
          </p>
          <p className="note">
            {t("The note and drawings at this frame will be removed.", "该帧的批注和绘图将一同删除。")}
          </p>
          <div className="actions">
            <button className="secondary" disabled={saving} onClick={() => setDeletion(undefined)}>
              {t("Keep", "保留")}
            </button>
            <button className="danger" disabled={saving} onClick={() => commit(deletion, true)}>
              {t("Delete marker", "删除标记")}
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
function momentLimitReached(moments: Moment[], current?: Moment) {
  return !current && moments.length >= 250;
}
