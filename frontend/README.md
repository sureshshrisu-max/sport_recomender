# Frontend

A work-in-progress Next.js discover and match detail UI. From this directory, run `npm ci` and `npm run dev`. Browser API requests use the `/api` proxy, which targets `BACKEND_INTERNAL_URL` (server-side only, default `http://127.0.0.1:8000`). The backend must be running with a migrated database for matches and feedback to work. The rating form requires an existing user ID and the backend has no authentication; use only in a trusted local environment.

Run `npm run typecheck`, `npm test`, and `npm run build` to verify the frontend. Onboarding, shadcn/ui integration, and real-data verification remain incomplete.
