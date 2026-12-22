# Frontend styling repair

29 November 2026

The login and shared portal styles now render correctly through http://127.0.0.1:8780.

## Root cause and repair

The demo controller invokes Vite from its private external state directory. Tailwind CSS v4 defaults to the process working directory for source detection. Passing Vite the frontend root and config does not change that scan root. The demo build consequently omitted application utility classes.

Chrome received the original 23,207-byte stylesheet with HTTP 200 and text/css. It lacked .min-h-screen. The login root computed to display:block and min-height:0px, and the logo used its intrinsic size. A build from an empty external directory reproduced the missing utilities. Earlier builds from inside the checkout had included utilities.

The stylesheet import, React entry point, PostCSS integration and public logo URL resolved correctly. All screens sharing the utility bundle were affected.

The frontend stylesheet now declares its scan locations relative to itself.

```css
@import "tailwindcss" source(none);
@source "./";
@source "../index.html";
```

Existing theme declarations and component markup are preserved. The current demo rebuilt and restarted with its existing state. Chrome verified flex layout, object-fit:contain on the logo, and absolute positioning for the background container. The added cssBuild.test.mjs builds from an external temporary directory and checks emitted layout selectors.

## Verification

| Check | Result |
| --- | --- |
| TypeScript | Passed |
| Production build | Passed, with the existing Vite chunk-size warning |
| Frontend unit tests | 6 passed |
| External-directory CSS regression | 1 passed |
| Existing Chrome workflow suite | 3 passed, 1 live-backend mutation test skipped |
| Existing synthetic login | Passed |
| Demo service health after restart | All six checks passed |
| Desktop 1440 × 900 and tablet 1024 × 768 | Login, dashboard, unlock form, New Inspection, dossier list, analytics and Map View inspected |
| Declaration review and locked dossier | Existing browser fixtures exercised editing, assessment, decision, lock, unlock and role controls at both sizes |
| Assets through port 8780 | Stylesheet returned 200 with text/css; local images loaded; inspected pages fit the viewport |

The current officer account has no dossiers. Declaration and locking verification therefore used the existing browser fixtures. The live mutation test stayed skipped to preserve demo records. Live browsing used reads and authentication. The initial unauthenticated users/me request returns the existing expected 401 before sign-in.

## Remaining visual issue

Map View requests remote OpenStreetMap tiles, which the demo's existing self-only image policy blocks. This produces image-loading console errors at both sizes. HEAD already contains the remote tile URL. The map layout and controls receive the corrected styles, while the basemap remains unavailable under the current policy. Project memory records this separate issue as 0022.

## Screenshots and files

Local ignored verification artifacts are in .phase7/styling/. The login-before.png capture shows the failure. login-after-desktop.png and login-after-tablet.png show the repaired page. Dashboard, intake, dossier-list, analytics, map and unlock-form screenshots cover both sizes. The workflow-desktop and workflow-tablet directories contain declaration and locked-dossier fixture captures.

Application changes consist of apps/frontend/src/index.css and the added apps/frontend/tests/cssBuild.test.mjs. This report and project-memory entries record the findings. Local builds and screenshots remain under the ignored .phase7 directory.

## Preservation and Git safety

The existing stack restarted on port 8780 with its existing PostgreSQL, accounts and evidence state. No initialization, seeding, migration, or changes to OCR, extraction, legal, authorization or backend source occurred. The recovery copy was untouched. The stack remains running for manual testing.

Starting and final porcelain status lists are stored in .phase7/style-before.status and .phase7/style-after.status. The starting index checksum matches the final index. Existing restructuring changes remain in the working tree. Branch main remains at e775e81756b037ad56c68145aa9e65aee1159f97. No commit, push, staging or unstaging occurred.
