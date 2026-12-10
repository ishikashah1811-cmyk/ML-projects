# KapexAI

Affordable business adviser for small businesses in India. Describe an idea, whether it is papad made at home for your city, candles sold online across India, or mangoes for export, and get a visual, step-by-step plan where every number has a named source.

There are three paths, and the plan follows the one the user is on:

| Path | For | Trade figures |
|---|---|---|
| `local` | selling in your own city or town | none: registrations (such as FSSAI for food made at home), pricing from your own costs, packaging, first customers |
| `national` | selling across India, to other cities or online | none: as local, plus marketplaces, distributors, GST, courier |
| `export` / `import` | selling abroad, or buying from abroad | UN Comtrade figures for the product |

The business is always in India; a request about a business elsewhere is declined politely.

## Languages

KapexAI works in English and Hindi (`app/language.py`, `frontend/lib/i18n.ts`).

**Hindi is paused on the website for now.** The switch is hidden (`LANGS` in `lib/i18n.ts` is English only, and a saved Hindi choice is not restored). The Hindi words stay in the code; words added since have none yet and fall back to English. To bring Hindi back, add `"hi"` to `LANGS` and translate the words a test lists as falling back. The backend still takes `language: "hi"`.

- Requests can be written in English, Hindi or a mix, whatever language is chosen.
- The plan and the follow-up answers are written by the LLM in the chosen language.
- The text code writes (questions, notes, disclaimers, fallback titles, error messages) has a Hindi version for each English one, except the website's words added while Hindi is paused. A test fails if a Hindi word is not in Devanagari.
- The number rule holds in Hindi too: the verifier deletes Devanagari digits and Hindi amount words (हज़ार, लाख, करोड़, प्रतिशत, फ़ीसदी), and splits sentences at `।` as well as `.`.
- In Hindi, the website shows figures in the Indian system ("2.7 करोड़ USD", "2,70,06,969 USD") and dates as "5 दिसंबर 2026".
- Product descriptions and country names come from UN Comtrade's official lists and stay in English, as do fact labels and the gaps a fetcher reports.

## Core rule

The LLM never types a number from data. It writes `{fact_id}` placeholders, and code swaps in the real value from a fetched `Fact`. The verifier drops anything that does not map to a fact.

No false information, as far as code can check it:
- **Numbers:** only sourced figures. Times, prices and multiples in words count as numbers too ("takes a few weeks", "issued the same day", "free of cost", "no customs duty", "nil", "ten times the duty"), since fees, processing times and duties change and are easy to get wrong: the plan says where to check them instead.
- **What a figure means:** a sentence is dropped when it tells a figure wrongly: India's exports told as the buyer's imports, a figure for one country told as another's, "last year" for a figure that shows its own year (a saved plan is read again later), a rise or fall the figures do not show (including a change claimed for a figure the data has for one year only), or a ranking or comparison they do not show ("the UK is the biggest buyer" when the UAE's figure is bigger; "more to the USA than to the UK" when it was less). Figures are ranked only against others of the same kind: same flow, product, measure, unit and year.
- **Rules:** a rule stated for every case ("mandatory for any export", "no exporter can…", "you always need…") is dropped, since Indian rules have exceptions. The prompt asks the model to call something required only when it is sure, to say "check with the agency" when it depends on the product or business, and to call optional registrations optional.
- **Wrong advice the model repeats** (`app/advice.py`), found in the live test and each checked against the official rule: BIS certification in an export plan (Quality Control Orders exempt exports), an IEC called required for a service export (DGFT: only to claim Foreign Trade Policy benefits), a "Service Export Code" (no such thing), NRE or NRO accounts for a business's foreign income (they are for non-residents; a business uses its current account or an EEFC account), exports called "GST exempt" (they are zero-rated), a product called free of bans ("no export ban on onions": bans and minimum export prices change, so the plan points to DGFT's current notifications), demand claimed with no figure behind it, and a reason given for a change in the figures ("imports fell, signalling weaker demand": the data says a figure moved, not why). The prompts for plans and follow-up answers list the same mistakes.
- **Cut, not dropped:** when only a trailing clause breaks a rule, the clause goes and the rest stays: "Apply for an IEC, which is mandatory for any export" becomes "Apply for an IEC." A clause with a condition ("but only if…") is never cut, since that would change what the rest says. A step whose description is lost but whose first action passes is kept, told by that action, so a plan no longer loses its IEC step. The product's own HS code may be written; any other digit, or a code spelled out ("six three zero…"), counts as a number.
- **What each figure counts:** beside the first trade figure of a sentence the page shows the whole product group its code covers, in the tariff's words ("21 million USD (2024) (counts all fruit, edible: guavas, mangoes and mangosteens, fresh or dried)"), so a sentence cannot make a figure sound like Alphonso mangoes or basmati alone. Phones show it too: it is text, not a pop-up.
- **Answers cut to a pointer:** when the checks leave a follow-up answer with only "confirm it with…", it starts with a line saying the plan's checked figures could not answer it reliably.
- **Tested:** `tests/test_false_info.py` runs 81 false sentences a model could write and 45 true ones through the checks; all false ones are dropped and all true ones kept (`tests/test_advice.py` covers the cuts and the plan-specific checks). Two kinds of slip are known and marked there: a figure told as covering less than its code ("mango exports" for a figure that also counts guavas; every plan says which code its figures cover instead), and a few true sentences dropped to be safe ("every shipment needs an invoice"). The same checks run over 415 sentences from real model plans and answers dropped only the 7 that were wrong; run over the 442 sentences of the first live test, they now change 37, each a wrong claim or a code spelled out digit by digit.
- **What code cannot check:** the advice in the steps (which registration, which document, which agency) comes from the model. It cannot be checked against official sources from here, so the website says the steps are general guidance and asks users to check fees, timings and rules on the official website before they apply or pay.

