# SEMORA browser tests

Run the local fixture-backed browser suite from the repository root:

```powershell
.\tests\e2e\run_e2e.ps1
```

The runner creates a fresh 256-bit token, starts Streamlit bound to
`127.0.0.1:8502` with `SEMORA_E2E_FIXTURES=1`, runs the Playwright tests, and
stops only the server process it started. It refuses an already-responsive
server on that port. Chromium and the Python `playwright` package must already
be installed in `.venv`.

## Safety boundary

- The fixture path is inert by default. Activation requires the explicit
  `SEMORA_E2E_FIXTURES=1` opt-in, a 256-bit-or-stronger `SEMORA_E2E_TOKEN`, a
  matching one-time query token, and a loopback `Host` header.
- The runner binds only to loopback and removes the token from the browser URL
  as soon as the fixture is activated.
- Fixture data is synthetic. It never calls Studzone, does not use credentials,
  and never writes fixture identities to SEMORA's local persistence store.
- Do not set these fixture environment variables in a deployed environment.

The suite checks all twelve navigation destinations, distinct empty/loading/
success/auth-failure timetable states, duplicate DOM IDs, horizontal overflow,
page and console errors, and screenshots at 1920×1080, 1366×768, 768×1024,
and 390×844. Results and screenshots are written to `test-results/e2e/`.
