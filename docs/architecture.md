# Architecture

Two diagrams: the LangGraph node graph (the runtime flow) and the LLM-vs-deterministic boundary overlay (the design philosophy). Both render natively on GitHub. To render locally to PNG, see the rendering note at the bottom.

---

## Diagram 1 — LangGraph node graph + data flow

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

The four `pandas` tools (`compute_benchmark`, `estimate_impressions`, `check_inventory`, `rank_and_select`) are pure functions over the three CSVs. The three Claude calls are bounded to the seams: parse the free-text brief in, write the follow-up question, write the rationale prose out. Everything in between is auditable arithmetic.

---

## Diagram 2 — LLM-vs-deterministic boundary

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

**Read this diagram as the system's design thesis.** Pink = LLM, where natural language is the interface. Blue = deterministic, where the recommendation is actually *decided*. The arrow from blue → pink at the bottom is the critical handoff: the LLM never picks the product, it only narrates the pick the deterministic core already made.

---

## Rendering note

Both diagrams render inline on github.com and in most Markdown viewers (VS Code, Cursor, Obsidian) without additional tooling.

To render to PNG locally (e.g. for a slide export):

```bash
npm install -g @mermaid-js/mermaid-cli   # requires Node 18+
mmdc -i docs/architecture.md -o docs/architecture.png
```

If you don't have `mmdc` or a recent Node, the source above is the source of truth — the embedded blocks in `docs/DEFENSE.md` reference these same diagrams.