Nothing is hardcoded:
- Product codes and countries come from UN Comtrade's official lists, downloaded at runtime.
- Trade figures come from the Comtrade API.
- Keys, URLs and defaults come from `backend/.env`.

## External APIs

| API | Used for | Cost |
|---|---|---|
| An LLM: Groq, Ollama or Claude | reading the request, writing the plan | Groq's free tier and Ollama are free; Claude is paid |
| UN Comtrade data API | trade values and weights, by partner country | free without a key (one year per request); `COMTRADE_API_KEY` raises the limits |
| UN Comtrade reference files | official HS product codes, reporter and partner countries | free |

The LLM is chosen in `backend/.env` with `KAPEXAI_LLM_PROVIDER`:
- **`openai_compatible`**: any OpenAI-compatible chat API, set with `KAPEXAI_LLM_BASE_URL`, `KAPEXAI_LLM_API_KEY` and `KAPEXAI_MODEL`. That covers Groq's free tier, or Ollama running a model on your own computer. It uses JSON mode with the schema in the prompt, and checks the answer against the schema.
- **`anthropic`**: Claude through the official SDK, with structured outputs. This is the default if nothing is set.

Free tiers limit requests per minute. When the API asks for a short pause (up to a minute), KapexAI waits and sends again; a longer one, such as a daily limit, is reported. Comtrade's free preview is handled the same way.

Either way, the verifier applies the same rule: no number reaches the user unless it comes from a fetched fact.

## How a request flows

```
query ──▶ reader ──▶ planner ──▶ fetchers ──▶ generator ──▶ verifier ──▶ Plan JSON
          LLM:        names→codes   Facts f1..fn   LLM draft      drops what is
          in scope?   via Comtrade  (Comtrade)     {f1} only      not backed by a fact
          what/where? lists+answers
```

0. **Reader** (`app/reader.py`) makes one short, low-effort LLM call before anything is fetched:
   - **Scope:** is this a legal business or trade request? Off-topic and harmful requests (smuggling, sanctions evasion, counterfeits and so on) are stopped here, with a reason for the user. If the model refuses even to read a request, that counts as out of scope.
   - **Reading:** what the request means, in English, Hindi or a mix: the path (`local`, `national`, `export`, `import`, or `unknown` when the request does not say; it is never guessed from the product), the product in plain words, the city and its country, and countries as ISO codes ("Dubai" becomes ARE).
   - **Kind of product:** particular goods ("fresh mangoes"), a broad category that covers many kinds of goods ("handicrafts", "spices"), or a service ("software development"). Trade codes are for goods, so this decides what the planner does with the product.
   - Each query is read once, and the reading is cached.
   - Without an LLM (`--facts-only`), `RuleReader` matches official country names and path words ("my city", "across India", "export", शहर, निर्यात) in the text instead.
