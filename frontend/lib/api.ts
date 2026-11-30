import type { Guidance } from "./guidance";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly guidance?: Guidance,
  ) {
    super(message);
  }
}

export async function api<T = any>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      typeof data.detail === "string"
        ? data.detail
        : "Please check the entered values and try again.",
      data.guidance,
    );
  return data as T;
}
export const money = (paise: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: paise % 100 ? 2 : 0,
  }).format(paise / 100);
export type User = {
  id: string;
  name: string;
  role: "worker" | "contractor";
  email: string;
};
export type Batch = {
  snapshot_hash: string;
  id: string;
  worker_id: string;
  worker: string;
  contractor_id: string;
  contractor: string;
  item: string;
  quantity: number;
  rate_paise: number;
  issued_date?: string | null;
  due_date: string;
  material_notes: string;
  visibility: string;
  acknowledgement: string;
  version: number;
  terms_version: number;
  is_demo: boolean;
  potential_paise: number;
  payable_paise: number;
  received_paise: number;
  balance_paise: number;
  pending_paise: number;
  disputed_paise: number;
  rework_paise: number;
  rejected_paise: number;
  unresolved_paise: number;
  outcomes: Record<"accepted" | "rework" | "rejected" | "disputed", number>;
  return_confirmed: boolean;
  settlement_pending: "return" | "payment" | null;
};
export type Dashboard = {
  batches: Batch[];
  totals: Record<string, number>;
  pending_count: number;
  settlement_pending_count: number;
  awaiting_evidence: Record<string, number>;
  workers: { id: string; name: string }[];
};
export type Capabilities = {
  phase: number;
  voice_diagnostics?: boolean;
  ai_status: string;
  features: { id: string; label: string; phase: number; status: string }[];
};
