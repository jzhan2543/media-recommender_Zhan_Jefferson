# Slides

`deck.md` is a [Marp](https://marp.app/) deck — Markdown with front-matter that renders to HTML, PDF, or PPTX. It's a curated subset of [`docs/DEFENSE.md`](../docs/DEFENSE.md), which is the source of truth.

## Render

```bash
# install Marp CLI
npm install -g @marp-team/marp-cli

# render to HTML (for the browser / live demo)
marp slides/deck.md -o slides/deck.html

# render to PDF (for sharing)
marp slides/deck.md --pdf -o slides/deck.pdf

# render to PPTX (for editing in Keynote/PowerPoint)
marp slides/deck.md --pptx -o slides/deck.pptx
```

## Outline (14 slides)

1. Title + scope
2. Problem framing
3. Architecture diagram (full slide)
4. LLM-vs-deterministic boundary
5. Design choice — `inventory_risk`
6. Design choice — benchmarks
7. Design choice — bundling
8. Tradeoffs accepted
9. Agentic vs. programmatic
10. Demo — brief #1 (happy path)
11. Demo — brief #6 (clarification loop)
12. Improvements roadmap (1 / 3 / 6 weeks)
13. Limitations & risks
14. Q&A appendix

## Notes

- The architecture slide uses [`../docs/architecture-overview.png`](../docs/architecture-overview.png), rendered from the first Mermaid block in [`../docs/architecture.md`](../docs/architecture.md). A companion `architecture-boundary.png` covers the LLM-vs-deterministic boundary diagram. To re-render after editing the Mermaid source: `mmdc -i docs/architecture.md -o docs/architecture-overview.png -w 1600 -H 900 -b white` (needs Node 18+).
- Demo slides 10 and 11 use `demo-brief1-happy.png` and `demo-brief6-clarify.png` captured live from the React UI against the real Anthropic API. To refresh: start `uvicorn api.main:app` + `npm run dev` in `web/`, then run the puppeteer script noted in the repo (or grab them by hand).
- PDF/PPTX outputs are gitignored — render on demand.