1. **Reference lists** (`app/reference.py`) are Comtrade's official HS product codes and country lists. They are downloaded on first use and cached in `backend/.cache` for a week. If Comtrade is down, an older cached copy is used.
   - The product search compares the user's words with the official descriptions. Rarer words count for more, and common words such as "fresh" can never pick a product on their own.
2. **Planner** (`app/planner.py`) looks up what the reader wrote in those lists.
   - A code that is not in the lists is dropped, never guessed.
   - When several products fit about equally well, they become choices for the user.
   - **Product finder** (`app/products.py`): a word search misses goods whose official description uses other words. "Brass statues" are "Statuettes and other ornaments; of base metal" (830629), and the search finds brass bars instead. So unless the word search and the reader's suggested code agree on one product, two short LLM calls are made:
     1. The model writes a few phrases in the words of the HS nomenclature ("statuettes and other ornaments of base metal"). They are only search words.
     2. Code searches the official list with the user's words and those phrases, and the model picks the codes that fit from that shortlist (at most three, best first), or none. A pick that is not on the shortlist is dropped, so the model cannot invent a code, and it is told that a material or an ingredient is the wrong code (brass bars are not brass statues).
     - The product is taken without asking only when the model's single pick is also the word search's clear match. Otherwise the user confirms it from the picks; if none fit, they are asked to describe it again.
     - Results are cached, so `/intake` and then `/plan` ask once. If the model cannot be reached (a rate limit, say), the word search's result stands, as before.
   - The home country is always India. A business the reader places in another country is out of scope, and so is a business in the user's own city, or across a country, when that city is abroad ("open a restaurant in London"). A city abroad on an export or import is the market, not where the user is.
   - A service has no trade code: the plan is written without trade figures, nothing is asked about the product, and its gaps say UN Comtrade counts goods, not services.
   - A broad category is not searched (the reader's code for it would be a guess): the user is asked which goods they sell first.
   - Only export and import are looked up. A local or national plan has no product code, no country and no trade figures, so nothing is fetched.

   **Questionnaire** (`app/intake.py`): `POST /intake` says what was understood and what to ask.
   - When the request does not say where the user sells, that is asked first, alone: in my city, across India, export or import.
   - A local or national plan needs nothing more. The rest applies to export and import.
   - The product is required. The user picks it from the official close matches, describes it again when nothing matched (or when they named only a category such as "handicrafts"), or says "none of these" (the plan then has no trade figures).
   - When nothing matched, the website also lets the user skip the description and plan without trade figures (`product: "other"`). A service business never matches a goods code, so without this it would be asked again forever.
   - The target market is optional.
   - Every option comes from Comtrade's lists. Answers sent to `POST /plan` override the reading.
3. **Fetchers** (`app/fetchers/`) are the only code that creates `Fact`s. `ComtradeFetcher` asks Comtrade for the product's trade over the last four years, then adds facts for the latest year:
   - the total to all countries, and the previous year's total
   - net weight
   - the top 5 partner countries, and the user's target market if it is not among them

   Values stay exactly as Comtrade reports them (USD, kg). Missing data becomes a gap. Each fact is tagged (measure, partner, whether it is the target market) so the website can chart it.
4. **Generator** (`app/generator.py`) sends the LLM the path, the query, the facts (id, label, value and source) and the known gaps, and gets back an `ActionPathDraft` as JSON: a title, a take, a short summary, an assessment, and five to eight steps. The take is the adviser's view in plain words, with two or three reasons, and holds no numbers: the website says it before any figures. The assessment is the adviser's call: a verdict (promising, promising if a condition is met, hard, or not enough data to judge), a one-sentence headline, two or three reasons and the biggest risks. Each step has a description, a first action, how to tell it is done, and what it needs (documents, agencies, contacts). The prompt asks it to:
   - write plainly to "you", without filler words, and describe an agency rather than name one it is not sure exists
   - state no fees, processing times, deadlines or duty rates, even in words, and say where to check them; call a registration required only when it is sure, say "check with the agency" when it depends on the product or business (an IEC for services, hallmarking, BIS certification), and call optional ones optional
   - tell each figure as its label says: India's exports or imports, the country, the product as named in the code, and no year of its own
   - say what each number measures, and use each fact at most once
   - start with the facts that answer the question: the target market, the biggest buyers, the change between years
   - say when the product code is broader than the user's product
   - fit the path: for a local business, making the product, the registrations it needs, a price from its own costs, packaging and first customers, and nothing about customs or ports
   - fit the user: a first-timer gets the basics explained, someone who has done it before does not; an idea starts from checking demand, a running business from what it already has
   - write each step's description so it reads well without its figures, since the website walks through the steps before it shows any numbers
5. **Verifier** (`app/verifier.py`) turns the draft into a `Plan`:
   - It drops any sentence or claim that names an unknown fact or types a number itself. That means a digit, `%`, or a magnitude word such as million or lakh outside a placeholder. The summary, first actions and "done when" lines are checked the same way, and a "needs" item with data in it is dropped. The take and its reasons may hold no numbers at all, not even placeholders: a sentence or reason that does is dropped.
   - It drops a step that has no sentence left; steps that depended on it inherit its dependencies.
   - The assessment's headline, reasons and risks are checked sentence by sentence. For export and import, a verdict other than "not enough data to judge" must still cite a fact in its headline or a reason after that check; otherwise the whole assessment is dropped (and the pipeline asks again), because a trade call that rests on no sourced data cannot stand. Local and national plans have no figures, so their call rests on the adviser's judgement, and the website says so.
   - Times and prices in words count as typed numbers ("a few weeks", "within a month", "free of cost", "duty-free"). A year is allowed when a figure the sentence cites is for that year.
   - A rule stated for every case ("mandatory for any export", "all importers must") is dropped.
   - A sentence that tells a figure wrongly is dropped (`app/figures.py`): India's exports told as the other country's imports, a figure for one country told as another's, or "last year" next to a figure. One that says figures rose when they fell, or claims a change for a figure the data has for one year only, is dropped too (`app/trends.py`).
   - When the pipeline asks again, the prompt quotes at most six dropped parts, so it stays within a free tier's per-minute token limit.
   - The disclaimer fits the path: customs and duties are mentioned only for export and import.
   - A title that carries data falls back to a neutral title.
   - It cleans step ids, removes unknown and self dependencies, and breaks any cycle.
   - Everything it changes is recorded in a `VerificationReport`.
6. **Pipeline** (`app/pipeline.py`) runs these steps.
   - If a draft is unusable, it asks once more and tells the LLM what went wrong.
   - It also asks once more when the verifier had to drop sentences or steps, quoting them, and keeps the plan that lost less. If that second call fails, the first plan is kept.
   - Plans with trade figures say which HS code the figures cover, since it can be broader than the user's product.
   - If a fetch fails, the plan is still produced, with the failure listed under insufficient data.
7. **Follow-up questions** (`app/ask.py`): `POST /ask` answers a question about a plan from its steps and facts, under the same checks as the plan (no unsourced times or fees, figures told as labelled, no rule for every case). It also gets the list of changes between years that the data really holds, so "is the UAE growing?" is not answered from the all-countries total when the UAE has only one year. The answer goes through the same sentence check, so it can only quote sourced numbers; if the check drops part of it, the model is asked once more, and if that second call fails (a rate limit, say), the checked first answer is kept. Off-topic questions are declined.

## Layout

```
backend/
  app/
    schemas.py       Fact + Plan contract (frontend and backend both build against this)
    reference.py     Comtrade's official code lists: download, cache, product search, country lookup
    reader.py        LLM reading (scope, product, countries); RuleReader without an LLM
    products.py      product finder: the LLM picks a trade code from real codes found by search
    planner.py       reading + lists + answers → Intent → TradeQuery list
    intake.py        questions, what we understood, the country lists
    ask.py           follow-up questions about a plan
    fetchers/        FactBook (fact ids), ComtradeFetcher
    draft.py         what the LLM writes (looser than Plan, so slips can be repaired)
    llm.py           the LLM: Claude or any OpenAI-compatible API (Groq, Ollama), from .env
    generator.py     action-path prompt
    verifier.py      draft + facts → Plan + VerificationReport
    pipeline.py      end to end; default_pipeline() builds it from the environment
    main.py          FastAPI: GET /health, POST /intake, POST /plan, GET /countries, POST /ask
    cli.py           try it from the terminal
    configure.py     python -m app.configure: writes the LLM settings into .env
  scripts/           make_sample_plan.py (writes frontend/mocks/sample-plan.json)
  evals/             live test: ideas.json, run.py (results/ is not committed)
  tests/             pytest (no network, no API key needed)
frontend/            Next.js page that renders Plan JSON
  components/        Planner (home page + the conversation), Landing (route picture, how it works),
                     Conversation (its stages), Road, PlanView, MyRoads, MarketChart, StepPath,
                     ChangePlan, AskBox, FactText, Logo
  lib/               types.ts (mirrors the backend), plan.ts, intake.ts, stages.ts and road.ts (pure
                     helpers), roads.ts (plans kept in the browser), api.ts
  mocks/             sample-plan.json (made-up numbers, labelled as such)
  tests/             node --test
```

## Run

```
cd backend
pip install -r requirements.txt
python -m app.configure                  # pick the LLM, paste its key (hidden); writes .env and checks the key
pytest                                   # all offline

# No LLM key needed:
python -m app.cli --check-data           # download Comtrade's code lists, show a few lookups
python -m app.cli --facts-only "export mangoes from India to the United Arab Emirates"

# With the LLM key:
python -m app.cli --questions "export basmati rice to Dubai"     # what /intake would ask
python -m app.cli --product 100630 "export basmati rice to Dubai" # answer it
python -m app.cli "I want to export Alphonso mangoes from India to Dubai"
python -m app.cli --json -v "..."        # Plan JSON; -v logs what the verifier dropped
python -m app.cli -o plan.txt "..."      # save to a file (UTF-8) instead of printing
uvicorn app.main:app --reload            # API on http://localhost:8000 (/docs to try it)
python -m evals.run                      # live test: 30 ideas end to end (see "Live test" below)
```

Frontend, in a second terminal:

```
cd frontend
npm install
npm run dev                              # http://localhost:3000
npm test                                 # helper tests
```

"Sample road" (in the top bar, or "See a sample road" further down the page) works with no backend. Plans from the form need the backend running on `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`; copy `.env.example` to `.env.local` to change it).

