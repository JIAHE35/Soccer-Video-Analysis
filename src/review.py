"""Frame-aligned observations and local, revisioned coaching notes for V0.9."""

import csv
from pathlib import Path
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Drawing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tool: Literal["arrow", "ring"]
    x1: Unit
    y1: Unit
    x2: Unit
    y2: Unit


class Moment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    frame: int = Field(ge=0)
    kind: Literal["general", "attack", "defense", "setPiece"]
    text: str = Field(max_length=600)
    drawings: list[Drawing] = Field(max_length=16)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)
    moments: list[Moment] = Field(max_length=250)


def read_review(path: Path) -> Review:
    if not path.is_file():
        return Review(revision=0, moments=[])
    return Review.model_validate_json(path.read_bytes())


def save_review(path: Path, draft: Review, frame_count: int) -> Review:
    """Called under the library lock, including the revision check and atomic rename."""
    if read_review(path).revision != draft.revision:
        raise HTTPException(409, "conflict")
    frames = {m.frame for m in draft.moments}
    if len(frames) != len(draft.moments) or any(f >= frame_count for f in frames):
        raise HTTPException(422, "frames")
    saved = Review(revision=draft.revision + 1, moments=sorted(draft.moments, key=lambda m: m.frame))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    try:
        temp.write_text(saved.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return saved


def timeline(source: Path, report: dict) -> list:
    """A frame contains [role, x, y, temporary ID] observations, with no interpolation.

    Camera coordinates are normalized to the input frame. Calibrated coordinates
    retain V0.7 nominal meters. Missing and out-of-region observations stay absent.
    """
    pitch = report["space"] == "pitch"
    frames = [[] for _ in range(report["frames"])]
    with source.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if pitch and row["homography_valid"] != "true":
                continue
            role = row["ball_state"] if row["role"] == "ball" else row["role"]
            if pitch:
                x, y = float(row["pitch_x"]), float(row["pitch_y"])
            else:
                x = (float(row["x1"]) + float(row["x2"])) / (2 * report["width"])
                y = float(row["y2"]) / report["height"]
                if row["role"] == "ball":
                    y = (float(row["y1"]) + float(row["y2"])) / (2 * report["height"])
                x, y = (round(max(0.0, min(1.0, v)), 5) for v in (x, y))
            frame = int(row["frame"])
            if not 0 <= frame < len(frames):
                raise ValueError("Invalid frame in observation file")
            frames[frame].append([role, x, y, row["track_id"]])
    return frames
