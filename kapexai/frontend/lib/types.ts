// Mirrors backend/app/schemas.py: the Plan JSON that POST /plan returns.

export type StepKind = "research" | "production" | "legal" | "logistics" | "finance" | "sales";

/** Where the user sells: their own city, across India, or a trade business. */
export type Path = "local" | "national" | "export" | "import";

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
  /**
   * Set by the fetcher, for charts: measure, partner, focus ("yes"), reporter, flow, product,
   * product_name (the product group the figure counts).
   */
  tags: Record<string, string>;
}

export interface Step {
  id: string;
  title: string;
  kind: StepKind;
  description: string;
  depends_on: string[];
  first_action: string;
  done_when: string;
  needs: string[];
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

export type Verdict = "promising" | "promising_if" | "hard" | "unclear";

/** The adviser's call. Text holds data only as {fact_id} placeholders. */
export interface Assessment {
  verdict: Verdict;
  headline: string;
  reasons: string[];
  risks: string[];
  fact_ids: string[];
}

export interface Plan {
  query: string;
  /** Older backends planned trade only; they send no direction, which reads as export. */
  direction: Path;
  /** The language the backend wrote the plan in. Older backends send none: English. */
  language: "en" | "hi";
  title: string;
  /** The adviser's view in plain words, with no numbers. Older backends send none: empty. */
  take: string;
  /** Reasons for the take, with no numbers. */
  take_why: string[];
  summary: string;
  /** Null when the model wrote no usable call, or the backend is older than assessments. */
  assessment: Assessment | null;
  steps: Step[];
  frameworks: FrameworkSection[];
  facts: Record<string, Fact>;
  insufficient_data: string[];
  disclaimers: string[];
}

// Mirrors backend/app/intake.py and planner.Answers: what POST /intake returns, and the
// answers both endpoints accept.

export type QuestionId = "direction" | "product" | "product_query" | "market";

export interface Answers {
  direction?: Path;
  product?: string;
  product_query?: string;
  market?: string;
  /** City or town, for a local business. */
  city?: string;
  /** Asked by the website, not by /intake: so the plan fits a first-timer or an old hand. */
  experience?: Experience;
  stage?: Stage;
}

export type Experience = "new" | "experienced";
export type Stage = "idea" | "selling";

export interface Option {
  value: string;
  label: string;
}

export interface Question {
  id: QuestionId;
  kind: "choice" | "text";
  text: string;
  required: boolean;
  options: Option[];
  default: string | null;
}

export interface Choice {
  key: string;
  name: string;
}

export interface Understood {
  direction: Path;
  /** Always India: KapexAI plans businesses based in India. */
  home: Choice | null;
  home_assumed: boolean;
  product: Choice | null;
  counterpart: Choice | null;
  /** What the user sells, in their words. */
  product_words: string;
  city: string | null;
}

// Mirrors backend/app/ask.py: POST /ask, a follow-up question about a plan.

export interface Turn {
  question: string;
  answer: string;
}

export interface Reply {
  status: "answered" | "out_of_scope" | "no_answer";
  /** May hold {fact_id} placeholders for facts in the plan. */
  answer: string;
}

/** GET /countries: Comtrade's official lists. */
export interface Countries {
  reporters: Option[];
  partners: Option[];
}

export interface Intake {
  query: string;
  status: "ready" | "needs_input" | "out_of_scope";
  message: string | null;
  understood: Understood | null;
  questions: Question[];
}