### Settings

All settings come from `backend/.env` or the shell; the shell wins. See `backend/.env.example`.

`python -m app.configure` sets the LLM lines for you:
- It creates `.env` from `.env.example` if needed and changes only the LLM lines.
- It asks for the key without showing it, and never prints it.
- It then checks that the key works and that the model is offered.

Edit `.env` by hand for everything else.

| Variable | Default | |
|---|---|---|
| `KAPEXAI_LLM_PROVIDER` | `anthropic` | `openai_compatible` (Groq, Ollama, ...) or `anthropic` (Claude) |
| `KAPEXAI_LLM_BASE_URL` / `KAPEXAI_LLM_API_KEY` | none | for `openai_compatible`, e.g. `https://api.groq.com/openai/v1` |
| `ANTHROPIC_API_KEY` | | Claude credentials, for `anthropic` |
| `COMTRADE_API_KEY` | none | uses Comtrade's subscription endpoint with higher limits; sent as a header, never stored in facts |
| `COMTRADE_DATA_URL` | preview endpoint, or subscription endpoint with a key | Comtrade data endpoint |
| `COMTRADE_REFERENCE_URL` | `https://comtradeapi.un.org/files/v1/app/reference` | where the code lists are downloaded from |
| `KAPEXAI_CACHE_DIR` | `backend/.cache` | where the code lists are cached |
| `KAPEXAI_REFERENCE_TTL_HOURS` | `168` | how long before the code lists are downloaded again |
| `KAPEXAI_MODEL` | `claude-opus-5-5` for Claude; required otherwise | plan generator model |
| `KAPEXAI_READER_MODEL` | same as `KAPEXAI_MODEL` | request reader model |
| `KAPEXAI_MAX_TOKENS` / `KAPEXAI_READER_MAX_TOKENS` | 16000 / 4000 for Claude, 4096 / 2048 otherwise | output limits; free tiers count them against per-minute limits |
| `KAPEXAI_EFFORT` / `KAPEXAI_READER_EFFORT` | `medium` / `low` | Claude only |
| `KAPEXAI_CORS_ORIGINS` | the website on any port of `localhost` or `127.0.0.1` | comma-separated origins allowed to call the API; set it when the website runs elsewhere |

