---
marp: true
theme: default
paginate: true
size: 16:9
style: |
  section { font-family: 'Inter', system-ui, sans-serif; padding: 56px 64px; }
  h1 { color: #0f172a; font-size: 2.2em; margin-bottom: 0.2em; }
  h2 { color: #0f172a; font-size: 1.5em; margin-bottom: 0.3em; }
  h3 { color: #1d4ed8; font-size: 1.1em; margin-top: 0.6em; margin-bottom: 0.2em; }
  blockquote { border-left: 4px solid #be185d; padding-left: 14px; color: #831843; font-style: italic; }
  table { font-size: 0.78em; border-collapse: collapse; width: 100%; }
  th, td { border: 1px solid #cbd5e1; padding: 6px 10px; text-align: left; }
  th { background: #f1f5f9; }
  code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; }
  .llm { color: #be185d; font-weight: 600; }
  .det { color: #1d4ed8; font-weight: 600; }
  .footnote { font-size: 0.7em; color: #64748b; margin-top: 1em; }
---

<!-- _class: lead -->

# Kargo Media Recommender

### A free-text → structured-pick assistant

**Jeff Zhan** · AI Engineer case study · May 2026

Stack: LangGraph · Claude Sonnet 4.6 / Haiku 4.5 · FastAPI · React

---

# The bottleneck is translation

A media strategist's day is dominated by turning a client brief —
prose, Slack message, slide — into a concrete plan:

- which Kargo product
- what the expected delivery looks like
- why this is the right pick, not one of the obvious alternatives

The math is arithmetic. **The bottleneck is volume × variation in how briefs are phrased.**

> "Good" means **fast** (< 3s), **defensible** (every number reproducible), **auditable** (you can trace why a product was picked or rejected).

---

# Architecture

![w:1050](../docs/architecture-overview.png)

<!--
Speaker note: this slide uses the LangGraph node diagram from docs/architecture.md.
If the PNG isn't rendered, the Mermaid source is in docs/architecture.md and renders
inline on GitHub. The pink nodes are Claude calls (parse, follow-up, compose). The
blue nodes are pure-Python tools (benchmark, estimate, inventory, rank+bundle). One
conditional edge: brief.missing_required() routes to ask_followup, else continues
to the deterministic pipeline.
-->

LangGraph `StateGraph` · <span class="llm">3 LLM nodes</span> at the seams · <span class="det">4 deterministic nodes</span> at the core · 3 CSVs loaded at import

---

# LLM at the seams, deterministic at the core

<div style="display:flex;gap:32px;">
<div style="flex:1;background:#fce7f3;padding:18px;border-radius:8px;border:2px solid #be185d;">
<h3 style="color:#831843;margin-top:0;">LLM (Claude) — language</h3>

- <span class="llm">parse_brief</span> · Sonnet 4.6, tool-use
- <span class="llm">ask_followup</span> · Haiku 4.5
- <span class="llm">compose_rationale</span> · Sonnet 4.6

Natural-language interface.
**Never picks the product.**
</div>

<div style="flex:1;background:#dbeafe;padding:18px;border-radius:8px;border:2px solid #1d4ed8;">
<h3 style="color:#1e3a8a;margin-top:0;">Python — numbers</h3>

- <span class="det">compute_benchmark</span> · sum/sum
- <span class="det">estimate_impressions</span> · budget/cpm·1000
- <span class="det">check_inventory</span> · pandas lookup
- <span class="det">rank_and_select</span> · filter + sort + bundle

Auditable arithmetic.
**Decides the pick.**
</div>
</div>

> The recommendation is **made** in blue and **narrated** in pink. This is the single most important property of the design.

---

# Design choice — `inventory_risk` as confidence multiplier

**Decision.** `viable iff int(available_imps × inventory_risk) ≥ required_imps`.
Flag `low_inventory_confidence` when `inventory_risk < 0.80`.

| Alternative | Why we didn't pick it |
|---|---|
| Hard threshold (cutoff at e.g. 0.85) | Throws away usable supply at the margin |
| Hybrid (floor + multiplier) | Adds a parameter without a principled way to set it |
| Ignore `inventory_risk` | Refuses a useful signal because we don't know how to use it perfectly |

**Why a multiplier.** Degrades gracefully (0.95 barely penalized, 0.72 meaningfully derated), preserves the raw number so the strategist sees the gap, matches the spec's "0–1 confidence score" framing.

**What we give up.** A floor that catches genuinely-unreliable forecasts (no rows below 0.72 today, so not yet a problem).

---

# Design choice — volume-weighted benchmarks

**Decision.** Per `(product, vertical)`, `ctr = Σ clicks / Σ impressions`. Pool the 40 line items, divide pooled metrics. **Not** per-row averaged.

| Alternative | Why we didn't pick it |
|---|---|
| Per-row average | Over-weights tiny line items — a 50-imp campaign with 2 clicks (4% CTR) counts as much as a 500K-imp campaign with 0.3% CTR |
| Median CTR | Robust to outliers but discards volume entirely |
| Weighted average over row CTRs | Mathematically equivalent to sum/sum, but expressed in a way that obscures it |

**Why sum/sum.** MLE under any reasonable model; weights small line items as low-confidence by construction; the form a strategist would write on the back of a napkin.

**What we give up.** Variance. A 2% CTR with σ=0.5% is a different recommendation from 2% with σ=3%. `total_impressions_pool` is on the model as a confidence proxy but not yet surfaced in the UI.

---

# Design choice — single first, bundle only when scale forces it

**Decision.** Recommend a single product by default. Assemble a bundle (≤3 KPI-ranked viable products) **only** when no single product clears `required_imps`. Surface `bundled_for_scale` when bundling fires.

| Alternative | Why we didn't pick it |
|---|---|
| Always bundle (spread budget across top-3) | Erodes the most useful thing a recommender can do: tell the strategist what to *lead* with |
| Bundle when KPIs are close (within 5%) | Needs eval data to set the threshold; confuses the user ("why bundle this time but not last time?") |

**Why single-first.** The strategist's mental model is "what's the right product for this client?" — a single answer respects that model. Bundling becomes an escape hatch when math forces it, made explicit via the flag.

**What we give up.** Genuinely-tied KPIs get a coin-flip pick. Partially mitigated by returning rejected alternatives with their KPI deltas — the strategist sees the gap.

---

# Tradeoffs we explicitly accept

| Tradeoff | Cost | Why we accept it |
|---|---|---|
| Cost per turn | **~$0.01** (parse ~$0.003 cached + compose ~$0.007 on Sonnet 4.6) | Not the binding constraint at any realistic brief volume |
| Latency floor | **~2–3s** (two Sonnet round-trips dominate) | Acceptable for the UX; streaming is the 1-week fix |
| Geo-blind benchmarks | Geo dim absent from campaign data | Inventing it would be worse than admitting the gap |
| No time dim on inventory | Snapshot, not flight-windowed | Real, called out in §7 |
| OOD brief brittleness | Parser is tuned to brief-like inputs | Enum schema in tool-use prevents hallucinated values |

<span class="footnote">Full math in DEFENSE §5. At 100 briefs/day: ~$1/day in Claude. At 1000/day: ~$10/day.</span>

---

# Agentic vs. programmatic

|   | **Agentic (this build)** | **Programmatic (form + rules)** |
|---|---|---|
| Free-text input | Yes (Claude parses) | No — structured form |
| Missing-info handling | Clarification loop | Form rejects until valid |
| Pick determinism | Bounded (LLM only at seams) | Full |
| Auditability | High | High |
| Cost / turn | ~$0.01 | sub-cent |
| Latency | ~2–3s | sub-second |
| Novel phrasing | Yes | Breaks on synonyms/jargon |
| Failure mode | Hallucinated slot (mitigated by enum schema) | Hard rejection / form error |

> **Agentic at the seams, deterministic at the core is the right tradeoff for this problem** — the input is unstructured English, but the decision logic is auditable arithmetic.

---

# Demo — brief #1 (full pipeline)

> "Acme Shoes is a Retail advertiser running in the US with a $30,000 budget. They care most about click-through rate."

![bg right:55% w:760](demo-brief1-happy.png)

1. <span class="llm">parse_brief</span> → `ClientBrief(advertiser="Acme Shoes", vertical="Retail", primary_kpi="ctr", geo="US", budget_usd=30000)`
2. <span class="det">benchmarks + estimate + inventory + rank</span> — no single product clears 2M required imps, so `bundled_for_scale` fires
3. <span class="det">rank_and_select</span> picks top-2 by CTR: Commerce Connect (1.23%) + Attention Builder (1.00%)
4. <span class="llm">compose_rationale</span> → narrates the bundle + why Premium Takeover lost

---

# Demo — brief #6 (clarification loop)

> "A new mobile app wants efficient awareness in the US with a $25,000 budget and strong in-view performance, but they have not provided their vertical."

![bg right:55% w:760](demo-brief6-clarify.png)

1. <span class="llm">parse_brief</span> → `ClientBrief(..., vertical=None, primary_kpi="in_view_rate", ...)` — `missing_required() == ["vertical"]`
2. Conditional edge → <span class="llm">ask_followup</span> (Haiku 4.5) returns:
   > *"What vertical is the advertiser in — Retail, Finance, Travel, QSR, or Entertainment?"*
3. Graph HALTs at END. User replies "Retail" → next turn re-enters at parse_brief, `merge_brief` preserves prior slots, loop falls through
4. Deterministic pipeline + <span class="llm">compose</span> as before

**The loop is the killer feature for adoption.** Strategists don't have to remember the schema; the system asks for exactly what's missing.

---

# Improvements roadmap

### 1 week
- **SSE streaming** on `compose_rationale` — cuts perceived latency ~in half
- **Eval harness** over 30–50 labeled briefs — catches parse regressions on prompt edits
- **Cost & latency observability** — per-turn token counts, cache hit rate, p50/p95

### 3 weeks
- **Time-dimensioned inventory** — flight windows, delivery curve in the Recommendation
- **Geo-aware benchmarks** — biggest single quality lift available
- **Bundle budget allocation** — solve the small optimization, don't just split evenly

### 6 weeks
- **Retrieval over a real product catalog** (BM25 + dense) — scale past 6 products without prompt bloat
- **Multi-turn brief revision** — "what if the budget were $50K?"
- **LangSmith tracing in prod** — full per-turn traces

---

# Limitations & risks

- **Hallucinated parsing on adversarial briefs.** Mitigated by enum schema in tool-use + clarification loop firing on `None` slots. Future: golden-file regression set.
- **Single-process state.** `SessionStore` is an in-memory dict. Restart loses sessions; second worker doesn't see first worker's state. Migrate to Redis/SQLite for prod.
- **No auth / rate limiting / PII handling.** Endpoint is open. Add API key + per-IP throttle before any public deployment.
- **No model fallback.** If Anthropic API is down, parse and compose fail. Bedrock failover is the right next step.
- **No retry/backoff** on Anthropic calls. Few-line fix, not done today.
- **Cost is unbounded per session.** Per-session token budgets are the right mitigation; not implemented today.

---

# Q&A appendix

**"Why not let the LLM rank too?"** → Auditability. The strategist has to defend the pick to the client; a deterministic ranker is reproducible from the source data. The LLM never sees the candidate list and decides.

**"Why LangGraph specifically?"** → Explicit `StateGraph` + conditional edges express the clarification loop directly. Hand-rolled works today but doesn't compose when we add observability or persistence.

**"What if a brief is in another language / format?"** → Parser degrades. Graceful failure is the clarification loop firing on `None` slots. Bad failure mode is hallucinated values; enum schema in tool-use is the primary defense.

**"How would you measure quality?"** → Three layers: parse accuracy (labeled brief set), pick correctness (versus a strategist-labeled golden set), rationale quality (LLM-as-judge on a 1–5 rubric). All belong in the 1-week eval harness.

**"What breaks at 100× the product catalog?"** → The prompt-cached catalog snippet in `parse_brief`. Swap to retrieval (BM25 + dense) and fetch the candidate products on-demand. That's the 6-week item.

**"Where's the source of truth?"** → [`docs/DEFENSE.md`](../docs/DEFENSE.md). This deck is a curated subset.
