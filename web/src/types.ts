// Mirrors src/schemas.py. Keep in lockstep when contracts change.

export type Vertical = "Retail" | "Finance" | "Travel" | "QSR" | "Entertainment";
export type Geo = "US" | "EMEA" | "APAC";
export type Kpi = "ctr" | "in_view_rate";

export interface ClientBrief {
  advertiser: string | null;
  vertical: Vertical | null;
  primary_kpi: Kpi | null;
  geo: Geo | null;
  budget_usd: number | null;
  impression_goal: number | null;
}

export interface ProductBenchmark {
  product_id: string;
  ctr: number;
  in_view_rate: number;
  total_impressions_pool: number;
}

export interface Candidate {
  product_id: string;
  product_name: string;
  cpm: number;
  benchmark: ProductBenchmark;
  estimated_impressions: number;
  available_imps: number;
  inventory_risk: number;
  risk_adjusted_imps: number;
  required_imps: number;
  viable: boolean;
  rejection_reason: string | null;
}

export interface Recommendation {
  interpreted_brief: ClientBrief;
  selected: Candidate[];
  rejected: Candidate[];
  rationale: string;
  flags: string[];
}

export interface ChatRequest {
  session_id: string;
  message: string;
}

export interface ChatResponse {
  session_id: string;
  role: "assistant";
  content: string;
  recommendation: Recommendation | null;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  recommendation?: Recommendation | null;
}
