---
name: frontend-view
description: Build or change the plugin's Svelte frontend module under the Shell mount contract, using Public CSS classes and tokens, accessible markup and the context request API. Use for any UI work in web/.
---

# Build frontend UI

## Contract (do not deviate)

- `web/src/main.ts` exports `mount(target, context)` → `{unmount}`. The Shell calls it with a fresh `target`
  element and a `context` (types in `web/src/context.ts`). Everything you add to the page goes inside
  `target`, and `unmount` removes everything you added, including adopted stylesheets, listeners, timers and
  subscriptions.
- Data comes only from `context.request<T>(relativePath, init)`. Paths are relative to the plugin route
  (`'/greeting'`, not `/api/v1/...`). Always pass `signal: context.signal` (combine with your own
  `AbortController` via `AbortSignal.any` if you cancel earlier). Errors are thrown with `status` and `code`.
- `context.organization` and `context.user.actorId` are for display and cache keys only. Never send them as
  authority; the backend derives identity from the delegation.
- In-app navigation: `context.navigate(relativePath)` when present; read the current position from
  `context.location`.
- The build must emit exactly `dist/main.js` (the Vite config enforces it). No external scripts, fonts,
  images from other origins, `eval`, or dynamic `import()` of URLs. Put small images inline as SVG or data
  URLs, or serve them from your API.

## Styling

- Use Public CSS 0.3 markup first; the Shell already provides it and it follows theme and density:
  - page: `section.fp-page`, header `header.fp-page-header` with `h1` and `.fp-actions`
  - forms: `form.fp-form`, `label.fp-field`, `input.fp-input`, `.fp-hint`, `button.fp-button` with
    `data-variant="primary|secondary|tertiary|destructive"`
  - feedback: `p.fp-status` with `data-kind="info|empty|loading|success|error"`, `role="status"`, or
    `role="alert"` for errors
  - tables: `.fp-table-wrap` > `table.fp-table` with a `caption` and scoped headers
  - two-pane layouts: `.fp-pane-layout`; libraries: `.fp-library`, `.fp-library-grid`, `li.fp-card`
  - dialogs: `dialog.fp-dialog` opened with `showModal()`; menus: `details.fp-menu`
- Custom CSS goes in the component's `<style>` (Svelte scopes it). Use tokens (`var(--fp-color-text)`,
  `var(--fp-space-3)`, `var(--fp-radius)`); never hard-code colors. Prefix custom properties and keyframes
  with the plugin slug. Never style `html`, `body`, `:root` or Shell elements.

## Accessibility (required)

Every control has a visible label or accessible name; everything works by keyboard; focus is visible and
returns to the opener after dialogs; status changes are announced; nothing relies on color alone; layouts
reflow at narrow widths without horizontal scrolling (tables scroll inside `.fp-table-wrap`).

## Steps

1. Build the component(s) in `web/src/`, Svelte 5 runes (`$props`, `$state`, `$derived`, `$effect`).
2. Show loading, empty, error and success states explicitly; disable submit while saving.
3. Run `docker build -f web.Dockerfile .` (type-check with warnings as errors, then build), then
   `bash tests/run.sh`.
4. There is no browser test harness against a real Shell yet (no public platform release). Say so instead of
   claiming visual verification. Unit-test non-trivial logic by keeping it in plain `.ts` modules.

Dependencies: prefer none. Each npm package must be permissively licensed, pinned exactly, and justified;
run `bash tools/licenses.sh` after adding one.
