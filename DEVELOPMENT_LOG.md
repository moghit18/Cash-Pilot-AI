# Development log

## 2026-12-27 · MVP build
- Repository inspection: no existing project, so built from scratch.
- Backend, forecast engine, CSV import, demo data and Gemini advisor, with tests.
- React UI for all pages; browser test at 1360px and 390px.
- Visual review fixed: paise formatting, clipped invoice amounts on phones, responsive classes overridden by button styles.

## Decisions
- Money is stored as integer paise.
- `sqlite3` from the standard library; no ORM.
- Sessions in the database (revocable) rather than JWTs.
- Gemini is called over REST; key stays on the server.
