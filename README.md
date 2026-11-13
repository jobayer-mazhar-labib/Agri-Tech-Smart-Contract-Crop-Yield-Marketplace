# Agri-Tech: Smart Contract & Crop Yield Marketplace

CSE 299 project, North South University. Field agents register harvested crop batches on a phone (also without internet), an AI model grades the crop photos, buyers order graded batches on a web marketplace, and a simulated escrow ledger with a hash-chained audit trail records each order.

| Folder | Module | Owner | Stack |
|---|---|---|---|
| `mobile/` | Field-agent app | Mohammed Jubaer | Flutter, Dart, SQLite |
| `web/` | Buyer and administrator portal | Jobayer Mazhar Labib | Next.js, React, TypeScript, Tailwind CSS |
| `backend/` | REST API and database | Fardin Chowdhury | Django, Django REST Framework, PostgreSQL |
| `ai/` | Crop grading model and QA | Nafiur Rahman | PyTorch, MobileNetV2 |
| `docs/` | Shared API contract, OpenAPI file, test report | everyone | |
| `scripts/` | Scripted end-to-end demo workflow | everyone | |

**Read [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) first.** Every module follows it.

## What is real, what is simulated, what is not done

| Feature | Status |
|---|---|
| Authentication, roles (admin / buyer / agent), agent approval | Done, tested |
| Batch registration, photo upload, validation, idempotent sync endpoints | Done, tested |
| Marketplace, search, filters, sorting, pagination | Done, tested |
| Bulk orders, stock reservation without overselling, order tracking | Done, tested (including real concurrent requests on PostgreSQL) |
| Escrow ledger | Done as a **simulation**. No real money, no payment gateway |
| Audit trail | Done. SHA-256 hash chain in one database. **Not a blockchain**, and there is no on-chain smart contract despite the project title |
| Administrator dashboard, analytics, agent management | Done, tested in a browser |
| Web portal | Done, built and tested in a browser |
| AI training / evaluation / inference code | Done, tested on small synthetic data |
| **Trained AI model** | **Not done.** No model has been trained on PlantVillage yet, so there is **no accuracy figure**. Until weights exist, the server runs with AI grading disabled and an administrator grades manually (stored as `source: "manual"`) |
| **Mobile app** | Source code complete, **never compiled or run** (no Flutter SDK where it was written). Expect to fix small compile errors on first build |
| Field-photo evaluation (100–200 local photos) | Not done. Needs photos collected by the team |
| Deployment to Render | Not done. Docker files and instructions are ready |
| Final report, screenshots of the mobile app, viva preparation | Not done. They need the items above first |

`docs/TEST_REPORT.md` lists exactly what was run and the results.

## Assumptions to confirm as a team

The official project proposal was not available when this was written, so these decisions were made from the master instruction document. Change them in `docs/API_CONTRACT.md` first if the proposal says otherwise.

1. An order is for one listing (one batch); there are no multi-item carts.
2. The simulated payment is recorded when the order is placed. An administrator marks delivery; the buyer confirms; the ledger then records the release. Cancelling is allowed only before delivery. Disputes are not implemented.
3. An administrator publishes graded batches to the marketplace (set `AUTO_PUBLISH_ELIGIBLE_BATCHES=1` to publish automatically after an A or B grade).
4. With several photos, the worst grade wins.
5. Buyers and agents can self-register; agents need administrator approval before their batches are accepted.
6. The agent profile and approval workflow live in the `accounts` app and grading lives in `crops`, instead of separate `agents` and AI apps.
7. The AI model runs inside the Django process, not as a separate web service.

## Quick start (about 10 minutes)

You need Python 3.11+, Node.js 20+, and for the mobile app Flutter 3.27+.

### 1. Backend

Windows PowerShell:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_DEBUG = "1"
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
```
Linux / macOS:
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
```
With `DJANGO_DEBUG=1` and no `DATABASE_URL`, the backend uses a local SQLite file, so nothing else needs installing. API docs: <http://localhost:8000/api/docs/>.

