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

- The architecture slide references `../docs/architecture-overview.png`. That file isn't currently rendered (`mmdc` wasn't available in the build env). Either:
  - Render it from `docs/architecture.md` with `mmdc -i docs/architecture.md -o docs/architecture-overview.png` (the first Mermaid block), or
  - Edit the slide to inline the Mermaid source — Marp supports `<div class="mermaid">…</div>` with the Mermaid plugin.
- The two demo slides include placeholders for UI screenshots. Capture them once Stage 2 wires the graph into the React UI and paste into the slides.
- PDF/PPTX outputs are gitignored — render on demand.
