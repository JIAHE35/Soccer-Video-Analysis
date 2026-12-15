import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Github, Globe, X } from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { describe, Lang, Modal, title, useText } from "./common";
import { active, request, sendClip, type Job, type Kit } from "./model";
import { Library, Progress, Setup, UploadBox } from "./Library";
import { Report } from "./Report";
import { Comparison } from "./Comparison";

function useJobs() {
  const [jobs, setJobs] = useState<Job[]>();
  const [offline, setOffline] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      let delay = 2500;
      try {
        const list = await request<Job[]>("/api/jobs", { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJobs(list);
        setOffline(false);
        delay = list.some(active) ? 700 : 6000;
      } catch {
        if (controller.signal.aborted) return;
        setOffline(true);
      }
      timer = window.setTimeout(poll, delay);
    }
    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [revision]);
  return { jobs, offline, refresh: () => setRevision((v) => v + 1) };
}

function Workspace() {
  const t = useText();
  const { jobs, offline, refresh } = useJobs();
  const [route, setRoute] = useState(location.hash.slice(1));
  const [editing, setEditing] = useState(false);
  const [file, setFile] = useState<File>();
  const [upload, setUpload] = useState<number>();
  const [focus, setFocus] = useState<string>();
  const [deleting, setDeleting] = useState<Job>();
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const selected = jobs?.find((j) => j.id === route);
  const current = jobs?.find((j) => j.id === focus);
  useEffect(() => {
    const change = () => {
      if (
        editing &&
        !window.confirm(t("Leave and discard this unsaved marker?", "离开并放弃尚未保存的标记？"))
      ) {
        history.replaceState(null, "", "#" + route);
        return;
      }
      setRoute(location.hash.slice(1));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, [editing, route, t]);
  useEffect(() => {
    if (current && !active(current)) {
      setFocus(undefined);
      if (current.status === "complete") location.hash = current.id;
      else setError(current.error || "failed");
    }
  }, [current]);
  async function start(a: Kit, b: Kit) {
    if (!file || controller.current) return;
    const task = new AbortController();
    controller.current = task;
    setError("");
    setUpload(0);
    setFile(undefined);
    try {
      const id = await sendClip(file, a, b, task.signal, setUpload);
      setFocus(id);
    } catch (e) {
      if (!task.signal.aborted) setError((e as Error).message);
    } finally {
      controller.current = null;
      setUpload(undefined);
      refresh();
    }
  }
  async function remove(job: Job) {
    setDeleting(undefined);
    setFocus(undefined);
    try {
      await request("/api/jobs/" + job.id, { method: "DELETE" });
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  function open(job: Job) {
    if (job.status === "complete") location.hash = job.id;
    else if (active(job)) setFocus(job.id);
    else setError(job.error || "failed");
  }
  return (
    <main>
      {offline && <p role="alert">{describe(t, "offline")}</p>}
      {error && (
        <div role="alert" className="line">
          {describe(t, error)}
          <button aria-label={t("Dismiss", "关闭")} className="icon" onClick={() => setError("")}>
            <X />
          </button>
        </div>
      )}
      {["comparison", "upgrade", "upgrade-original"].includes(route) ? (
        <Comparison key={route} mode={route} />
      ) : route ? (
        selected?.status === "complete" ? (
          <Report key={selected.id} job={selected} onEditing={setEditing} />
        ) : (
          jobs && (
            <a className="back" href="#">
              {t("Report unavailable. Return to library", "报告不可用，返回分析记录")}
            </a>
          )
        )
      ) : (
        <>
          <UploadBox
            onSelect={(file) => {
              setError("");
              setFile(file);
            }}
          />
          {jobs && <Library jobs={jobs} open={open} remove={setDeleting} />}
        </>
      )}
      {file && <Setup file={file} start={start} close={() => setFile(undefined)} />}
      {upload !== undefined && (
        <Progress
          job={{ id: "", name: "", progress: upload, status: "uploading" }}
          close={() => controller.current?.abort()}
          cancel={() => controller.current?.abort()}
        />
      )}
      {current && active(current) && (
        <Progress job={current} close={() => setFocus(undefined)} cancel={() => remove(current)} />
      )}
      {deleting && (
        <Modal heading={t("Delete analysis?", "删除这份分析？")} close={() => setDeleting(undefined)}>
          <p>
            <bdi>{title(deleting, t)}</bdi>
          </p>
          <p className="note">
            {t(
              "The replay, coach’s notes, drawings and analysis files will be removed permanently.",
              "本地回放、教练批注、绘图和全部分析文件将永久删除。",
            )}
          </p>
          <div className="actions">
            <button className="secondary" onClick={() => setDeleting(undefined)}>
              {t("Keep", "保留")}
            </button>
            <button className="danger" onClick={() => remove(deleting)}>
              {t("Delete", "删除")}
            </button>
          </div>
        </Modal>
      )}
    </main>
  );
}

function App() {
  const [zh, setZh] = useState(() => localStorage.getItem("pitch-lang") === "zh");
  useEffect(() => {
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = "PitchInsight · " + (zh ? "视频分析" : "Video analysis");
    localStorage.setItem("pitch-lang", zh ? "zh" : "en");
  }, [zh]);
  return (
    <Lang.Provider value={(en, cn) => (zh ? cn : en)}>
      <header>
        <nav>
          <a className="wordmark" href="#">
            <img width="32" height="32" alt="" src="/scan.svg" />
            PitchInsight
          </a>
          <div className="links">
            <button
              aria-label={zh ? "Switch to English" : "切换到中文"}
              onClick={() => setZh((v) => !v)}
            >
              <Globe />
              <span>{zh ? "中文 / EN" : "EN / 中文"}</span>
              <b>{zh ? "EN" : "中文"}</b>
            </button>
            <a
              href="https://github.com/JIAHE35/Soccer-Video-Analysis"
              target="_blank"
              rel="noreferrer"
              aria-label="GitHub"
            >
              <Github />
              <span>GitHub</span>
            </a>
          </div>
        </nav>
      </header>
      <Workspace />
    </Lang.Provider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
