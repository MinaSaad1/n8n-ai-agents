# Assets

Canvas renders for the three tool-using agents, referenced by the catalog README.

The other fourteen templates keep their renders in their own repos at `screenshots/canvas.png`, and the catalog links those over `raw.githubusercontent.com` rather than duplicating them here.

## Files

| File | Source workflow |
|---|---|
| `supabase-data-analyst.png` | `n8n-data-analyst-agent` → `workflows/01-main-agent.json` |
| `powerbi-data-analyst.png` | `n8n-powerbi-data-analyst-agent` → `workflows/01-pbi-main-agent.json` |
| `firecrawl-web-crawler.png` | `n8n-firecrawl-web-crawler-agent` → `workflows/01-main-firecrawl-agent.json` |

## Producing a render

These are captured off n8n's own `/workflows/demo` canvas rather than redrawn, so what you see is exactly what the JSON builds. Keep new renders consistent with the set:

- 3200x1600 (2x, capped at a 2:1 aspect)
- Dark canvas with the dot grid
- Sticky notes hidden, so the flow is not crowded by its own documentation
- Editor shell cropped out: no sidebar, header, run button, or trailing `+` stubs

Node issue badges are hidden in these shots. A workflow rendered outside its own instance has no credentials attached, so every node would otherwise wear a red warning triangle that says nothing about the template.

Before committing a render, check it for anything that should not be public. Node subtitles show URLs, so an HTTP node carrying a key in a query string or an internal hostname will put it in the picture.
