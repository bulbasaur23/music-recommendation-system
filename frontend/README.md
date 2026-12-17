# Frontend

React + Vite + TypeScript (strict), Tailwind CSS v4, shadcn/ui (Radix), TanStack Query, react-router.

```bash
npm ci
npm run dev        # http://localhost:5173, /api proxied to the API on :8000
npm test           # Vitest + Testing Library + MSW (mock API)
npm run lint       # oxlint
npm run typecheck  # tsc -b
npm run build      # dist/, served by the API in production (Task 11)
```

The API must be running for `npm run dev` (from `backend/`: `uv run uvicorn app.main:app --reload`).
