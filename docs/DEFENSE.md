# Defense — Kargo Agentic Media Recommender

This document is the source of truth for every design decision in the build. The slide deck (`slides/`) is a curated subset. The README is a quickstart. If a decision isn't justified here, it isn't justified.

## Contents

1. [Problem framing](#1-problem-framing)
2. [Interpreted requirements](#2-interpreted-requirements)
3. [Architecture](#3-architecture)
4. [Design choices](#4-design-choices)
5. [Tradeoffs explicitly accepted](#5-tradeoffs-explicitly-accepted)
6. [Agentic vs. programmatic](#6-agentic-vs-programmatic)
7. [Potential improvements (1 / 3 / 6 weeks)](#7-potential-improvements-1--3--6-weeks)
8. [Limitations & risks](#8-limitations--risks)

---

## 1. Problem framing

A media strategist's day is dominated by translation. A client sends a brief — usually a few sentences of prose, sometimes a long Slack message, occasionally a slide — and the strategist's job is to convert that prose into a concrete plan: which Kargo product, which inventory pool, what the expected delivery looks like, why this is the right pick and not one of the obvious alternatives. The actual reasoning isn't hard. The data lives in a handful of tables — a product catalog with CPMs, a campaign-history pool the team uses for benchmarks, and an inventory forecast. The math is arithmetic: impressions = budget ÷ CPM × 1000, viable iff the available inventory (suitably risk-adjusted) covers the goal, ranked by whichever KPI the client cares about. A senior strategist can do this in their head for a familiar vertical.

The bottleneck is volume × variation. A team handling dozens of briefs a week pays the same translation cost on every one. Worse, the *phrasing* of briefs varies wildly: one client writes "we need eyeballs and we don't care which format," another writes "viewability above all else, attention is the new currency," a third writes "what's our best click product in EMEA, $40K, by Friday." The strategist's brain handles the synonymy effortlessly; a structured form would force the client to translate their language into the system's, which is exactly the work the strategist is paid to absorb. So the bottleneck is real, and it's at the seam between unstructured natural language and structured decision logic.

A "good" assistant for this problem has three properties, in priority order:

1. **Fast.** A strategist evaluating a pitch can't wait 30 seconds for a recommendation. Sub-three-second end-to-end is the target.
2. **Defensible.** Every number the system shows — benchmark CTR, risk-adjusted inventory, the gap to the goal — has to be reproducible from the source data with a one-line explanation. If the strategist can't explain the pick to the client, the system has failed.
3. **Auditable.** The strategist must be able to see *why* a product was picked or rejected, not just *that* it was. This rules out a system where an LLM ranks options in a single inscrutable forward pass.

The build that follows is shaped by those three properties. Everything else — the LangGraph choice, the LLM boundary, the bundle logic, the model selection — falls out of "fast, defensible, auditable, on top of free-text input."

## 2. Interpreted requirements

The spec is short and a few things are ambiguous. This section pins down what we read into it.

**What the spec says explicitly.** Parse a client brief, ask clarifying questions if required slots are missing, compute benchmarks from `campaign_history.csv`, estimate impressions from budget and CPM, check inventory from `inventory_forecaster.csv`, rank viable products by the requested KPI, return a recommendation with rationale and rejected alternatives. Required slots are vertical, primary KPI, geo, and budget; advertiser name and an explicit impression goal are optional. The sample briefs include two with missing required fields (#6 has no vertical, #7 has no KPI), which is the trigger for the clarification loop.

**What we're inferring.**

- **`inventory_risk` is a confidence score, not a probability of failure.** The forecaster CSV has `inventory_risk` ∈ [0.72, 0.94]. The name is misleading — "risk" usually trends toward 1.0 meaning *more* risk, but here higher = more confident. We took the spec at face value and treat it as a multiplier on `available_imps`. (See §4 for the alternative-handling discussion.)
- **Benchmarks are geo-agnostic because the data is.** `campaign_history.csv` has columns `(product_id, vertical, impressions, clicks, viewable_impressions)` — no geo dimension. We compute benchmarks per `(product, vertical)` and reuse the same benchmark for any geo. A future improvement would re-cut benchmarks by geo if we had the data, but inventing a geo dimension would be worse than the geo-blind baseline.
- **"Impressions" in the brief means total delivered impressions, not unique reach.** `estimate_impressions = int(budget / cpm * 1000)` is the standard CPM formula. When a client specifies an `impression_goal`, that becomes the required floor; otherwise `required_imps = estimated_impressions` (the budget itself implies the goal).
- **Verticals and geos are closed enums.** The spec's five verticals (Retail, Finance, Travel, QSR, Entertainment) and three geos (US, EMEA, APAC) are exhaustive — if a brief implies something outside that set, the parser returns `None` for that slot and the clarification loop fires. We do not silently coerce "fast-casual" → QSR or "Europe" → EMEA; we ask.
- **The clarification loop is single-question, single-slot when convenient, multi-slot acceptable.** If both vertical and KPI are missing, we ask one combined polite question rather than two. This matters for UX: clients aren't patient enough for ping-pong.

**What we are explicitly not building.**

- **No time dimension on inventory.** `inventory_forecaster.csv` is a single snapshot. We treat `available_imps` as the absolute pool, not a function of flight dates. A real product would scope this to a flight window.
- **No multi-turn brief revision.** Once a `Recommendation` is rendered, "what if the budget were $50K instead?" requires a new session. The state model doesn't carry a "revise" intent.
- **No DB-backed sessions.** The in-memory `SessionStore` is a `dict[str, GraphState]` in the FastAPI process. A second process or a restart loses state. Acceptable for a single-node demo; called out in §8 as a real limitation.
- **No model fallback.** If Anthropic's API is down, the parse and compose calls fail and the user sees an error. No Bedrock failover, no caching of LLM outputs.
- **No PII handling, no auth, no rate limiting.** The endpoint is open. The case study is a local demo.

## 3. Architecture

The user-visible flow is a chat: the strategist types a brief, the assistant either asks a clarifying question or returns a `RecommendationCard`. Underneath, that single endpoint runs the brief through a LangGraph `StateGraph` whose nodes alternate between LLM calls (at the seams) and deterministic Python (at the core).

```mermaid
flowchart TD
    User[/"Media strategist<br/>(free-text brief)"/]
    UI["React chat UI<br/>(Vite + TS + Tailwind)"]
    API["FastAPI POST /chat<br/>+ in-memory SessionStore"]

    User -->|"types brief"| UI
    UI -->|"HTTP JSON"| API
    API -->|"invoke(GraphState)"| Parse

    subgraph LG ["LangGraph StateGraph"]
        direction TB
        Parse["parse_brief<br/>Claude tool-use<br/>(Sonnet 4.6)"]
        Needs{"missing_required<br/>empty?"}
        Ask["ask_followup<br/>Claude<br/>(Haiku 4.5)"]
        Bench["compute_benchmarks<br/>pandas (sum/sum)"]
        Est["estimate_impressions<br/>budget / cpm * 1000"]
        Inv["check_inventory<br/>pandas lookup"]
        Rank["rank_and_bundle<br/>filter + sort + bundle"]
        Compose["compose_rationale<br/>Claude<br/>(Sonnet 4.6)"]

        Parse --> Needs
        Needs -->|no| Bench
        Needs -->|yes| Ask
        Ask -->|"loop: wait for user reply,<br/>re-parse, re-check"| Parse
        Bench --> Est --> Inv --> Rank --> Compose
    end

    Compose -->|"Recommendation"| API
    API -->|"ChatResponse JSON"| UI
    UI -->|"<RecommendationCard>"| User

    subgraph Data ["pandas (loaded at import)"]
        direction LR
        PC[("product_catalog.csv<br/>6 rows")]
        CH[("campaign_history.csv<br/>1,200 rows")]
        IF[("inventory_forecaster.csv<br/>90 rows")]
    end

    Bench -. "(product, vertical)" .-> CH
    Inv -. "(product, vertical, geo)" .-> IF
    Est -. "cpm" .-> PC
    Rank -. "product_name" .-> PC

    classDef llm fill:#fce7f3,stroke:#be185d,color:#831843,stroke-width:2px;
    classDef det fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a,stroke-width:2px;
    classDef edge fill:#f1f5f9,stroke:#475569,color:#0f172a;
    classDef data fill:#ecfdf5,stroke:#047857,color:#064e3b;

    class Parse,Ask,Compose llm;
    class Bench,Est,Inv,Rank det;
    class API,UI,Needs edge;
    class PC,CH,IF data;
```

**Walking through one happy-path turn (brief #1: "Acme Shoes is a Retail advertiser running in the US with a $30,000 budget. They care most about click-through rate").**

1. The React UI sends `{session_id, message}` to `POST /chat`.
2. FastAPI looks up or creates a `GraphState` for the session and calls `graph.invoke(state)`.
3. `parse_brief` runs Claude Sonnet 4.6 with a tool-use schema matching `ClientBrief`. The system prompt + enum reminder is prompt-cached (one ~400-token cached block, see §4 for why). Returns `ClientBrief(advertiser="Acme Shoes", vertical="Retail", primary_kpi="ctr", geo="US", budget_usd=30000)`.
4. The conditional edge inspects `brief.missing_required()` — empty list — so we route to `compute_benchmarks`.
5. `compute_benchmarks` iterates all six products, calling `compute_benchmark(product_id, "Retail")` on each. Each call does a pandas filter on `campaign_history.csv`, sums clicks / sums impressions, returns a `ProductBenchmark`.
6. `estimate_impressions` computes `int(30000 / cpm * 1000)` per product and stages a `Candidate`.
7. `check_inventory` looks up `(product, "Retail", "US")` in `inventory_forecaster.csv`, attaches `available_imps` and `inventory_risk`.
8. `rank_and_bundle` filters by `risk_adjusted_imps = int(available_imps * inventory_risk) >= required_imps`, sorts viable candidates DESC by CTR, returns the top pick as `selected` and the next-N as `rejected` (with `rejection_reason`).
9. `compose_rationale` runs Claude Sonnet 4.6 with the structured `Recommendation` (minus rationale) as input; returns 3–5 sentences of prose explaining why this product won and what was given up.
10. The graph returns `Recommendation` to FastAPI, which responds with `ChatResponse(content=..., recommendation=...)`. The React client renders a `RecommendationCard`.

**The LLM-vs-deterministic boundary** is the single most important property of this design and gets its own diagram:

```mermaid
flowchart LR
    subgraph LLM ["LLM (Claude API) — natural-language seams"]
        direction TB
        L1["parse_brief<br/>text → ClientBrief<br/>(Sonnet 4.6, tool-use,<br/>prompt-cached)"]
        L2["ask_followup<br/>missing-slots → question<br/>(Haiku 4.5)"]
        L3["compose_rationale<br/>Recommendation → prose<br/>(Sonnet 4.6)"]
    end

    subgraph DET ["Deterministic Python — auditable core"]
        direction TB
        D1["compute_benchmark<br/>volume-weighted sum/sum"]
        D2["estimate_impressions<br/>budget / cpm * 1000"]
        D3["check_inventory<br/>pandas lookup"]
        D4["rank_and_select<br/>filter by viable, sort by KPI,<br/>bundle ≤3 if scale forces it"]
    end

    Input[/"free-text<br/>brief"/] --> L1
    L1 -- "ClientBrief<br/>(structured)" --> D1
    L1 -. "missing slots" .-> L2
    L2 -- "follow-up Q" --> User2[/"user reply"/]
    User2 --> L1

    D1 --> D2 --> D3 --> D4
    D4 -- "Recommendation<br/>(structured, sans rationale)" --> L3
    L3 --> Output[/"rationale<br/>prose"/]

    classDef llm fill:#fce7f3,stroke:#be185d,color:#831843,stroke-width:2px;
    classDef det fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a,stroke-width:2px;

    class L1,L2,L3 llm;
    class D1,D2,D3,D4 det;
```

Pink nodes touch natural language; blue nodes touch numbers. The pick is made in blue and *narrated* in pink. The LLM never sees the candidate list and decides which one to take — by the time the LLM is asked to compose prose, the structured `Recommendation` is already final. This is the property that makes the recommendation defensible.

**Data flow.** Three CSVs are loaded into pandas DataFrames at module import (in `src/data_loader.py`) and held for the process lifetime. Lookups are small (`product_catalog` has 6 rows, `inventory_forecaster` has 90, `campaign_history` has 1,200) so we don't index — `df[(df.product_id == X) & (df.vertical == Y)]` is fast enough. State flows as pydantic models (`ClientBrief`, `Candidate`, `Recommendation`); the LangGraph `GraphState` is a TypedDict that accumulates these plus the message history and the flag set.

## 4. Design choices

Each subsection: the decision, the alternatives considered, why we picked this one, what we give up.

### 4.1 `inventory_risk` handling — confidence multiplier

**Decision.** A product is viable iff `int(available_imps * inventory_risk) >= required_imps`. We attach a `low_inventory_confidence` flag when `inventory_risk < 0.80`.

**Alternatives.**
- *Hard threshold.* Reject any product whose `inventory_risk` falls below some cutoff (e.g. 0.85). Simple, but throws away usable supply at the margin: a product with risk 0.84 and 2× the impressions of its competitors gets disqualified even though its risk-adjusted pool comfortably covers the goal.
- *Hybrid.* Reject below a floor (say 0.70), multiply above it. Adds a parameter without a principled way to set the floor; the data ranges 0.72 to 0.94, so a floor at 0.70 admits everything anyway, and a floor at 0.80 is a hard threshold with a smaller name.
- *Ignore `inventory_risk` entirely.* The simplest. But the data is right there — refusing to use a confidence signal because we don't know how to use it well is worse than using it conservatively.

**Why the multiplier.** Three reasons. First, it degrades gracefully — a product at 0.95 confidence is barely penalized (5% derate), a product at 0.72 is meaningfully derated (28% derate), in line with how a strategist would discount the forecast in their head. Second, it preserves the original number: the `Candidate` object carries both `available_imps` and `risk_adjusted_imps`, so the strategist can see the gap and reason about whether to push back on the forecast. Third, the spec defines `inventory_risk` as a 0–1 score; multiplying is the principled interpretation of that.

**What we give up.** A floor would catch the pathological case where `inventory_risk` is so low (say 0.30) that the forecast itself is unreliable — multiplication then over-counts. The data doesn't have any rows that low (min is 0.72), so it's not currently a problem, but in production we'd want both: multiply *and* flag below 0.70.

### 4.2 Benchmark aggregation — volume-weighted (sum/sum)

**Decision.** Per `(product, vertical)` cell, `ctr = sum(clicks) / sum(impressions)` and `in_view_rate = sum(viewable_impressions) / sum(impressions)`. Pool all 40 line items, divide pooled metrics, return one number per cell.

**Alternatives.**
- *Per-row average.* Compute CTR row-by-row, then average. Sounds intuitive ("average performance across campaigns") but is statistically wrong for ratios. A 50-impression line item with 2 clicks (4% CTR) gets the same weight as a 500,000-impression line item with 1,500 clicks (0.3% CTR). The 4% pulls the mean up despite reflecting almost no signal.
- *Median.* Robust to outliers but discards volume — a campaign that bought 10× the impressions counts the same as one that bought 1×.
- *Weighted average over the row CTRs.* Mathematically equivalent to sum/sum, but expressed in a way that obscures it. We pick the simpler form.

**Why sum/sum.** It's the maximum-likelihood estimate of the underlying click probability under any reasonable model. It correctly weights small line items as low-confidence and large ones as high-confidence. It's also the form a strategist would write on the back of a napkin.

**What we give up.** A single number per cell loses the variance — a 2% CTR with std-dev 0.5% is a different recommendation than a 2% CTR with std-dev 3%. We could surface `total_impressions_pool` as a confidence proxy in the UI (and we do — it's on the `ProductBenchmark` model) but we don't currently show it. A future revision would add a confidence interval to the benchmark and use it in ranking ties.

### 4.3 Bundling policy — single first, bundle only when scale forces it

**Decision.** Recommend a single product by default. Only assemble a bundle (≤3 KPI-ranked viable products) when no single product clears `required_imps`. Surface the flag `bundled_for_scale` when bundling.

**Alternatives.**
- *Always bundle.* Spread the budget across the top-3 KPI performers. Easier to "win" the impression goal, but it erodes the most useful thing a recommender can do: tell the strategist which single product to lead with. If the recommender bundles by default, the strategist still has to do the work of picking the lead.
- *Bundle when KPIs are close.* Bundle if the top-2 are within 5% of each other. Adds a parameter that needs eval data to set, and confuses the user — "why did you bundle this time but not last time?"

**Why single-first.** The strategist's mental model is "what's the right product for this client?" A single answer respects that model. Bundling is the escape hatch when the math forces it, and we make that explicit with the `bundled_for_scale` flag so the strategist understands the bundle isn't a preference — it's a constraint.

**What we give up.** When the top-2 KPIs are genuinely tied, we make a coin-flip pick on inventory or alphabetical order. A "consider also X" surface would be useful for that case. We do partially address it by returning the rejected alternatives with their KPI deltas in the `rejected` list — the strategist can see the gap is small and pivot.

### 4.4 LLM boundary — LLM at the seams, deterministic at the core

**Decision.** Claude does three things: parse free-text to structured `ClientBrief`, write the follow-up question, write the rationale prose. Python does everything else: benchmark math, impression math, inventory check, viability test, ranking, bundle assembly.

**Alternatives.**
- *LLM-orchestrated.* The LLM is a top-level agent that calls each tool (`compute_benchmark`, `estimate_impressions`, ...) via function-calling and decides when it has enough information to recommend. Strict superset of what we built — and also strictly worse for this problem. The "decide when you have enough information" step is exactly the routing logic that LangGraph's conditional edge expresses in 5 lines of Python; pushing it into the LLM makes it stochastic and hard to test. Auditability suffers — you have to trust the LLM read the inventory output correctly.
- *Pure rules.* No LLM at all. The user fills a structured form (vertical/KPI/geo/budget pickers), the system runs the deterministic pipeline, returns the recommendation. We lose two things: natural-language input (the whole point) and natural-language rationale (the strategist would have to write that themselves). Auditability is maximal but UX is worse than a spreadsheet.
- *LLM-with-tools, deterministic ranking.* The LLM parses the brief and asks for follow-ups, the deterministic pipeline ranks, the LLM writes the rationale. This is what we built. It's the local optimum on the (auditability, UX, cost) frontier.

**Why this boundary.** Three reasons. (1) **Auditability.** Every number in the recommendation has a provenance you can run with a calculator. The LLM never picks. (2) **Cost.** Three LLM calls per recommendation turn (parse + maybe follow-up + compose) is much cheaper than an agent loop with N tool-calls. With prompt caching on parse, we're ~$0.01/turn (see §5). (3) **Latency.** Two Sonnet calls round-trip in ~1.5–2s. An agent loop with 4 tool-calls is 4× that.

**What we give up.** Flexibility for genuinely novel requests. If a strategist asks "what if I split this across vertical-specific products and weight by CTR variance?" the system has no answer — there's no graph node for it. An LLM-orchestrated build could in principle make something up. We think that flexibility-for-unpredictability tradeoff is the wrong one for a media-recommendation tool, where the strategist's job is to defend the pick to the client.

### 4.5 Framework — LangGraph

**Decision.** LangGraph (`StateGraph`) for orchestration.

**Alternatives.**
- *LangChain.* The general-purpose chain abstraction. Heavier for this use case — we don't need agents, memory, or document loaders. Most of LangChain's machinery is dead weight here.
- *PydanticAI.* Newer, lighter, type-safe. Genuinely attractive for the parse step (it's basically tool-use done right). Doesn't currently have a first-class graph abstraction for the conditional-edge / clarification-loop pattern. If we were greenfielding pure parse + compose with no clarification, we'd consider it.
- *Hand-rolled.* A few `if/else` branches and a `while` loop. Works for now but doesn't compose — adding observability, persistence, parallelism, retries means rebuilding it. The LangGraph abstractions are the right shape for those when we want them.

**Why LangGraph.** The explicit `StateGraph` + conditional edges express exactly what the clarification loop needs: a graph node that routes based on `brief.missing_required()`, looping back through `parse_brief` after each user reply. The `GraphState` TypedDict is also the right place to accumulate the message history and the `flags` list. We don't currently use LangGraph's checkpointing, but it's there when we want persistence.

**What we give up.** A dependency on a still-evolving library. The API has churned in the past year, and we may need to pin and migrate. Worth it for the orchestration clarity.

### 4.6 Model choice — Sonnet 4.6 for parse + compose, Haiku 4.5 for follow-ups

**Decision.**
- `parse_brief` → `claude-sonnet-4-6` with tool-use, prompt-cached system message + enum reminder.
- `ask_followup` → `claude-haiku-4-5-20251001`.
- `compose_rationale` → `claude-sonnet-4-6`.

**Alternatives.**
- *Opus 4.7 for everything.* Best reasoning quality, but ~5× the cost of Sonnet for marginal accuracy improvement on a tool-use task with a constrained schema. Not justified.
- *Pure Haiku.* Cheap and fast. We tested early on; Haiku's parse accuracy on the more elliptical briefs (#6, #7) is meaningfully lower than Sonnet's — it occasionally hallucinates a vertical from context cues, which is the failure mode we most want to avoid. Compose prose with Haiku reads thin compared to Sonnet's.
- *GPT-4o or Gemini for parse.* Not a strict no, but the case study explicitly stipulates Anthropic. Also: tool-use with a strict schema is one of the things Claude is best at, so we're using a model class on its strongest task.

**Why this split.** Parse and compose are the two places where accuracy and tone matter — Sonnet's the right model. Follow-up questions are short, low-stakes, latency-sensitive (the strategist is waiting), and Haiku is ~4× cheaper and ~3× faster. The split also limits cost concentration: even if we get a clarification loop with 3 turns, the marginal cost is dominated by the one Sonnet parse, not the three Haiku follow-ups.

**What we give up.** A small accuracy hit on follow-up phrasing when the missing slots are complex (e.g. both vertical and KPI). Mitigated by the fact that follow-up wording isn't load-bearing — the strategist reads it and answers.

### 4.7 UI — React + Vite + Tailwind

**Decision.** Vite + React + TypeScript + Tailwind. Single chat view, `<RecommendationCard>` component for the structured recommendation.

**Alternatives.**
- *Streamlit.* Fastest to build, ugliest to ship. Streamlit's reactivity model fights the chat UX (full rerun on every message). The `RecommendationCard` would be a stack of `st.dataframe` and `st.expander` calls — functional but visually flat. We keep a Streamlit version (`streamlit_app.py`) as a fallback / second-eyes demo.
- *Gradio.* Designed for ML demos; chat support is fine. Same visual flatness as Streamlit, with a less flexible component model for the recommendation card.
- *Next.js.* Overkill. We don't need routing, server-side rendering, or auth. Vite is half the surface area.

**Why React+Vite.** The recommendation card is the part of the UI that actually matters — interpreted brief on top, top pick with its benchmarks and risk-adjusted impressions, rejected alternatives in an accordion with rejection reasons, rationale prose at the bottom. That's a real component, and React gives us the right primitives to compose it. Vite's dev loop is fast and the production bundle is small.

**What we give up.** A 30-second Streamlit prototype. We pay an upfront cost in scaffolding for a UI that looks good in a demo.

### 4.8 State — in-memory, keyed by `session_id`

**Decision.** `SessionStore: dict[str, GraphState]` lives in the FastAPI process. State is the LangGraph checkpoint dict plus the message history.

**Alternatives.**
- *Redis.* Real persistence, multi-process safe. Needed once we have more than one server. Not needed for a single-node demo.
- *SQLite.* Same story, lower ops cost than Redis. Same answer: not needed yet.

**Why in-memory.** A single-process demo doesn't have multi-process state. Adding Redis would mean adding a service to docker-compose, a connection string to `.env`, a serialization layer for `GraphState`, and operational complexity that buys us nothing for the demo. Called out clearly in §8 — restart loses state.

**What we give up.** Horizontal scale, restart safety, cross-process state sharing. All real production needs that don't matter for a case study.

### 4.9 Streaming — off in v1

**Decision.** Non-streaming. The endpoint returns a single `ChatResponse` per request.

**Alternatives.**
- *SSE on every node.* Stream each node's progress to the UI. Nice for the perception of speed.
- *SSE on `compose_rationale` only.* Stream just the rationale prose token-by-token. Smaller change, similar perceived benefit.

**Why off.** Streaming triples the implementation surface: server-sent events on the FastAPI side, a streaming client on the React side, and a careful state model so the `RecommendationCard` renders intermediate states without flicker. Worth it eventually — it's the first thing in the 1-week improvements list (§7) — but not v1. The full-graph end-to-end is ~2s; the perceptual win from streaming is marginal at that latency.

**What we give up.** Better perceived latency. The strategist sees a spinner for two seconds instead of watching the rationale render.

## 5. Tradeoffs explicitly accepted

These are the things we are knowingly doing badly because the cost of doing them well is higher than the case-study benefit.

**Cost per recommendation turn.** Sonnet 4.6 is ~$3 per million input tokens and ~$15 per million output tokens; cached input reads ~$0.30/MTok. Haiku 4.5 is ~$1 / $5 per MTok.

| Call | Model | Input tokens | Output tokens | $ (post-cache) |
|---|---|---|---|---|
| `parse_brief` | Sonnet 4.6 | ~100 fresh + ~400 cached | ~200 | $0.003 |
| `compose_rationale` | Sonnet 4.6 | ~800 | ~300 | $0.007 |
| **Recommendation turn total** | | | | **~$0.010** |
| `ask_followup` (per clarification turn) | Haiku 4.5 | ~150 | ~50 | $0.0004 |

For the 7 sample briefs (5 happy + 2 clarification-loops of 1 turn each), the total cost is ~$0.072. At 100 briefs/day, ~$1/day. The cost is not the binding constraint.

**Latency floor.** Each Sonnet call round-trips in ~1–1.5s depending on output length. Two Sonnet calls per recommendation = ~2–3s. The deterministic nodes are <50ms total (small pandas filters on tiny DataFrames). Haiku follow-ups are ~400ms. We cannot get below ~2s for a fresh recommendation without streaming, and we accept that.

**Brittleness to out-of-distribution briefs.** The parser is trained-and-prompted to extract from briefs that look like the seven samples — short prose with named entities and standard ad jargon. A brief written as a paragraph of marketing copy, or in a language other than English, or with non-standard product names, will degrade. The graceful failure mode is `missing_required()` returning a non-empty list and the clarification loop firing — the bad failure mode is hallucinated slot values, which we partially defend against with the strict enum schema in tool-use (the LLM cannot return a vertical that isn't in the enum, only `None`).

**Geo-blind benchmarks.** Since `campaign_history.csv` has no geo column, our CTR and in-view-rate benchmarks are pooled across geos. A Retail Display Plus campaign in the US could plausibly perform very differently from one in APAC; we don't know, and we don't pretend to. The geo dimension *does* affect the inventory check, so the recommendation isn't fully geo-blind — but the KPI ranking is.

**No time dimension on inventory.** `inventory_forecaster.csv` is a snapshot. We don't model flight dates, seasonality, or pacing. A real product needs that.

## 6. Agentic vs. programmatic

Side-by-side comparison for *this problem*, not a generic AI essay.

| | Agentic (this build) | Programmatic (pure rules + structured form) |
|---|---|---|
| **Free-text input** | Yes, via Claude parse | No, requires a structured form |
| **Handles missing info** | Yes, clarification loop asks for it | Forces it via required form fields |
| **Determinism of pick** | Bounded — LLM only at boundaries; ranking is deterministic | Full |
| **Auditability of pick** | High — every number is reproducible | High |
| **Cost per recommendation** | ~$0.01 (3 Claude calls, cached) | Compute only (sub-cent) |
| **Latency** | ~2–3s (LLM-bound) | Sub-second |
| **Extensibility (new products)** | Edit catalog; maybe extend prompts | Edit catalog only |
| **Extensibility (new KPIs)** | Edit catalog + schema + ranking logic | Edit catalog + schema + ranking logic |
| **Handles novel brief phrasing** | Yes — Claude generalizes | No — breaks on synonyms or jargon outside the form |
| **Handles ambiguous input** | Asks a clarifying question | Form rejects until valid; user retries |
| **Failure mode** | Hallucinated slot values (mitigated by strict enum tool-use) | Hard rejection / form error |
| **Time to build** | ~1 week | ~3 days |
| **Time to debug a bad pick** | Trace the deterministic core; the LLM didn't pick | Trace the deterministic core |

**The takeaway.** The agentic build pays a real cost — three Claude calls per turn, two extra seconds of latency, a small surface of LLM-induced flakiness — in exchange for accepting unstructured English input from the user. The deterministic build is faster, cheaper, and slightly more reliable, but it pushes the translation work back onto the strategist — and the translation work *is the bottleneck the system exists to remove*.

**Agentic at the seams, deterministic at the core is the right tradeoff for this problem** because the input is unstructured English (so we need an LLM at the front and back) but the decision logic is auditable arithmetic (so the middle has to be Python). A system that put the LLM in the middle would be cheaper to build than the deterministic core, but it would hand the strategist a recommendation they cannot defend to the client. A system that put rules at the seams would force the client to translate their brief into Kargo's schema, which is exactly the work we're trying to do for them.

## 7. Potential improvements (1 / 3 / 6 weeks)

### 1 week
- **SSE streaming.** Stream `compose_rationale` token-by-token; the recommendation card pops in early with rationale rendering as it arrives. Cuts perceived latency by ~half.
- **Eval harness over a labeled brief set.** Generate 30–50 synthetic briefs with hand-labeled expected (vertical, KPI, geo, budget) tuples. Run on every prompt edit; catch parse regressions before they ship. Same harness can score the rationale against a 1–5 rubric using an LLM-as-judge.
- **Cost & latency observability.** Per-turn dashboards: tokens in/out per model, cache hit rate, time per node, p50/p95 end-to-end latency. Build with whatever the team uses (LangSmith, OTLP, or a couple of Prometheus counters).

### 3 weeks
- **Time-dimensioned inventory.** Add `flight_start`, `flight_end` to the inventory forecaster; have `check_inventory` scope to the requested window. The `Recommendation` then carries a delivery curve, not just a number.
- **Geo-aware benchmarks.** If we can get geo into `campaign_history.csv` (even coarse: US vs. INT), re-cut benchmarks by `(product, vertical, geo_bucket)`. Today's geo-blind benchmark is the biggest gap in the recommendation quality.
- **Bundle budget allocation.** Today when we bundle, we split impressions across the top-3 KPI performers but don't allocate budget intelligently. Add a small optimization step: given the bundle, allocate budget to maximize KPI subject to inventory constraints. Could be LP or just gradient descent on a small objective.

### 6 weeks
- **Retrieval over a real product catalog.** Replace the in-memory 6-product catalog with a real product index (BM25 + dense retrieval). `parse_brief` retrieves candidate products by description match before the deterministic ranking; lets us scale to dozens of products without prompt bloat.
- **Multi-turn brief revision.** "What if the budget were $50K?" / "Show me what changes if we drop QSR." Carry the prior `Recommendation` in state; expose a `revise_brief` node that mutates the `ClientBrief` and re-runs from `compute_benchmarks`.
- **LangSmith tracing in prod.** Full trace per turn — every node input/output, every Claude call with tokens, every cache hit. Pay for it. Worth it once you're debugging real user sessions.

## 8. Limitations & risks

- **Hallucinated parsing on adversarial briefs.** A brief like "Acme Bank does shoes in Tokyo" can confuse the parser into picking `Finance` (because of "Bank") when `Retail` is more likely. Mitigation today: strict enum schema in tool-use (the parser can't invent a vertical), plus the clarification loop firing when slots are `None`. Mitigation tomorrow: golden-file regression tests over a labeled adversarial set.
- **Single-process state.** `SessionStore` is an in-process `dict`. A restart loses all sessions; a second worker doesn't see the first worker's sessions. Acceptable for a single-node demo; not acceptable for production. Migrate to Redis or SQLite as soon as we have a second deployment.
- **No auth, no rate limiting.** The `/chat` endpoint is open. Anyone with the URL can drive Claude calls on our API key. For a public demo, add at minimum an API key check and a per-IP rate limit.
- **No PII handling.** Briefs could contain advertiser names, internal codenames, or budget figures the client considers confidential. We log nothing today, but we don't redact either. Production needs a policy.
- **No model fallback.** If Anthropic's API is down or rate-limits us, `parse_brief` and `compose_rationale` fail. We surface the error to the UI but don't fail over. Bedrock or a second region would help; we don't currently have either.
- **No retry / backoff on Anthropic calls.** Transient 5xx from the API will fail the turn. Adding exponential backoff with jitter is a few-line change but isn't done today.
- **Cost is unbounded per session.** A user who keeps the conversation going indefinitely (or runs a script against the endpoint) can run the cost arbitrarily high. Per-session token budgets are the right mitigation; not implemented today.
- **The case-study data is tiny.** Benchmarks are computed over 40 line items per cell. In production with a long-tail of campaigns, the deterministic core scales fine, but the prompt-cached product-catalog snippet won't — we'd need retrieval (see §7).
