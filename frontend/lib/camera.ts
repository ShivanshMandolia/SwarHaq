"use client";

import { useEffect, useRef, useState } from "react";
import { captureCameraFrame } from "./camera-frame";

export function useCamera() {
  const video = useRef<HTMLVideoElement>(null);
  const current = useRef<MediaStream | null>(null);
  const operation = useRef<AbortController | null>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);

  function release() {
    operation.current?.abort();
    operation.current = null;
    current.current?.getTracks().forEach((track) => track.stop());
    current.current = null;
    if (video.current) video.current.srcObject = null;
  }

  function close() {
    release();
    setStream(null);
  }

  useEffect(() => release, []);

  async function open() {
    if (current.current?.active && operation.current) return operation.current.signal;
    close();
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera unavailable");
    const source = video.current;
    if (!source) return null;
    const request = new AbortController();
    operation.current = request;
    let media;
    try {
      media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
    } catch (error) {
      if (request.signal.aborted) return null;
      throw error;
    }
    if (request.signal.aborted) {
      media.getTracks().forEach((track) => track.stop());
      return null;
    }
    current.current = media;
    source.srcObject = media;
    setStream(media);
    return request.signal;
  }

  async function capture(): Promise<File | null> {
    const signal = await open();
    const source = video.current;
    if (!signal || !source) return null;
    const photo = await captureCameraFrame(source, signal);
    if (!photo && !signal.aborted) throw new Error("Camera frame unavailable");
    return photo;
  }

  return { open, close, capture, video, stream };
}
