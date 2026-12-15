import test from "node:test";
import assert from "node:assert/strict";
import {
  atTime,
  seekTime,
  clampFrame,
  timecode,
  changeMoment,
  crossedMarker,
  drawReplayFrame,
  locationOnBoard,
  pitchOverlay,
} from "../src/review.ts";

test("paint follows interpolated corners only inside the calibrated interval", () => {
  const keys = [2, 6].map((frame) => ({
    frame,
    projected_roi: [
      [frame, 0],
      [frame + 165, 0],
      [frame + 165, 403.2],
      [frame, 403.2],
    ],
  }));
  assert.deepEqual(pitchOverlay([], 0), []);
  assert.deepEqual(pitchOverlay(keys, 1), []);
  assert.deepEqual(pitchOverlay(keys, 7), []);
  const [box, goal, arc] = pitchOverlay(keys, 4);
  assert.equal(box, "4,0 169,0 169,403.2 4,403.2 4,0");
  const lines = goal.split(" ").map((p) => p.split(",").map(Number).map(Math.round));
  assert.deepEqual(lines, [
    [169, 110],
    [114, 110],
    [114, 293],
    [169, 293],
  ]);
  assert.equal(arc.split(" ").length, 41);
  assert.ok(arc.split(" ")[20].split(",").map(Number)[0] < 4);
});

test("overlay honors perspective and rejects singular projections", () => {
  const project = (x, y) => [x / (1 + y), y / (1 + y)];
  const roi = [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ].map(([x, y]) => project(x, y));
  const [, goal] = pitchOverlay([{ frame: 0, projected_roi: roi }], 0);
  const actual = goal.split(" ")[1].split(",").map(Number);
  const expected = project(2 / 3, 11 / 40.32);
  assert.ok(Math.hypot(actual[0] - expected[0], actual[1] - expected[1]) < 1e-9);
  assert.deepEqual(pitchOverlay([{ frame: 0, projected_roi: Array(4).fill([0, 0]) }], 0), []);
});

test("replay keeps the last good picture until a decoded frame is available", () => {
  const draws = [];
  const video = {
    videoWidth: 1800,
    videoHeight: 588,
    readyState: 4,
    paused: true,
    currentTime: 0,
    duration: 11.9,
  };
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({ drawImage: (...args) => draws.push(args) }),
  };
  drawReplayFrame(video, canvas);
  assert.deepEqual(draws, [[video, 0, 0, 1800, 588]]);
  for (const state of [
    { readyState: 1 },
    { seeking: true },
    { ended: true, currentTime: 11.9 },
    { videoHeight: 0 },
  ]) {
    drawReplayFrame({ ...video, videoWidth: 1280, ...state }, canvas);
  }
  assert.equal(draws.length, 1);
  assert.deepEqual([canvas.width, canvas.height], [1800, 588]);
  drawReplayFrame({ ...video, videoWidth: 1280, videoHeight: 720, paused: false }, canvas);
  assert.equal(draws.length, 2);
  assert.deepEqual([canvas.width, canvas.height], [1280, 720]);
  const finalFrame = { ...video, ended: true, currentTime: seekTime(356, 30) };
  drawReplayFrame(finalFrame, canvas);
  assert.equal(draws.at(-1)[0], finalFrame);
  drawReplayFrame(video, { getContext: () => null });
});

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
