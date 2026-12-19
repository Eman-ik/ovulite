# Ovulite frontend

React 19 + TypeScript + Vite + Tailwind. What the product must do is in [`../docs/SRS.md`](../docs/SRS.md);
what is built is in [`../docs/STATUS.md`](../docs/STATUS.md).

## Run

```bash
npm install
npm run dev        # http://localhost:5174 ; the backend is expected on http://localhost:8000
```

The backend and the development database are started as described in
[`../docs/RUNNING.md`](../docs/RUNNING.md). The browser checks are in [`e2e/README.md`](e2e/README.md).

## Check a change

```bash
npx tsc -p tsconfig.app.json --noEmit   # plain `npx tsc --noEmit` checks nothing in this repository
npx vite build                          # catches JSX structure errors the type check misses
npm run lint
npm run check:controls                  # no button that does nothing
npm run check:usability                 # no hidden failure, no required field without a mark
```

## Layout

| Folder | Holds |
|---|---|
| `src/app/` | Navigation table (`navigation.ts`) and route permission guard |
| `src/features/` | One folder per area of the product; each screen is a `*Page.tsx` |
| `src/components/` | Shared shell, dashboard widgets and UI parts |
| `src/contexts/` | Authentication, theme, and the topbar's farm and date range |
| `src/lib/` | API client (`api.ts`, with `fetchAllPages()` for the 100-row page cap), role permissions (`roleRoutes.ts`), chart colours (`chartPalette.ts`), types |