### API

Both endpoints take `{"query": "...", "answers": {...}, "language": "en"}`. `language` is `en` (the default) or `hi`: the questions, the plan and messages are written in it. `answers` is optional, and each field in it is optional:

| field | values |
|---|---|
| `product` | an HS code from the question's options, or `other` |
| `product_query` | the product in the user's own words, to search again |
| `market` | a country key from the options (ISO alpha-3, such as `ARE`), or `not_sure` |
| `direction` | `local`, `national`, `export` or `import` |
| `city` | the user's city or town, for a local business |
| `experience` | `new` or `experienced`: whether the user has run a business like this before (asked by the website) |
| `stage` | `idea` or `selling`: whether it is an idea or the user already makes or sells the product (asked by the website) |

**`POST /intake`** fetches no trade data and writes no plan. It returns:
- `status`: `ready`, `needs_input` or `out_of_scope`
- `message`: the reason, when out of scope
- `understood`: direction (the path), home (always India), product_words (what the user sells, in their words), city, product (key is the HS code) and counterpart; the last two only for export and import
- `questions`: each has an `id` (the `answers` field it fills), a `kind` (`choice` or `text`), `text`, `required`, `options` (value and label) and a `default`

**`POST /plan`** returns `Plan` JSON with status 200. It does not require answers: without them, an unmatched product still gets a plan, with no trade figures. Errors:
- 400: out of scope, with the reason
- 422: a bad query, or an answer that is not in Comtrade's lists
- 503: the LLM or Comtrade's code lists cannot be reached
- 502: no draft survives verification after the retry

