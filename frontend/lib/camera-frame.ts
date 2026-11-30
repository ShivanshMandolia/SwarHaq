function waitForFrame(source: HTMLVideoElement, signal: AbortSignal): Promise<boolean> {
  // HAVE_CURRENT_DATA means that the first frame can be drawn, not just that
  // the video's dimensions are known.
  const hasFrame = () => source.readyState >= 2 && source.videoWidth > 0 && source.videoHeight > 0;
  if (signal.aborted || source.error) return Promise.resolve(false);
  if (hasFrame()) return Promise.resolve(true);

  return new Promise((resolve) => {
    const events = ["loadeddata", "canplay", "playing", "resize"];
    function finish(ready: boolean) {
      clearTimeout(timeout);
      events.forEach((event) => source.removeEventListener(event, check));
      source.removeEventListener("error", failed);
      signal.removeEventListener("abort", failed);
      resolve(ready);
    }
    function check() {
      if (hasFrame()) finish(true);
    }
    const failed = () => finish(false);
    const timeout = setTimeout(failed, 8000);
    events.forEach((event) => source.addEventListener(event, check));
    source.addEventListener("error", failed);
    signal.addEventListener("abort", failed, { once: true });
  });
}

export async function captureCameraFrame(source: HTMLVideoElement, signal: AbortSignal): Promise<File | null> {
  if (!(await waitForFrame(source, signal)) || signal.aborted) return null;
  const canvas = document.createElement("canvas");
  const scale = Math.min(1, 2400 / Math.max(source.videoWidth, source.videoHeight));
  canvas.width = Math.max(1, Math.round(source.videoWidth * scale));
  canvas.height = Math.max(1, Math.round(source.videoHeight * scale));
  const draw = canvas.getContext("2d");
  if (!draw) return null;
  draw.drawImage(source, 0, 0, canvas.width, canvas.height);
  const image = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
  return image && !signal.aborted ? new File([image], "handover.jpg", { type: "image/jpeg" }) : null;
}
