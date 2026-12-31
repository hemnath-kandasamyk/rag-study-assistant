# RAG Study Assistant - frontend

React + TypeScript + Vite + Tailwind CSS v4 single-page app. See the [project README](../README.md)
for setup, architecture and the production build steps.

```bash
npm install
npm run dev      # http://localhost:5173 (proxies /api to the backend on port 8000)
npm run build    # type-check + production build into dist/
npm run preview  # serve dist/ on http://localhost:4173 (also proxies /api)
npm run lint     # oxlint
```

Set `VITE_API_BASE_URL` at build time if the API is on a different origin
(for example `VITE_API_BASE_URL=https://api.example.com/api npm run build`).
When it is not set, requests go to `/api` on the same origin.