**`GET /countries`** returns Comtrade's lists as `reporters` and `partners` (value and label), for changing the market after a plan.

**`POST /ask`** takes `{"plan": <Plan JSON>, "question": "...", "history": [{"question": "...", "answer": "..."}], "language": "hi"}` (history is optional, at most six earlier turns; without `language`, the answer is in the plan's language). It returns `status` (`answered`, `out_of_scope` or `no_answer`) and `answer`, which may hold `{fact_id}` placeholders for the plan's facts. 503 when the LLM cannot be reached.

## Build order

1. Fact + Plan schemas (done)
2. One data fetcher end to end (Comtrade) (done)
3. Planner + one generator (action path) using only fetched facts (done)
4. Verifier (done)
5. Frontend renders Plan JSON (done)
6. Guardrail + questionnaire (done)
7. More frameworks and fetchers
8. Evals: a live test of 30 ideas (done: `backend/evals/`, see "Live test")

## Live test

`python -m evals.run` (from `backend/`, with the LLM key in `.env`) runs the ideas in `evals/ideas.json` through the whole pipeline with the real LLM and UN Comtrade data. They cover the four paths, services, crafts, Hinglish, requests to refuse, and "traps" where a rule is easy to get wrong (onion export curbs, worn-clothing imports, hallmarking).

- For each idea it does what the website does: asks `/intake`, answers its questions as a user would (the first product offered, the idea's own description or market), makes the plan and asks one follow-up question that tempts the model to state a fee, a time, a rule or a ranking.
- It records what the verifier dropped, the LLM calls, and whether the scope, the path and the product code match what `ideas.json` expects.
- Results go to `evals/results/latest.json` (not committed) and a Markdown report next to it, with every plan and answer in full, for a person to read. Code checks numbers, figures and wording; only a reader who knows the rules can catch advice that is wrong in plain words, so the report is meant for that read, ideally by a chartered accountant, customs broker or exporter.
- Ideas already in the results file are skipped. A free tier's daily limit stops the run cleanly (exit code 2); run it again later to go on. `--only id,id` runs some ideas, `--no-ask` skips the questions.

## Frontend

The look is "Lagoon": calm on the eyes, with a little life in it. A deep teal-black page (`#0d191c`) with two soft, still pools of colour behind it; mint (`#7fd8be`) for the brand, links and good news; marigold (`#f2b866`) only for "you, now": your next step, your market's bar, where you are on the road, and the one main button on the home page. Risks are coral (`#ff9e8c`), so a risk never looks like a next step. Headings are Bricolage Grotesque and text is DM Sans, both served from the site itself (`@fontsource-variable`), with no request to a font service. Tokens are at the top of `app/globals.css`; every text colour is at least 5.7:1 on every surface (WCAG AA asks 4.5:1), and the chart's two bar colours pass the colour-blind checks. The printed report keeps a light palette, set at the end of the same file. The logo is a dashed orbit round a marigold dot.

Motion happens once and stops: the page rises in as it opens, the example idea types itself into the empty box, a dot travels from India to the UAE in the picture of routes, the walked part of the road draws itself, and "you are here" pulses three times. Nothing loops. With reduced motion asked for, none of it happens: the example shows in full and the dot sits at the UAE.

The home page: a top bar (How it works, Sample road, My roads, and Start a plan), "Tell us what you want to sell. We'll map the road.", one box with **Map my road**, a few example ideas, and the picture of routes. Below them are "Four calm steps from idea to first sale" and where the figures come from, with **See a sample road**. Once the user starts, the page becomes a conversation instead.

**My roads** keeps every plan a user makes, in their own browser (`lib/roads.ts`, at most 12, the oldest going first, nothing sent anywhere). Each shows its path, when it was saved, the request and how many steps are ticked. **Open** goes back to its report, with its ticks and its questions box; **Remove** deletes it and its ticks.

The website talks to the user in stages, so nobody meets a page of numbers first. A bar across the top shows five stages: **Your idea**, **About you**, **Our take**, **Your steps** and **The numbers** ("What's next" for a plan with no figures). Each stage starts with one line from KapexAI, which gets the focus so keyboard and screen reader users start there.

1. **Your idea.** The landing form sends the query to `POST /intake`. Out of scope: the reason is shown, and nothing else happens.
2. **About you.** The questions come one at a time:
   - `/intake`'s questions first. Where the user sells, and product choices from the official list, are buttons that answer at once. Countries are a dropdown, and a product described again is a text box, both with Continue. The text box also offers "Skip this and plan without trade figures" for a service or anything that does not match.
   - After each round the answers go back to `/intake`, which may ask a follow-up, for example after the product is described again. A "So far" line says what is understood.
   - Then two questions of the website's own: have you done this before (in the words of the path: "Have you exported anything before?"), and is it an idea or do you already make or sell it. They go to `POST /plan` as `experience` and `stage`.
3. **Our take.** The verdict as a badge ("Yes, this can work", "It can work, if…", "This will be hard", "Hard to say yet") and the take in plain words. "Why do you think so?" shows the reasons. No numbers.
4. **Your steps.** One step at a time, after everything it depends on: what to do and why, what to do first, when it is done, and what it needs. Sentences with figures are left out here. Above the step, **the road** shows every step as a stop on a winding road (`components/Road.tsx`, `lib/road.ts`): the ones read so far in mint, this one in marigold with "You are here", the rest dotted. Each stop is a button that goes to that step. Where the road does not fit across (a phone, or a long plan), it runs top to bottom. Each step ends with "Check fees, timings and rules on the official website before you apply or pay", and the report's steps say once that they are general guidance, not legal advice. "See all the steps at once" opens the full report.
5. **The numbers.** At most three, each with a plain sentence (`lib/stages.ts`):
   - the target market, or the biggest buyer or supplier, with its share in words ("about 1 in every 3 dollars of what India earns selling it abroad")
   - whether the market is growing, shrinking or steady, from the total of two years
   - the next two big markets, in case the first one is slow

   Then the source and product code, **See the full report**, **Start again** and the questions box. A local or national plan ends here without numbers, and says why.

**The full report** stays one click away, with "Back to the conversation" above it. **Change** in the report makes a new plan; the answers about the user are kept, so it goes straight to planning. "Sample road" opens the sample at Our take; its take, its numbers and its report each say that its figures are made up.

In the full report:

- **Your road** comes first: the title, the verdict with the take in a sentence, **Save as PDF**, the road with ticked steps and "You are here" at the first step that can start now, and a **Next step** card with what to do first. **Mark as done** ticks it and brings up the next one; **Ask about this step** starts a question with the step's name in the questions box (not for the sample, which has nothing real to ask about).
- Then the plan is laid out as an **advisory report**: a header with who it was prepared for (the request), the date, the path and how many sourced figures it rests on, then numbered sections. **Save as PDF** prints it as a paper report: every step open, sources as footnotes, and the page around the report, its buttons, tabs and questions box left out.
- If the language is switched after a report is made, the report stays as it was written and offers to make it again in the new language.
- **This plan is for** shows the path in one line ("Selling papad in Indore", "Exporting Mangoes (HS 080450) from India to United Arab Emirates"). **Change** edits it (the path, the product in your own words, the city for a local plan, the market from Comtrade's list for a trade plan) and makes a new plan.
- The **summary** comes first, then **Our assessment**: the verdict, its headline, "Why" and "Biggest risks". A call with no figures behind it (local and national plans) says it rests on experience with similar businesses, not on market figures.
- **The market in numbers**: tiles for the total, the change from the previous year and the target market's share (computed from two sourced facts, both cited), and a bar chart of partner countries with the target highlighted. Hover or focus a bar for the exact figure; "Show as table" gives the same data as a table.
- **Your action plan**: a timeline. Click a step's circle to mark it done; the ring in the sticky bar, "Next up" and a "Start here" badge show what can start now. Ticks are saved in this browser only. Click a step's title (or "Open all") to see what to do first, when it is done and what you need.
- Hovering a number shows its exact value, what it measures and its source.
- Steps are grouped into stages by their dependencies. Steps in the same stage can run in parallel.
- **Questions about this report**: suggested questions, or your own, shown as Q and A. Answers link their numbers to the sources like the plan does.
- Each `{fact_id}` placeholder becomes the fact's value, unit and period, shortened for reading ("27 million USD (2025)", the same as `Fact.display()`). Hovering shows the exact figure. It links to a numbered source list with the exact figure (`Fact.exact()`), the source name, URL and retrieval date.
- Framework sections (SWOT and so on) render when the plan has them.
- Insufficient data and disclaimers are always shown.

When the Plan schema changes, update `frontend/lib/types.ts` and rerun `python -m scripts.make_sample_plan` from `backend/`. A backend test fails if the sample no longer matches.

## Known limits

- The Comtrade calls (data and reference files) are tested offline with fixtures in Comtrade's format. They have also been run once against the live API (`--check-data` and `--facts-only`).
- Comtrade's figures stop at six-digit HS codes. A code can be broader than what the user sells: HS 080450 covers all fresh or dried mangoes, guavas and mangosteens, not only Alphonso mangoes. The labels and the plan say so.
- Product search matches words in Comtrade's official descriptions, so trade names that do not appear there (such as "Alphonso" or "papad") rely on the reader or the user naming the product in plain words. When a product's words include one the official list never uses, the search does not pick a product on its other words alone ("lentil papad" is not lentils, "mango pickle" is not fresh mangoes): the user is asked to choose. The reader also suggests an HS code it is sure of; when it agrees with the search's single answer, the product is taken without asking. Otherwise the product finder picks from real codes and the user confirms (without an LLM, the reader's code is offered first among the search's choices). The finder still depends on the model knowing the goods: a product it misjudges is shown as a choice the user can turn down, never taken silently.
- Everyday names for crafts often miss the official wording: "brass statues" finds brass bars and wire, since the list says "statuettes and other ornaments, of base metal"; "incense sticks" and "leather bags" do no better. The user can pick "None of these" and plan without trade figures, or describe the goods in the list's words.
- Small numbers written as words ("get three quotes") pass the verifier on purpose, because they are usually instructions. The prompt forbids stating data that way; the evals (step 8) should measure how often that rule is broken.
- The advice about registrations, documents and agencies is the model's, checked only for the patterns above. It can still be wrong in ways code cannot see (for example, whether an IEC is needed for a service export). A list of these rules checked against the official sites (DGFT, GST, FSSAI, Udyam, APEDA), given to the model as sourced facts, would close most of that gap; the sites cannot be reached from the development environment yet.
- The new wording checks are English only, while Hindi plans are paused.
