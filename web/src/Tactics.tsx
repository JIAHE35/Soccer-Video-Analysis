import { useId, useRef, useState, type PointerEvent } from "react";
import { Circle, MoveUpRight, Undo2, Scan, Hash } from "lucide-react";
import { useText } from "./common";
import {
  boardWidth as w,
  boardHeight as h,
  locationOnBoard,
  type Dot,
  type Drawing,
  type Tool,
} from "./review";

function SymbolDot({ dot, pitch, ids }: { dot: Dot; pitch: boolean; ids: boolean }) {
  const [role, , , id] = dot;
  const [x, y] = locationOnBoard(dot, pitch);
  const ball = role === "detected" || role === "predicted";
  const color = ball
    ? "#ffdf63"
    : role.startsWith("team_a")
      ? "#ff6467"
      : role.startsWith("team_b")
        ? "#56d6ff"
        : role === "referee"
          ? "#f1c292"
          : "#aab7c3";
  return (
    <g transform={"translate(" + x + "," + y + ")"}>
      <title>
        {role.replaceAll("_", " ")} {id && "#" + id}
      </title>
      {role.includes("goalkeeper") && <circle r="14" fill="none" stroke={color} strokeWidth="2" />}
      <circle
        r={ball ? 7.5 : 10}
        fill={role === "predicted" ? "#123b36" : color}
        stroke={role === "predicted" ? color : ball ? "#574306" : "#f1f7ff"}
        strokeWidth={ball ? 2.5 : 2}
        strokeDasharray={role === "predicted" ? "4 3" : undefined}
      />
      {ids && id && (
        <text
          y={y < 29 ? 30 : -16}
          fill="white"
          stroke="#123a33"
          strokeWidth="4"
          textAnchor="middle"
          paintOrder="stroke"
          fontSize="17"
          fontWeight="650"
        >
          {id}
        </text>
      )}
    </g>
  );
}

function Mark({ drawing, arrowId }: { drawing: Drawing; arrowId: string }) {
  const x = drawing.x1 * w,
    y = drawing.y1 * h,
    endX = drawing.x2 * w,
    endY = drawing.y2 * h;
  return drawing.tool === "arrow" ? (
    <line
      x1={x}
      y1={y}
      x2={endX}
      y2={endY}
      stroke="#fff179"
      strokeWidth="5"
      strokeLinecap="round"
      markerEnd={"url(#" + arrowId + ")"}
    />
  ) : (
    <circle
      cx={x}
      cy={y}
      r={Math.hypot(x - endX, y - endY)}
      stroke="#fff179"
      strokeWidth="4.5"
      fill="#ffe55b"
      fillOpacity=".1"
    />
  );
}

