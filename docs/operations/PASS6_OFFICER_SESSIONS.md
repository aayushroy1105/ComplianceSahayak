# Pass 6 officer sessions

Use a separate HTTPS portal hostname for each concurrently used account within the same browser profile. Both hostnames serve the same frontend build and API. Tab refresh restores only the account bound to that tab. A fresh tab must sign in. A duplicated tab may inherit its parent's binding when the browser copies session storage. The inherited binding refers to the same session and logout affects both copies.

One hostname has one browser cookie slot. Signing in on that hostname replaces the cookie and revokes the previously presented session. A tab holding an earlier binding receives HTTP 401 for protected reads, writes and logout. The portal clears the tab binding and uses the existing login alert. Other hostnames and browser profiles retain their sessions.

## Deploy in isolation first

1. Configure two dedicated portal DNS names and valid HTTPS certificates. Use trusted test certificates and host mappings for a local HTTPS deployment. For ordinary development use loopback HTTP in development mode and separate browser profiles.
2. Serve the same frontend build on both hostnames with `VITE_API_BASE_URL=/api/v1`. Forward `/api/v1/` to a private backend. The HTTPS edge must preserve the accepted request Host, reject unknown hosts and avoid logging cookies, session headers or authentication bodies. Use exact HTTPS origins with no trailing slash in `BACKEND_CORS_ORIGINS` and set `ENVIRONMENT=production`.
3. Back up the isolated target and apply Alembic revision `f4d821a934b0`. Publish the API and frontend together. Legacy JWTs require a fresh login. Keep the live demo on its present deployment until separately authorized.
4. Verify independent login, stale-tab rejection, logout and assignment controls. Scheduled retention for expired or revoked rows is an operator decision. Session lookup filters both regardless of retention.

## Session lifecycle

The API creates a random UUID selector and a separate random 256-bit cookie credential at each login. Session storage holds only the selector. PostgreSQL stores the account ID, portal authority, token and CSRF digests, and creation, expiry and revocation timestamps. The credential is host-only, secure in production and HttpOnly. The separate CSRF cookie is matched against the header and the selected session's digest. Both cookies use SameSite=Lax. Production login requires the exact HTTPS portal Origin.

Protected requests require the matching selector and credential. The server rechecks the account and role and applies existing case assignment. Sensitive responses are marked no-store. Logout revokes the selected row immediately for subsequent requests. Revoked cookies are inert and remain until replacement or browser cookie expiry. Logout emits no cookie deletion that could race a newer login response. Existing requests that authenticated before a revocation may complete under their original identity.

The configured absolute expiry is `ACCESS_TOKEN_EXPIRE_MINUTES`, eight days by default. A browser may restore a previously bound tab and session cookies after restart. The original session is still subject to expiration and server revocation. A browser that does not restore either part requires sign-in. The public selector is insufficient to authenticate. A stolen valid cookie and matching selector can be replayed until expiry or revocation. Host isolation limits sibling-origin scripts. Script execution within the selected portal origin can act as that origin's signed-in officer.

A migration downgrade drops the session table and its rows. Roll back the backend and frontend as a unit. Re-upgrading forces fresh sign-in. Downgrade does not alter inspection records or legal corpus releases.
