# arch-web

> The studio in the browser: React on top of the API in `../backend`.

```bash
npm install
npm run dev      # http://127.0.0.1:5116, with the API from `archstudio serve` on 8121
npm test         # unit tests
npm run build && npm run e2e   # the built studio in a real browser
```

- `src/lib/` holds the model being edited, undo, and the API calls. No components, so it is tested without a browser.
- `src/studio/` is the editor: canvas, properties, tables, checks, drift, generate, YAML. The server decides what a view shows and where; the canvas draws it.
- `src/ui/` has the shared parts. Use them before writing a new one.
- `src/theme.css` has every colour, for light and dark. The SVG export uses the same values, and a test compares them.
- `src/lib/api.gen.ts` is generated from the API (`npm run types`).
- `e2e/` checks behaviour, WCAG 2.2 AA in both themes, and a phone's width.
