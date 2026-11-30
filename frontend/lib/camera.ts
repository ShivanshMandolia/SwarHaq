"use client";

import { useEffect, useRef, useState } from "react";

export function useCamera() {
  const video = useRef<HTMLVideoElement>(null);
  const current = useRef<MediaStream | null>(null);
  const generation = useRef(0);
  const [stream, setStream] = useState<MediaStream | null>(null);

  function release() {
    generation.current++;
    current.current?.getTracks().forEach((track) => track.stop());
    current.current = null;
  }

  function close() {
    release();
    setStream(null);
  }

  useEffect(() => release, []);

  useEffect(() => {
    if (video.current) video.current.srcObject = stream;
  }, [stream]);

  async function open() {
    if (current.current) return true;
    const request = ++generation.current;
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera unavailable");
    let media;
    try {
      media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
    } catch (error) {
      if (request !== generation.current) return false;
      throw error;
    }
    if (request !== generation.current) {
      media.getTracks().forEach((track) => track.stop());
      return false;
    }
    current.current = media;
    setStream(media);
    return true;
  }

  async function capture(): Promise<File | null> {
    const source = video.current;
    if (!source || !source.videoWidth || !source.videoHeight) return null;
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 2400 / Math.max(source.videoWidth, source.videoHeight));
    canvas.width = Math.max(1, Math.round(source.videoWidth * scale));
    canvas.height = Math.max(1, Math.round(source.videoHeight * scale));
    const draw = canvas.getContext("2d");
    if (!draw) return null;
    draw.drawImage(source, 0, 0, canvas.width, canvas.height);
    const image = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    return image ? new File([image], "handover.jpg", { type: "image/jpeg" }) : null;
  }

  return { open, close, capture, video, stream };
}
