import test from "node:test";
import assert from "node:assert/strict";
import {
  atTime,
  seekTime,
  clampFrame,
  timecode,
  changeMoment,
  crossedMarker,
  locationOnBoard,
} from "../src/review.ts";

test("every seek lands in its frame, including the last frame of a three-minute upload", () => {
  const count = 5400;
  for (let f = 0; f < count; f++) {
    assert.equal(atTime(seekTime(f, 30), 30, count), f);
    assert.equal(atTime(Number((f / 30).toFixed(6)), 30, count), f);
  }
  assert.equal(clampFrame(-1, count), 0);
  assert.equal(atTime(180, 30, count), 5399);
  assert.equal(timecode(136, 30), "00:04.533");
  assert.equal(timecode(1801, 30), "01:00.033");
});

test("the two boards map the camera center and penalty spot independently", () => {
  assert.deepEqual(locationOnBoard(["team_b", 0.5, 0.5, "4"], false), [300, 168]);
  assert.deepEqual(locationOnBoard(["detected", 94, 34, ""], true), [300, 190]);
  assert.deepEqual(locationOnBoard(["predicted", 105, 34, ""], true), [300, 36]);
});

const mark = (frame) => ({ frame, text: "", kind: "general", drawings: [] });

test("update at one frame, sort by time and send only writable fields", () => {
  const source = {
    revision: 3,
    moments: [mark(37)],
    clip: "demo.mp4",
    fps: 30,
    frames: 40,
    space: "image",
  };
  const added = changeMoment(source, mark(2), false);
  assert.deepEqual(added, { revision: 3, moments: [mark(2), mark(37)] });
  const updated = { ...mark(2), text: "Track back", kind: "defense" };
  const edited = changeMoment(added, updated, false);
  assert.deepEqual(edited.moments, [updated, mark(37)]);
  assert.deepEqual(changeMoment(edited, updated, true).moments, source.moments);
  assert.equal(added.moments[0].text, "");
});

test("fast playback pauses at the first crossed marker and resumes past it", () => {
  const marks = [mark(4), mark(5), mark(20)];
  assert.equal(crossedMarker(marks, 1, 8).frame, 4);
  assert.equal(crossedMarker(marks, 4, 5).frame, 5);
  assert.equal(crossedMarker(marks, 5, 19), undefined);
  assert.equal(crossedMarker(marks, 21, 0), undefined);
});