type Props = {
  dots: Dot[];
  pitch: boolean;
  outside?: "detected" | "predicted";
  drawings: Drawing[];
  editing: boolean;
  update: (marks: Drawing[]) => void;
};
export function Tactics({ dots, pitch, outside, drawings, editing, update }: Props) {
  const t = useText();
  const [ids, setIds] = useState(false);
  const [tool, setTool] = useState<Tool>("arrow");
  const [preview, setPreview] = useState<Drawing>();
  const pointer = useRef<number | null>(null);
  const arrowId = useId();
  const canDraw = editing && drawings.length < 16;
  function point(e: PointerEvent<SVGSVGElement>) {
    const matrix = e.currentTarget.getScreenCTM()!;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(matrix.inverse());
    const bound = (v: number) => Math.min(1, Math.max(0, Number(v.toFixed(5))));
    return [bound(p.x / w), bound(p.y / h)];
  }
  function begin(e: PointerEvent<SVGSVGElement>) {
    if (!canDraw || pointer.current !== null || e.button !== 0) return;
    const [x, y] = point(e);
    e.currentTarget.setPointerCapture(e.pointerId);
    pointer.current = e.pointerId;
    setPreview({ tool, x1: x, y1: y, x2: x, y2: y });
  }
  function move(e: PointerEvent<SVGSVGElement>, end = false) {
    if (!preview || e.pointerId !== pointer.current) return;
    const [x2, y2] = point(e);
    const next = { ...preview, x2, y2 };
    if (!end) {
      setPreview(next);
      return;
    }
    pointer.current = null;
    setPreview(undefined);
    if (canDraw && Math.hypot((x2 - next.x1) * w, (y2 - next.y1) * h) > 7) update([...drawings, next]);
  }
  const ball = dots.find(([role]) => role === "predicted" || role === "detected");
  const heading = pitch ? t("Penalty area", "禁区战术板") : t("Camera view", "画面站位");
  return (
    <section className="tactics">
      <div className="media-heading">
        <strong>
          <Scan size={17} />
          {heading}
        </strong>
        <div className="tools">
          {editing && (
            <>
              <button
                aria-pressed={tool === "arrow"}
                aria-label={t("Draw arrow", "画箭头")}
                title={t("Draw arrow", "画箭头")}
                onClick={() => setTool("arrow")}
              >
                <MoveUpRight />
              </button>
              <button
                aria-pressed={tool === "ring"}
                aria-label={t("Draw circle", "画圈")}
                title={t("Draw circle", "画圈")}
                onClick={() => setTool("ring")}
              >
                <Circle />
              </button>
              <button
                aria-label={t("Undo drawing", "撤销绘图")}
                title={t("Undo drawing", "撤销绘图")}
                disabled={!drawings.length}
                onClick={() => update(drawings.slice(0, -1))}
              >
                <Undo2 />
              </button>
            </>
          )}
          <button
            aria-label={t("Show track IDs", "显示追踪编号")}
            aria-pressed={ids}
            title={t("Show track IDs", "显示追踪编号")}
            onClick={() => setIds(!ids)}
          >
            <Hash />
          </button>
        </div>
      </div>
      <div className={"tactical-canvas" + (pitch ? " projected" : "")}>
        <svg
          viewBox="0 0 600 336"
          aria-label={heading}
          role="img"
          className={canDraw ? "draw-on" : ""}
          onPointerDown={begin}
          onPointerMove={move}
          onPointerUp={(e) => move(e, true)}
          onLostPointerCapture={() => {
            pointer.current = null;
            setPreview(undefined);
          }}
        >
          <defs>
            <marker
              id={arrowId}
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="5"
              markerHeight="5"
              orient="auto"
            >
              <path d="M0 0L10 5L0 10L2.5 5Z" fill="#fff179" />
            </marker>
          </defs>
          {pitch ? (
            <g stroke="#cbe9d9" strokeOpacity=".8" strokeWidth="2" fill="none">
              <path d="M0 36 H600 M17.76 36 V267 H582.24 V36 M171.76 36 V113 H428.24 V36 M248.76 36 V10 H351.24 V36 M197.62 267 A128.1 128.1 0 0 0 402.38 267" />
              <circle cx="300" cy="190" r="3" fill="#cbe9d9" />
            </g>
          ) : (
            <g stroke="#b5d9ef" strokeWidth="1" strokeOpacity=".17">
              {Array.from({ length: 11 }, (_, i) => (
                <path key={i} d={"M" + (i + 1) * 50 + " 0v336"} />
              ))}
              {Array.from({ length: 6 }, (_, i) => (
                <path key={i} d={"M0 " + (i + 1) * 48 + "h600"} />
              ))}
            </g>
          )}
          {dots.map((p, i) => (
            <SymbolDot key={i} dot={p} pitch={pitch} ids={ids} />
          ))}
          {drawings.map((d, i) => (
            <Mark key={i} drawing={d} arrowId={arrowId} />
          ))}
          {preview && <Mark drawing={preview} arrowId={arrowId} />}
        </svg>
      </div>
      {editing ? (
        <div className="board-key">
          {canDraw
            ? t("Drag on the board to draw", "在战术板上拖动绘图")
            : t("Drawing limit reached", "已达绘图上限")}{" "}
          · {drawings.length}/16
        </div>
      ) : (
        <div className="board-key">
          <span>
            <i style={{ background: "#ed4f57" }} />A
          </span>
          <span>
            <i style={{ background: "#28b1db" }} />B
          </span>
          <span>
            <i className={ball?.[0] || "absent"} />
            {ball
              ? ball[0] === "predicted"
                ? t("Ball estimate", "足球预测")
                : t("Ball", "足球")
              : outside === "detected"
                ? t("Ball detected outside box", "足球检出 · 禁区外")
                : outside === "predicted"
                  ? t("Ball estimate outside box", "足球预测 · 禁区外")
                  : pitch
                    ? t("No mapped ball", "无有效足球投影")
                    : t("No ball", "无足球检测")}
          </span>
        </div>
      )}
    </section>
  );
}
