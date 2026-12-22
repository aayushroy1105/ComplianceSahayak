# SIH 2026 — PS 26034: Legal Metrology Packaged Commodity Compliance System (Frontend)

The Officer Portal runs the packaging inspection workflow for ComplianceSahayak.

## Architecture
- React
- TypeScript
- Vite
- Tailwind CSS v4
- React Router

## Directory Structure
- `src/components/layout`: Application layouts (Sidebar, Header, AppWrapper)
- `src/components/ui`: Reusable UI primitives (Loading, Empty, Error)
- `src/pages`: Login and Officer Portal pages
- `src/App.tsx`: Global application routing logic

## Available Scripts
- `npm run dev` - Start development server
- `npm run build` - Build for production
- `npm run lint` - Run linter
- `npm run typecheck` - Run TypeScript compiler checks

## Workflow tests

Build with `VITE_API_BASE_URL=/api/v1` to use the local fixtures in the browser
tests. Run `node --test tests/officerWorkflow.test.mjs` with Playwright and
Chromium available. Set `FRONTEND_TEST_BUILD` for a non-default output directory,
`PLAYWRIGHT_MODULE` for an external Playwright `index.mjs`, or
`PLAYWRIGHT_CHANNEL=chrome` for an installed Chrome browser.

The browser suite covers mocked workflows and supports a real-backend tablet
test. See the [developer test guide](../../docs/development/TESTING.md) for setup.
