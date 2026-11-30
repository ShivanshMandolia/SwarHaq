import assert from "node:assert/strict";
import { test } from "node:test";
import { captureCameraFrame } from "../lib/camera-frame.ts";

function cameraFixture(t) {
  const video = Object.assign(new EventTarget(), {
    readyState: 1,
    videoWidth: 640,
    videoHeight: 480,
  });
  const drawImage = t.mock.fn();
  const canvas = {
    getContext: () => ({ drawImage }),
    toBlob: (finish, type) => finish(new Blob(["frame"], { type })),
  };
  const previousDocument = globalThis.document;
  globalThis.document = { createElement: () => canvas };
  t.after(() => { globalThis.document = previousDocument; });
  return { video, canvas, drawImage };
}

test("capture waits for the first drawable frame and creates exactly one JPEG", async (t) => {
  const { video, drawImage } = cameraFixture(t);
  const capture = captureCameraFrame(video, new AbortController().signal);
  video.dispatchEvent(new Event("resize"));
  assert.equal(drawImage.mock.callCount(), 0);

  video.readyState = 2;
  video.dispatchEvent(new Event("loadeddata"));
  video.dispatchEvent(new Event("playing"));
  const photo = await capture;
  assert.equal(photo.name, "handover.jpg");
  assert.equal(photo.type, "image/jpeg");
  assert.deepEqual(drawImage.mock.calls.map((call) => call.arguments), [[video, 0, 0, 640, 480]]);
});

test("closing the camera drops a pending capture, even if the frame or JPEG arrives late", async (t) => {
  const { video, canvas, drawImage } = cameraFixture(t);
  const waiting = new AbortController();
  const cancelled = captureCameraFrame(video, waiting.signal);
  waiting.abort();
  video.readyState = 2;
  video.dispatchEvent(new Event("loadeddata"));
  assert.equal(await cancelled, null);
  assert.equal(drawImage.mock.callCount(), 0);

  let encode;
  canvas.toBlob = (finish) => { encode = finish; };
  const encoding = new AbortController();
  const capture = captureCameraFrame(video, encoding.signal);
  await Promise.resolve();
  encoding.abort();
  encode(new Blob(["frame"], { type: "image/jpeg" }));
  assert.equal(await capture, null);
});
