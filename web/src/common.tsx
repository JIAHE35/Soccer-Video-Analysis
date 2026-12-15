import { createContext, useContext, useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { sample, type Job, type Kit } from "./model";

export type Translate = (en: string, zh: string) => string;
export const Lang = createContext<Translate>((en) => en);
export const useText = () => useContext(Lang);
export const colors: Record<Kit, string> = {
  red: "#cc2132",
  white: "#fff",
  blue: "#2260cf",
  yellow: "#ffcd31",
};
export function kitName(t: Translate, key: Kit) {
  return {
    red: t("Red", "红色"),
    white: t("White", "白色"),
    blue: t("Blue", "蓝色"),
    yellow: t("Yellow", "黄色"),
  }[key];
}
export const title = (job: Job, t: Translate) =>
  job.id === sample
    ? t("Bundesliga · Right-wing cutback", "德甲 · 右路倒三角回传")
    : job.id === "original"
      ? t("Penalty area · Free kick", "原片 · 禁区任意球")
      : job.id === "archive"
        ? t("Original penalty area review", "原版禁区复盘")
        : job.name;
export function describe(t: Translate, key?: string) {
  const messages: Record<string, string> = {
    uploading: t("Uploading video", "正在上传视频"),
    preparing: t("Checking and converting video", "正在检查并转换视频"),
    calibrating: t("Finding the penalty area", "正在识别禁区标线"),
    searching: t("Checking close-up crops for missed balls", "正在放大检查漏检区间"),
    tracking: t("Tracking players and ball", "正在追踪球员和足球"),
    encoding: t("Encoding replay", "正在生成回放"),
    mapping: t("Mapping the penalty area", "正在映射禁区坐标"),
    heatmaps: t("Rendering trajectories and heatmaps", "正在绘制轨迹和热力图"),
    finishing: t("Saving report", "正在保存报告"),
    stopping: t("Stopping after the current step…", "当前步骤结束后停止…"),
    invalid: t("No playable video found. Try a different clip.", "未找到有效视频，请尝试其他片段。"),
    format: t(
      "Use an MP4, MOV or WebM file with a shorter name (up to 200 characters).",
      "请选择文件名不超过 200 字符的 MP4、MOV 或 WebM 视频。",
    ),
    size: t("Select a file up to 250 MB.", "请选择不超过 250 MB 的文件。"),
    dimensions: t("Choose a video between 32 × 32 and 4K.", "请选择尺寸在 32 × 32 至 4K 之间的视频。"),
    duration: t("Trim the clip to 3 minutes or less.", "请将视频裁剪至 3 分钟以内。"),
    decode: t(
      "Video decoding failed. Re-export the clip as H.264 MP4.",
      "解码失败，请重新导出 H.264 MP4 视频。",
    ),
    encode: t(
      "Replay encoding failed. Check FFmpeg and disk space.",
      "回放编码失败，请检查 FFmpeg 和磁盘空间。",
    ),
    kits: t("Choose different kit colors.", "请为两队选择不同颜色。"),
    busy: t(
      "An analysis is running. Wait for it to finish or cancel it first.",
      "已有任务运行中，请等待完成或先取消该任务。",
    ),
    missing: t("That report is no longer available.", "这份报告已不存在。"),
    dependencies: t(
      "Check FFmpeg, ffprobe and the local model weights.",
      "请检查 FFmpeg、ffprobe 和本地模型权重。",
    ),
    offline: t(
      "Cannot reach the local analysis service. Retrying…",
      "暂时无法连接本地分析服务，正在重试…",
    ),
    incomplete: t(
      "Some frames could not be processed. Try re-exporting your clip.",
      "部分帧无法处理，请尝试重新导出视频。",
    ),
  };
  return (
    messages[key || ""] ||
    t("Analysis failed. Check the server log and try again.", "分析失败，请检查服务日志后重试。")
  );
}
export function Meta({ job }: { job: Job }) {
  const t = useText();
  if (!job.fps || !job.frames) return null;
  return (
    <div className="meta">
      <span>
        {Number((job.frames / job.fps).toFixed(2))} {t("s", "秒")}
      </span>
      <span>
        {job.frames.toLocaleString()} {t("frames", "帧")}
      </span>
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
  const t = useText();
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
        <button className="icon" aria-label={t("Close", "关闭")} onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