`seed_demo` creates demo accounts (password `AgriDemo#2026` for all) and six demo listings. The demo photos are labelled placeholder images and the demo grades are manual, not AI output.

| Username | Role |
|---|---|
| `demo_admin` | administrator |
| `demo_buyer` | buyer |
| `demo_agent` | field agent, approved |
| `demo_agent_pending` | field agent, waiting for approval |

### 2. Web portal

```bash
cd web
npm install
cp .env.example .env.local        # PowerShell: Copy-Item .env.example .env.local
npm run dev
```
Open <http://localhost:3000> and log in as `demo_buyer` or `demo_admin`.

### 3. Mobile app

See [`mobile/README.md`](mobile/README.md). In short: `flutter create` the Android folder, add the permissions, then `flutter run`.

### 4. AI model

See [`ai/README.md`](ai/README.md). Train on Google Colab, copy the `.pt` file to `ai/models/`, then start the backend with `AI_GRADER_BACKEND=torch`.

## Run the tests

```bash
cd backend && DJANGO_DEBUG=1 python manage.py test tests        # 66 tests
cd ai && python -m unittest discover -s tests                   # 17 tests (needs torch)
cd web && npx tsc --noEmit && npm run lint && npm run build
cd mobile && flutter analyze && flutter test
```
On PowerShell set the variable first: `$env:DJANGO_DEBUG = "1"`.

The two concurrency tests only run on PostgreSQL:
```bash
DATABASE_URL=postgres://USER:PASSWORD@localhost:5432/DBNAME python manage.py test tests
```

### Scripted demo workflow

With the backend running and demo data seeded, this plays the 20-step demonstration through the real API, as agent, administrator and buyer:
```bash
python scripts/demo_workflow.py --admin-user demo_admin --admin-password "AgriDemo#2026"
```

## Docker and PostgreSQL

```bash
cp .env.example .env      # then set POSTGRES_PASSWORD and DJANGO_SECRET_KEY
docker compose up --build
docker compose exec api python manage.py createsuperuser
```
This starts PostgreSQL 16 and the API on port 8000. It was not run where this code was written (no Docker daemon there), so treat the first run as a test.

## Deploying to Render (free tier)

1. Push the repository to GitHub.
2. On Render create a PostgreSQL database, then a Web Service from the repository using `backend/Dockerfile` (Docker context: repository root).
3. Set environment variables: `DJANGO_SECRET_KEY` (long random text), `DATABASE_URL` (from the Render database), `DJANGO_ALLOWED_HOSTS` (your `.onrender.com` host), `CORS_ALLOWED_ORIGINS` (the web portal's URL), `DJANGO_CSRF_TRUSTED_ORIGINS` (`https://` + your host).
4. Deploy the web portal on Vercel or Render with `NEXT_PUBLIC_API_URL=https://<api host>/api/v1`.

Limits to know: the free tier's disk is wiped on every deploy, so uploaded photos disappear unless you add object storage; and PyTorch needs more memory than the free tier reliably has, so keep `AI_GRADER_BACKEND=disabled` there or run the API on a laptop for the demo.

## Git workflow

```bash
git init && git add . && git commit -m "Initial project structure"
git branch -M main && git remote add origin <your GitHub URL> && git push -u origin main
git checkout -b mobile/jubaer        # one branch per member: web/jobayer, backend/fardin, ai/nafiur
```
Open a pull request into `main` for every change, and let one other member review it. `.gitignore` already keeps secrets (`.env`), databases, uploaded photos, datasets and model weights out of Git.

## Security notes

- Passwords are stored hashed; JWT access tokens last 30 minutes, refresh tokens 14 days.
- Every endpoint checks the role on the server. The web portal hiding a button is a convenience, not the protection.
- Order totals and stock are computed on the server inside a database transaction; values sent by a client are ignored.
- Uploaded files are checked by content (not filename), size and dimensions.
- The backend refuses to start without `DJANGO_SECRET_KEY` unless `DJANGO_DEBUG=1`.
- The web portal keeps tokens in the browser's `localStorage`, which is acceptable for a course demo. A production system would use HttpOnly cookies.
