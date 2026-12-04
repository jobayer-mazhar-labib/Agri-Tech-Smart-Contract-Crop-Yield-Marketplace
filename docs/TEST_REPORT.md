# Test report

Run on 13 November 2026 on a Linux machine (Python 3.13, Django 5.2, PostgreSQL 16, Node 22, Next.js 16, PyTorch 2.15 CPU).
Only tests that were actually executed are marked PASS. Everything else is listed as NOT RUN with the reason.

## Summary

| Area | What was run | Result |
|---|---|---|
| Backend unit/API tests, SQLite | `python manage.py test tests` | 66 run, 64 PASS, 2 skipped (need PostgreSQL) |
| Backend tests, PostgreSQL 16 | same, with `DATABASE_URL` set | 66 run, 66 PASS (includes the 2 concurrency tests) |
| AI module tests | `python -m unittest discover -s tests` | 17 run, 17 PASS |
| AI → Django integration | untrained MobileNetV2 checkpoint loaded by the backend with `AI_GRADER_BACKEND=torch`, one photo graded | PASS (plumbing only, see below) |
| Scripted 20-step workflow over HTTP | `scripts/demo_workflow.py` against a running server | 35 checks, 35 PASS |
| Web portal build | `tsc --noEmit`, `npm run lint`, `npm run build` | PASS, no errors or warnings |
| Web portal in a real browser | `scripts/browser_e2e/run.mjs` (headless Chrome) | 21 checks, 21 PASS |
| Mobile app | — | **NOT RUN.** No Flutter SDK was available. Code has never been compiled |
| Trained model accuracy | — | **NOT RUN.** No model has been trained on PlantVillage |
| Field photos (100–200) | — | **NOT RUN.** Photos not collected yet |
| Docker / Render deployment | — | **NOT RUN.** No Docker daemon; no Render account |

## Backend (66 tests)

Files in `backend/tests/`. Highlights of what they prove:

- **Authentication:** login returns tokens and the user; wrong password → 401; missing or garbage token → 401; refresh works; registration hashes passwords, refuses weak passwords and the admin role; profile update cannot change the role.
- **Role permissions:** buyers cannot use batch endpoints; agents only see their own batches; only admins manage agents, publish, grade manually, mark delivery, read audit and analytics; only the ordering buyer can confirm delivery.
- **Agent approval:** approve / reject / suspend transitions, illegal transitions → 409; unapproved agent cannot create batches.
- **Batch registration:** validation of quantity, price, future harvest date, latitude range, lat/long pairing, crop name, client_uuid; edit and delete blocked once listed.
- **Offline sync / idempotency:** the same `client_uuid` sent twice creates one batch (201 then 200); the same photo twice creates one photo; `updated_since` filter.
- **Image uploads:** JPEG, PNG, WEBP accepted; text file, truncated JPEG, GIF, BMP, tiny image and oversized file rejected; 5-photo limit.
- **AI integration (with a fake grader):** success saves grade + confidence + model version; worst grade wins across photos; model crash, missing model file and invalid model output never lose the batch or photo; retry endpoint; manual grade labelled `source: "manual"`.
- **Marketplace:** search, crop/region/grade/price filters, combined filters, empty result, sorting by price and harvest date, pagination, facets, withdrawn listings hidden.
- **Orders:** server computes the total (client-sent totals ignored); quantity above stock, zero, negative, text and unknown listing rejected with no side effects; sold-out state; idempotency key prevents double orders; cancel restores stock.
- **Escrow:** full ledger `open → hold → delivery → confirmation → release` with amounts; refund on cancel; illegal state transitions rejected; ledger rows cannot be edited or deleted through the ORM or the API (405).
- **Audit chain:** links verified; hash reproducible from the canonical form; editing a row directly in the database, deleting a middle row and truncating the end are all detected.
- **Concurrency (PostgreSQL only):** many simultaneous orders on one listing never oversell; simultaneous audit writes keep one unbroken chain.
- **Analytics:** every number checked against a known scenario.

## AI module (17 tests)

`ai/tests/test_ai.py`: all 38 PlantVillage classes are mapped; grade rules; unknown classes treated conservatively; inference returns the contract fields; PNG, WEBP, grayscale and transparent images; any size resized to 224×224; very large image; empty, text, truncated and unsupported inputs rejected; missing model file; non-checkpoint file; repeated inference is deterministic; low confidence → Discard; every grade can be produced; dataset scan finds corrupted and duplicate files; split is stratified with no leakage; the full inspect → train → evaluate → infer pipeline runs on a tiny synthetic dataset.

These tests use synthetic images and random weights. **They say nothing about accuracy.**

**AI → Django plumbing check:** a MobileNetV2 with random (untrained) weights was saved as a checkpoint and loaded by the backend. Grading one photo produced `predicted_class=Grape___healthy, confidence=0.0271, grade=DISCARD`, stored on the batch with model version `mobilenetv2-pv38-20261113-fd0edb30`. This proves the wiring; the prediction itself is meaningless because the model is untrained, and the low confidence correctly produced Discard.

## Scripted workflow (35 checks)

`scripts/demo_workflow.py` against `runserver` with AI grading disabled. All 35 PASS, including: agent registers and is approved; batch synced and re-sent without duplicate; photo uploaded and re-sent without duplicate; corrupted photo rejected; grading disabled → batch safe, manual grade used; publish; listed batch locked; buyer search and filter; overselling rejected; order total `5121.25` for 120.50 kg × ৳42.50 computed by the server; double submit creates no second order; escrow holds the amount; stock reduced; wrong-role and wrong-order actions refused; delivery, confirmation, release; completed order cannot be cancelled; audit chain of 26 records verifies; analytics show the release.

Because AI grading was disabled, steps 9–10 of the demonstration ("AI returns grade and confidence") were **not** demonstrated with a real model.

## Web portal in a browser (21 checks)

Headless Chrome, 1360×900 and 390×844: redirect to login when logged out; invalid login message; agent refused; buyer dashboard; buyer blocked from `/admin`; marketplace list; search; grade filter; empty state; sort by price; order form validation; quantity above stock refused; order placed with escrow hold; buyer escrow page; admin dashboard; admin marks delivered; audit chain verified in the UI; buyer confirms and sees the release; profile saves; no sideways scrolling at phone width on marketplace and orders.

The only browser console error was the expected `401` from the deliberately wrong login.

Screenshots: `docs/screenshots/`. The listing photos in them are labelled demo placeholders, and the grades are manual demo grades.

## Still to test (by the team)

1. Mobile: `flutter analyze`, `flutter test`, then the 16 manual tests in `mobile/README.md`, on a real Android phone.
2. Train the model on Colab; record real accuracy, precision, recall, F1 and the confusion matrix from `evaluate.py`.
3. Field-photo evaluation with 100–200 local photos.
4. Run the 20-step demonstration with the mobile app and the trained model.
5. `docker compose up --build`, then a Render deployment.
