"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import type { Batch } from "@/lib/api";
import { useCamera } from "@/lib/camera";
import type { Condition, PhotoStage } from "@/lib/client-actions";
import type { Guidance } from "@/lib/guidance";
import type { Workflow } from "@/lib/workflow";
import { Button } from "./ui/button";

export const conditions = { stain: "Stain", tear: "Tear", defect: "Defect", other: "Other" } as const;
const conditionsHi = { stain: "दाग", tear: "फटा", defect: "खराबी", other: "अन्य" } as const;
const MAX_PHOTOS = 20;

function photoData(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
    reader.readAsDataURL(file);
  });
}

export function EvidenceCapture({ batch, workflow }: { batch: Batch; workflow: Workflow }) {
  const [step, setStep] = useState<{ stage: PhotoStage | "done"; token: string }>(() => ({ stage: "count", token: crypto.randomUUID() }));
  const [count, setCount] = useState("1");
  const [total, setTotal] = useState(0);
  const [saved, setSaved] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [label, setLabel] = useState("");
  const [piece, setPiece] = useState<number | null>(null);
  const [condition, setCondition] = useState<Condition | "">("");
  const [notes, setNotes] = useState("");
  const [captureTime, setCaptureTime] = useState("");
  const camera = useCamera();
  const handled = useRef(0);
  const mounted = useRef(false);
  const working = useRef(false);
  const base = `/batches/${batch.id}/evidence`;
  const disabled = workflow.busy || workflow.clientBusy || !workflow.thread;
  const hi = workflow.speech.language === "hi";
  const tr = (en: string, hindi: string) => hi ? hindi : en;

  useEffect(() => {
    mounted.current = true;
    workflow.setPhotoStep({ stage: "count", token: step.token });
    return () => {
      mounted.current = false;
      workflow.setPhotoStep(null);
    };
  }, []);

  useEffect(() => {
    if (!file) { setPreview(""); return; }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function say(en: string, hindi: string, error = false) {
    workflow.speech.allowNext();
    workflow.speech.announce({ text: { en, hi: hindi } }, error);
  }

  function go(stage: typeof step.stage) {
    const token = crypto.randomUUID();
    setStep({ stage, token });
    workflow.setPhotoStep(stage === "done" ? null : { stage, token });
    return token;
  }

  function chooseCount(value: number) {
    if (!Number.isInteger(value) || value < 1 || value > MAX_PHOTOS) {
      say("Choose between 1 and 20 photos.", "एक से बीस तक फ़ोटो की संख्या चुनें।", true);
      return;
    }
    setTotal(value);
    workflow.startPhotoSet(batch.id);
    setSaved(0);
    go("source");
    say(`Let's add photo 1 of ${value}. Take a photo or choose an image file.`,
      `${value} में से पहली फ़ोटो जोड़ें। फ़ोटो लें या कोई तस्वीर चुनें।`);
  }

  function assignFile(photo: File) {
    if (photo.size > 5 * 1024 * 1024) {
      say("Choose a photo of up to 5 MB.", "5 एमबी तक की फ़ोटो चुनें।", true);
      return;
    }
    if (!total || step.stage === "done") { setSaved(0); setTotal(1); workflow.startPhotoSet(batch.id); }
    camera.close();
    setFile(photo);
    setLabel("");
    setPiece(null);
    setCondition("");
    setNotes("");
    setCaptureTime("");
    go("label");
    say("What is the piece number? You can also skip the label.", "पीस नंबर क्या है? चाहें तो लेबल छोड़ दें।");
  }

  function chooseImage(event: ChangeEvent<HTMLInputElement>) {
    const photo = event.target.files?.[0];
    event.target.value = "";
    if (photo) assignFile(photo);
  }

  function assignPiece(value: number | null) {
    if (value !== null && (!Number.isInteger(value) || value < 1 || value > batch.quantity)) {
      say(`Choose a piece number from 1 to ${batch.quantity}, or skip the label.`,
        `1 से ${batch.quantity} तक पीस नंबर चुनें, या लेबल छोड़ दें।`, true);
      return;
    }
    setPiece(value);
    setLabel(value === null ? "" : String(value));
    go("condition");
    say("What do you see? Choose stain, tear, defect or other.", "क्या दिख रहा है? दाग, फटा, खराबी या अन्य में से चुनें।");
  }

  function reviewGuidance(value: Condition): Guidance {
    const tag = piece === null ? null : `${batch.id}/${String(piece).padStart(2, "0")}`;
    return {
      text: { en: "Review the photo, then save it privately.", hi: "फ़ोटो जाँचें, फिर निजी रूप से सहेजें।" },
      details: {
        en: `${tag ?? "Unlabelled photo"}. Condition: ${conditions[value]}. ${notes}${captureTime ? ` Recorded capture time: ${captureTime}.` : ""}`,
        hi: `${tag ?? "बिना लेबल की फ़ोटो"}। हालत: ${conditionsHi[value]}। ${notes}${captureTime ? ` फ़ोटो लेने का समय: ${captureTime}।` : ""}`,
      },
    };
  }

  function reviewPhoto(value: Condition) {
    setCondition(value);
    go("review");
    workflow.speech.allowNext();
    workflow.announcePhotoReview(reviewGuidance(value));
  }

  async function runCamera(capture: boolean) {
    if (working.current) return;
    if (capture && file) {
      say("Save this photo or choose Retake before taking another.", "अगली फ़ोटो से पहले इसे सहेजें या फिर से लें चुनें।");
      return;
    }
    working.current = true;
    workflow.updateClientBusy(true);
    try {
      if (capture) {
        const image = await camera.capture();
        if (image && mounted.current) assignFile(image);
      } else if (await camera.open() && mounted.current) {
        say("Camera is ready. Take a photo when the preview is visible.", "कैमरा तैयार है। तस्वीर दिखे तो फ़ोटो लें।");
      }
    } catch {
      if (mounted.current) say("The camera could not take a photo. Check permission or choose an image file.",
        "कैमरा फ़ोटो नहीं ले सका। अनुमति जाँचें या कोई तस्वीर चुनें।", true);
    } finally {
      working.current = false;
      workflow.updateClientBusy(false);
    }
  }

  function retake() {
    setFile(null);
    camera.close();
    go(total ? "source" : "count");
    say("Take a photo or choose an image file.", "फ़ोटो लें या कोई तस्वीर चुनें।");
  }

  function finish() {
    setFile(null);
    camera.close();
    go("done");
    say(saved === 1 ? "One photo was saved privately." : `${saved} photos were saved privately.`,
      `${saved} फ़ोटो निजी रूप से सहेजी गईं।`);
  }

  async function savePhoto(value: Condition, selectedPiece = piece, selectedNotes = notes) {
    if (working.current) return;
    if (!file) {
      say("Take a photo or choose an image file first.", "पहले फ़ोटो लें या कोई तस्वीर चुनें।", true);
      return;
    }
    working.current = true;
    workflow.updateClientBusy(true);
    try {
      const result = await workflow.saveEvidence(base, {
        expected_version: batch.version,
        image_base64: await photoData(file),
        piece: selectedPiece,
        condition: value,
        notes: selectedNotes,
        captured_at: captureTime ? new Date(captureTime).toISOString() : null,
      });
      if (!result?.evidence || !mounted.current) return;
      const next = saved + 1;
      setSaved(next);
      setFile(null);
      if (next < total) {
        go("source");
        say(`Photo ${next} saved privately. Take or upload photo ${next + 1} of ${total}.`,
          `फ़ोटो ${next} निजी रूप से सहेजी गई। अब ${total} में से फ़ोटो ${next + 1} लें या अपलोड करें।`);
      } else {
        go("done");
        say(next === 1 ? "Photo saved privately." : `All ${next} photos were saved privately.`,
          `सभी ${next} फ़ोटो निजी रूप से सहेजी गईं।`);
      }
    } catch (error) {
      if (mounted.current) workflow.reportError(error);
    } finally {
      working.current = false;
      workflow.updateClientBusy(false);
    }
  }

  useEffect(() => {
    const request = workflow.clientAction;
    if (disabled || !request || request.id <= handled.current) return;
    const action = request.action;
    if (action.type === "whatsapp_prepare" || action.type === "language" || action.type === "read_details" || action.type === "replay") return;
    handled.current = request.id;
    workflow.consumeClientAction(request.id);
    if ("batch_id" in action && action.batch_id !== batch.id) return;
    switch (action.type) {
      case "camera_open": void runCamera(false); break;
      case "camera_capture": void runCamera(true); break;
      case "camera_close": retake(); break;
      case "photo_save": void savePhoto(action.condition, action.piece, action.notes); break;
      case "photo_step":
        if (action.token !== step.token || action.stage !== step.stage) break;
        if (action.finish) finish();
        else if (action.stage === "count" && action.count !== undefined) chooseCount(action.count);
        else if (action.stage === "label" && action.piece !== undefined) assignPiece(action.piece);
        else if (action.stage === "condition" && action.condition) reviewPhoto(action.condition);
        else if (action.stage === "review" && condition) {
          if (action.approve) void savePhoto(condition);
          else if (action.readback) reviewPhoto(condition);
          else say("The photo is still here. You can edit it, retake it, or save it when ready.",
            "फ़ोटो अभी यहीं है। आप बदलाव कर सकते हैं, फिर से ले सकते हैं या तैयार होने पर सहेज सकते हैं।");
        }
        break;
    }
  }, [workflow.clientAction, disabled, step, batch.id]);

  return (
    <section className="settlement-form" aria-label={tr("Add photo evidence", "फ़ोटो साक्ष्य जोड़ें")} lang={workflow.speech.language}>
      <h4>{tr("Add photo evidence", "फ़ोटो साक्ष्य जोड़ें")}</h4>
      {total > 0 && step.stage !== "done" && <p role="status">{tr(`Photo ${saved + 1} of ${total}`, `${total} में से फ़ोटो ${saved + 1}`)}</p>}
      {step.stage === "count" && (
        <form onSubmit={(event) => { event.preventDefault(); chooseCount(Number(count)); }}>
          <label>{tr("How many photos would you like to add?", "आप कितनी फ़ोटो जोड़ना चाहेंगे?")}
            <input type="number" min="1" max={MAX_PHOTOS} required value={count} onChange={(event) => setCount(event.target.value)} />
          </label>
          <Button type="submit" disabled={disabled}>{tr("Continue", "आगे बढ़ें")}</Button>
        </form>
      )}
      {(step.stage === "source" || step.stage === "count" && camera.stream) && (
        <div className="action-row">
          <Button type="button" disabled={disabled} onClick={() => void runCamera(true)}>{tr("Take photo", "फ़ोटो लें")}</Button>
          {camera.stream && <Button type="button" variant="outline" disabled={disabled} onClick={() => camera.close()}>{tr("Close camera", "कैमरा बंद करें")}</Button>}
          <label>{tr("Use device camera", "डिवाइस का कैमरा इस्तेमाल करें")}
            <input type="file" capture="environment" disabled={disabled} accept="image/jpeg,image/png,image/webp" onChange={chooseImage} />
          </label>
          <label>{tr("Upload a photo", "फ़ोटो अपलोड करें")}
            <input type="file" disabled={disabled} accept="image/jpeg,image/png,image/webp" onChange={chooseImage} />
          </label>
        </div>
      )}
      <video ref={camera.video} className={camera.stream ? "evidence-image" : undefined}
        hidden={!camera.stream} autoPlay playsInline muted aria-label={tr("Live camera preview", "कैमरा पूर्वावलोकन")} />
      {preview && <img className="evidence-image" src={preview} alt={tr("Selected photo preview", "चुनी गई फ़ोटो")} />}
      {step.stage === "label" && (
        <form onSubmit={(event) => { event.preventDefault(); assignPiece(Number(label)); }}>
          <label>{tr("Piece number", "पीस नंबर")}
            <input type="number" min="1" max={batch.quantity} required value={label} onChange={(event) => setLabel(event.target.value)} />
          </label>
          <div className="action-row">
            <Button type="submit" disabled={disabled}>{tr("Continue", "आगे बढ़ें")}</Button>
            <Button type="button" variant="outline" disabled={disabled} onClick={() => assignPiece(null)}>{tr("Skip label", "लेबल छोड़ें")}</Button>
          </div>
        </form>
      )}
      {step.stage === "condition" && (
        <fieldset disabled={disabled}>
          <legend>{tr("What's the condition?", "पीस की हालत क्या है?")}</legend>
          <div className="action-row">
            {(Object.keys(conditions) as Condition[]).map((value) => (
              <Button key={value} type="button" variant="outline" onClick={() => reviewPhoto(value)}>{tr(conditions[value], conditionsHi[value])}</Button>
            ))}
          </div>
        </fieldset>
      )}
      {step.stage === "review" && condition && (
        <form className="photo-approval frosted-review" onSubmit={(event) => { event.preventDefault(); void savePhoto(condition); }}>
          <p>{piece === null ? tr("Unlabelled photo", "बिना लेबल की फ़ोटो") : `${batch.id}/${String(piece).padStart(2, "0")}`} · {tr(conditions[condition], conditionsHi[condition])}</p>
          <details>
            <summary>{tr("Optional notes and capture time", "वैकल्पिक नोट और फ़ोटो लेने का समय")}</summary>
            <label>{tr("Notes", "नोट")}<textarea maxLength={1000} value={notes} disabled={disabled}
              onChange={(event) => { setNotes(event.target.value); go("review"); }} /></label>
            <label>{tr("When taken", "फ़ोटो लेने का समय")}<input type="datetime-local" value={captureTime} disabled={disabled}
              onChange={(event) => { setCaptureTime(event.target.value); go("review"); }} /></label>
          </details>
          <div className="action-row">
            <Button type="submit" disabled={disabled}>{tr("Save photo privately", "फ़ोटो निजी रूप से सहेजें")}</Button>
            <Button type="button" variant="outline" disabled={disabled} onClick={() => go("label")}>{tr("Edit label or condition", "लेबल या हालत बदलें")}</Button>
          </div>
        </form>
      )}
      <div className="action-row">
        {step.stage !== "done" && file && <Button type="button" variant="outline" disabled={disabled} onClick={retake}>{tr("Retake or choose another", "फिर से लें या दूसरी फ़ोटो चुनें")}</Button>}
        {step.stage !== "done" && <Button type="button" variant="outline" disabled={disabled} onClick={finish}>{tr("Finish adding photos", "फ़ोटो जोड़ना बंद करें")}</Button>}
        {step.stage === "done" && <>
          <p role="status">{tr(`${saved} ${saved === 1 ? "photo" : "photos"} saved privately.`, `${saved} फ़ोटो निजी रूप से सहेजी गईं।`)}</p>
          <Button type="button" variant="outline" disabled={disabled} onClick={() => {
            setTotal(0); setSaved(0); go("count");
            say("How many photos would you like to add?", "आप कितनी फ़ोटो जोड़ना चाहेंगे?");
          }}>{tr("Add more photos", "और फ़ोटो जोड़ें")}</Button>
        </>}
      </div>
    </section>
  );
}
