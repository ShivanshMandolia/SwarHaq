import type { Language } from "./guidance";

export type Condition = "stain" | "tear" | "defect" | "other";
export type PhotoStage = "count" | "source" | "label" | "condition" | "review";
export type PhotoStep = { stage: PhotoStage; token: string };

export type ClientAction =
  | { type: "replay" | "read_details" }
  | { type: "language"; language: Language }
  | { type: "camera_open" | "camera_capture"; batch_id: string }
  | { type: "camera_close" }
  | { type: "photo_save"; condition: Condition; piece: number | null; notes: string }
  | (PhotoStep & {
      type: "photo_step"; batch_id: string; count?: number; piece?: number | null;
      condition?: Condition; approve?: boolean; readback?: boolean; finish?: boolean;
    })
  | { type: "whatsapp_prepare"; batch_id: string };

export type ActionRequest = {
  id: number;
  action: ClientAction;
};

export type Section = "home" | "work" | "money" | "records" | "pending" | "workers" | "returns" | "new" | "help" | "back";
export type BatchPanel = "settlement" | "timeline" | "receipt" | "evidence" | "capture" | "discrepancies";

export const sections: readonly Section[] = ["home", "work", "money", "records", "pending", "workers", "returns", "new", "help", "back"];
export const batchPanels: readonly BatchPanel[] = ["settlement", "timeline", "receipt", "evidence", "capture", "discrepancies"];
