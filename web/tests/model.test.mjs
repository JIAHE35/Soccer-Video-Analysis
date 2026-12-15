import test from "node:test";
import assert from "node:assert/strict";
import { active, validate, maxBytes, fileURL } from "../src/model.ts";

test("clip selection uses the same byte ceiling and formats as the server", () => {
  for (const name of ["a.MP4", "test.Mov", "a.webm", "Match ⚽.MP4"])
    assert.equal(validate({ name, size: maxBytes }), "");
  assert.equal(validate({ name: "a.mp4", size: 0 }), "invalid");
  assert.equal(validate({ name: "a.mp4", size: maxBytes + 1 }), "size");
  assert.equal(validate({ name: "a.mp4.exe", size: 100 }), "format");
  assert.equal(validate({ name: "x".repeat(197) + ".mov", size: 100 }), "format");
});
test("keep polling until the pipeline reaches a terminal state", () => {
  for (const status of ["uploading", "tracking", "mapping", "encoding", "stopping"])
    assert.ok(active({ status }));
  for (const status of ["complete", "failed"]) assert.equal(active({ status }), false);
  assert.equal(fileURL("sample", "report.json"), "/api/jobs/sample/report.json");
});
