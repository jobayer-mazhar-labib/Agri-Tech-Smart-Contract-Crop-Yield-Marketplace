# Browser end-to-end test

Drives the real web portal in headless Chrome against a running backend with `seed_demo` data, and saves screenshots to `shots/`.

```bash
cd scripts/browser_e2e
npm install
node run.mjs          # expects Chrome at /usr/bin/google-chrome; edit executablePath on Windows
```
Reset the demo data before each run (delete `backend/db.sqlite3`, then `migrate` and `seed_demo`), because the script places and completes an order.
