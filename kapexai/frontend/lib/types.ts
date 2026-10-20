// Mirrors backend/app/schemas.py: the Plan JSON that POST /plan returns.

export type StepKind = "research" | "legal" | "logistics" | "finance" | "sales";

export type FrameworkName = "swot" | "porter" | "pestel" | "market_snapshot" | "unit_economics";

export interface Fact {
  id: string;
  label: string;
  value: number;
  unit: string;
  source_name: string;
  url: string;
  data_period: string;
  retrieved_at: string;
  quote: string | null;
}

export interface Step {
  id: string;
  title: string;
  kind: StepKind;
  description: string;
  depends_on: string[];
  fact_ids: string[];
}

export interface Claim {
  text: string;
  fact_ids: string[];
}

export interface ClaimGroup {
  heading: string;
  claims: Claim[];
}

export interface FrameworkSection {
  framework: FrameworkName;
  title: string;
  groups: ClaimGroup[];
}

export interface Plan {
  query: string;
  title: string;
  steps: Step[];
  frameworks: FrameworkSection[];
  facts: Record<string, Fact>;
  insufficient_data: string[];
  disclaimers: string[];
}
