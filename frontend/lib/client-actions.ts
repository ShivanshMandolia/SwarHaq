import type { Language } from "./guidance";

export type Condition = "stain" | "tear" | "defect" | "other";

export type ClientAction =
  | { type: "replay" | "read_details" }
  | { type: "language"; language: Language }
  | { type: "camera_open"; batch_id: string }
  | { type: "camera_capture" | "camera_close" }
  | { type: "photo_save"; condition: Condition; piece: number | null; notes: string }
  | { type: "whatsapp_prepare"; batch_id: string };

export type ActionRequest = {
  id: number;
  action: ClientAction;
};

export type Section = "work" | "money" | "records" | "pending" | "workers" | "new" | "help" | "back";
export type BatchPanel = "settlement" | "timeline" | "receipt" | "evidence" | "capture" | "discrepancies";

export const sections: readonly Section[] = ["work", "money", "records", "pending", "workers", "new", "help", "back"];
export const batchPanels: readonly BatchPanel[] = ["settlement", "timeline", "receipt", "evidence", "capture", "discrepancies"];
