# Issue pipeline lessons

## PDF source with drop caps read as titles
- Problem: a second PDF source produced 66 junk titles out of 146 articles; drop-cap letters were read as headings.
- Root cause: the converter heading heuristics are tuned on one source only.
- Fix: tune per source and drop drop-cap fragments.
- Recurrence rule: before trusting a new source, run `convert` and count junk titles.

## Windows env vars not seen by a running process
- Problem: a variable set with `setx` or the system dialog was not visible.
- Root cause: a running process keeps the environment it started with.
- Fix: restart the terminal, editor or process.
- Recurrence rule: after setting an env var on Windows, restart the process before debugging.

## Git credential and certificate problems on this machine
- Problem: clone and push failed with certificate errors and no credential prompt.
- Root cause: the default SSL backend did not trust the store, and no credential manager was available.
- Fix: `git config --global http.sslBackend schannel`; install or enable Git Credential Manager.
- Recurrence rule: on git auth or TLS errors here, check `http.sslBackend` and the credential helper first.

## Astro content cache after env overrides
- Problem: the site build ignored a changed env value (for example `SITE_FULL_EDITION`) or showed stale content.
- Root cause: Astro caches the content layer.
- Fix: delete `site/.astro` and `site/node_modules/.astro`, then rebuild.
- Recurrence rule: after changing env overrides or content paths, clear both `.astro` folders.
