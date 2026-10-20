# KapexAI

Affordable business and trade consultant. Describe an idea, get a visual, step-by-step plan where every number has a named source.

## Core rule

The LLM never types a number from data. It writes `{fact_id}` placeholders, and code swaps in the real value from a fetched `Fact`. The verifier drops anything that does not map to a fact.

## How a request flows

```
query ──▶ planner ──▶ fetchers ──▶ generator ──▶ verifier ──▶ Plan JSON
          words→codes  Facts f1..fn   Claude draft   drops what is
          (catalog)    (Comtrade)     {f1} only      not backed by a fact
```

1. **Planner** (`app/planner.py`, `app/catalog.py`) matches the product and countries in the query against fixed tables, so HS codes and country codes come from code, never from the LLM. If the product is not in the catalog, that becomes a gap rather than a guess.
2. **Fetchers** (`app/fetchers/`) are the only code that creates `Fact`s. `ComtradeFetcher` asks the UN Comtrade preview API for the product's trade over the last four years and adds facts for the latest year: the total to all countries, the previous year's total, net weight, the top 5 partner countries, and the user's target market if it is not in the top 5. Values stay exactly as Comtrade reports them (USD, kg). Missing data becomes a gap.
3. **Generator** (`app/generator.py`) sends Claude the query, the facts (id, label, value and source) and the known gaps, and gets back an `ActionPathDraft` through structured outputs.
4. **Verifier** (`app/verifier.py`) turns the draft into a `Plan`:
   - It drops any sentence or claim that names an unknown fact or types a number itself. That means a digit, `%`, or a magnitude word such as million or lakh outside a placeholder.
   - It drops a step that has no sentence left; steps that depended on it inherit its dependencies.
   - A title that carries data falls back to a neutral title.
   - It cleans step ids, removes unknown and self dependencies, and breaks any cycle.
   - Everything it changes is recorded in a `VerificationReport`.
5. **Pipeline** (`app/pipeline.py`) runs these steps. If a draft is unusable, it retries once and tells Claude what went wrong. If a fetch fails, the plan is still produced, with the failure listed under insufficient data.

## Layout

```
backend/
  app/
    schemas.py       Fact + Plan contract (frontend and backend both build against this)
    catalog.py       product → HS code, country → Comtrade code
    planner.py       query → Intent → TradeQuery list
    fetchers/        FactBook (fact ids), ComtradeFetcher
    draft.py         what the LLM writes (looser than Plan, so slips can be repaired)
    generator.py     Claude call (structured outputs, refusal fallback)
    verifier.py      draft + facts → Plan + VerificationReport
    pipeline.py      end to end
    main.py          FastAPI: GET /health, POST /plan
    cli.py           try one query from the terminal
  scripts/           make_sample_plan.py (writes frontend/mocks/sample-plan.json)
  tests/             pytest (no network, no API key needed)
frontend/            Next.js page that renders Plan JSON
  components/        Planner (form + states), PlanView, StepPath, FactText
  lib/               types.ts (mirrors schemas.py), plan.ts (pure helpers), api.ts
  mocks/             sample-plan.json (made-up numbers, labelled as such)
  tests/             node --test
```

## Run

```
cd backend
pip install -r requirements.txt
pytest                                   # all offline

# No API key needed: what the planner understood and the live Comtrade facts
python -m app.cli --facts-only "I want to export Alphonso mangoes from India to Dubai"

cp .env.example .env                     # then put your key in .env (git-ignored)
python -m app.cli "I want to export Alphonso mangoes from India to Dubai"
python -m app.cli --json -v "..."        # Plan JSON; -v logs what the verifier dropped
uvicorn app.main:app --reload            # POST /plan {"query": "..."}
```

Frontend, in a second terminal:

```
cd frontend
npm install
npm run dev                              # http://localhost:3000
npm test                                 # helper tests
```

"See a sample plan" works with no backend. Plans from the form need the backend running on `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`; copy `.env.example` to `.env.local` to change it).

Settings come from `backend/.env` or the shell; the shell wins. Get an API key from the Claude Console under API keys.

| Variable | Default | |
|---|---|---|
| `ANTHROPIC_API_KEY` | | Claude credentials |
| `KAPEXAI_MODEL` | `claude-opus-5-5` | model for the generator |
| `KAPEXAI_EFFORT` | `medium` | `low` / `medium` / `high` / `xhigh` / `max` |
| `KAPEXAI_CORS_ORIGINS` | `http://localhost:3000` | comma-separated, for the frontend |

`POST /plan` returns `Plan` JSON with status 200. It returns 422 for a bad query, 503 when Claude is unreachable or not configured, and 502 when no draft survives verification after the retry.

## Build order

1. Fact + Plan schemas (done)
2. One data fetcher end to end (Comtrade, mango exports) (done)
3. Planner + one generator (action path) using only fetched facts (done)
4. Verifier (done)
5. Frontend renders Plan JSON (done)
6. Guardrail + questionnaire
7. More frameworks and fetchers
8. Evals (30-50 question golden set)

## Frontend

The page sends the query to `POST /plan` and renders the Plan it gets back:

- Steps are grouped into stages by their dependencies. Steps in the same stage can run in parallel.
- Each `{fact_id}` placeholder becomes the fact's value, unit and period, in the same format as `Fact.display()`. It links to a numbered source list with the source name, URL and retrieval date.
- Framework sections (SWOT and so on) render when the plan has them.
- Insufficient data and disclaimers are always shown.

When the Plan schema changes, update `frontend/lib/types.ts` and rerun `python -m scripts.make_sample_plan` from `backend/`. A backend test fails if the sample no longer matches.

## Known limits

- The planner is rule-based, with 14 products and about 40 countries. Anything else becomes a gap. It could later use the LLM to extract the product and countries as words, which code then maps to codes.
- Small numbers written as words ("get three quotes") pass the verifier on purpose, because they are usually instructions. The prompt forbids stating data that way; the evals (step 8) should measure how often that rule is broken.
- The Comtrade preview endpoint needs no key, but it is rate limited and returns at most 500 rows. The fetcher has only been tested against recorded-shape fixtures, so run it once against the live API before relying on it.
