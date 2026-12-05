# Agri-Tech mobile app (Flutter)

Offline-first app for field agents: log in, photograph a crop, record quantity, price, harvest date and GPS, and save. Everything is written to SQLite on the phone first and uploaded when there is internet.

> **Status: written but never compiled.** There was no Flutter SDK on the machine where this code was written, so `flutter analyze`, `flutter test` and `flutter run` have not been run once. Do step 3 below and fix whatever the analyzer reports before anything else. Package versions in `pubspec.yaml` could not be checked against pub.dev either.

## 1. Install Flutter (Windows)

1. Install [Flutter 3.27 or newer](https://docs.flutter.dev/get-started/install/windows/mobile) and Android Studio (which brings the Android SDK and an emulator).
2. In PowerShell: `flutter doctor`. Fix everything it marks with ✗ for "Flutter" and "Android toolchain" (`flutter doctor --android-licenses` accepts the licences).

## 2. Create the Android project files

This folder contains only the Dart code. Generate the platform folders around it (this does not overwrite `lib/`, `test/` or `pubspec.yaml`):

```powershell
cd mobile
flutter create --platforms=android --org bd.edu.northsouth.agritech --project-name agritech_mobile .
flutter pub get
```

Then edit `android/app/src/main/AndroidManifest.xml` as described in [`android_setup/AndroidManifest_additions.xml`](android_setup/AndroidManifest_additions.xml): internet, camera and location permissions, plus `android:usesCleartextTraffic="true"` while you test against the plain-http Django dev server.

If the build complains about `minSdk`, set `minSdk = 23` in `android/app/build.gradle.kts` (older templates: `minSdkVersion 23` in `build.gradle`).

## 3. Check and test

```powershell
flutter analyze
flutter test
```
`test/` covers form validation, the sync decision rules, and JSON/SQLite conversion. It needs no phone.

## 4. Run

Start the backend first (`python manage.py runserver 0.0.0.0:8000`, see the root README).

| Where the app runs | Command |
|---|---|
| Android emulator | `flutter run` (default API address `http://10.0.2.2:8000/api/v1` means "the PC running the emulator") |
| Real phone on the same Wi-Fi | `flutter run --dart-define=API_BASE_URL=http://<PC's IP address>:8000/api/v1` |
| Deployed backend | `flutter run --dart-define=API_BASE_URL=https://<host>/api/v1` |

For a real phone, find the PC's IP with `ipconfig`, add it to the backend's `DJANGO_ALLOWED_HOSTS`, and allow port 8000 through Windows Firewall. The camera does not work well in emulators; use a real phone to test photos.

Log in with `demo_agent` / `AgriDemo#2026` after running `python manage.py seed_demo` on the backend.

## Folder structure

```
lib/
  main.dart                 app start, wiring of services, login/logout switching
  config.dart               API address, limits, timeouts
  theme.dart                green and white Material 3 theme
  models/                   AppUser, LocalBatch, LocalPhoto, SyncStatus
  data/
    local_db.dart           SQLite tables and queries
    api_client.dart         every REST call, JWT refresh, error handling
    token_store.dart        encrypted storage for tokens and the cached profile
  services/
    auth_controller.dart    login, saved session, logout, expired session
    batch_store.dart        the batch list shown on screen
    sync_service.dart       offline-to-online synchronization
    location_service.dart   GPS with permission handling
    photo_storage.dart      compress and keep photos in app storage
  screens/                  splash, login, home tabs, dashboard, batches, batch form,
                            camera, batch details, sync status, profile
  widgets/common.dart       chips, empty state, notice box, photo view
  utils/                    validators and formatting
```

## Screens

| # | Screen | File |
|---|---|---|
| 1 | Splash | `screens/splash_screen.dart` |
| 2 | Login | `screens/login_screen.dart` |
| 3 | Dashboard | `screens/dashboard_screen.dart` |
| 4 | My crop batches (search, filter) | `screens/batches_screen.dart` |
| 5, 7 | Add / edit crop batch with the crop details form | `screens/batch_form_screen.dart` |
| 6 | Camera capture with preview and retake | `screens/camera_screen.dart` |
| 8 | Batch details | `screens/batch_detail_screen.dart` |
| 9 | Synchronization status | `screens/sync_screen.dart` |
| 10 | Profile and logout | `screens/profile_screen.dart` |

## Local database (SQLite)

`batches`

| Column | Meaning |
|---|---|
| `client_uuid` (primary key) | **Local ID**, a UUID made on the phone when the form opens. Sent to the server as `client_uuid` |
| `owner_id` | The logged-in agent's user ID, so agents sharing a phone do not see each other's data |
| `server_id` | **Server ID**, empty until the first successful sync |
| `batch_code` | Human-readable ID from the server (`BAT-…`) |
| `crop_name`, `quantity_kg`, `price_per_kg`, `harvest_date`, `latitude`, `longitude`, `region`, `notes` | What the agent entered. Decimals are stored as text exactly as the API uses them |
| `grade`, `grade_confidence`, `grading_status`, `listing_status` | Copied from the server after sync |
| `sync_status` | `pending`, `syncing`, `synced`, `failed` (retried automatically) or `rejected` (server refused the data) |
| `sync_error`, `retry_count` | Last error message and number of failed attempts |
| `recorded_at`, `updated_at` | Timestamps |

`photos`: `client_uuid` (primary key, sent to the server), `batch_client_uuid`, `local_path`, `remote_url`, `uploaded`, `captured_at`.

`meta`: small key/value table (time of the last pull from the server).

## How offline sync works

1. **Save** writes the batch and its photo files to the phone. No network is involved.
2. A sync starts when the network returns, when the app opens or comes back to the foreground, right after saving, every 60 seconds while the app is open and something is waiting, and when the agent taps **Sync now**.
3. For each waiting batch: `POST /batches/`, then one `POST /batches/{id}/photos/` per photo, then mark it synced. Each finished step is saved immediately, so an interrupted sync continues where it stopped.
4. **No duplicates:** the server treats `client_uuid` as an idempotency key. Sending the same batch or photo again returns the existing record.
5. Network problems and server errors leave the batch queued (`failed`, retried). A refusal such as a validation error marks it `rejected` with the server's message; the agent edits and saves again.
6. After pushing, the app pulls `GET /batches/?updated_since=…` to pick up grades and marketplace status.
7. An expired session logs the agent out but keeps every batch on the phone.

## Manual test checklist (none of these have been executed yet)

Record the result of each in `docs/TEST_REPORT.md` as you run it.

| # | Test | Steps | Expected |
|---|---|---|---|
| 1 | Successful login | Log in as `demo_agent` | Dashboard opens |
| 2 | Invalid login | Wrong password | "Wrong username or password." and stays on login |
| 3 | Wrong role | Log in as `demo_buyer` | Refused: app is for field agents |
| 4 | Crop registration | Fill the form with one photo, save | Batch appears in the list |
| 5 | Validation | Save with empty fields, quantity 0, no photo | Messages under each field, nothing saved |
| 6 | Camera | Take, retake, use photo; deny permission once | Preview shown; clear message when denied |
| 7 | GPS | Use current location; try with GPS off | Coordinates shown; clear message when off |
| 8 | Offline registration | Aeroplane mode, register a batch | Saved with "Waiting to sync" |
| 9 | Restart while offline | Close the app completely, reopen | Still logged in, batch still there |
| 10 | Internet restoration | Turn aeroplane mode off | Batch becomes "Synced" by itself |
| 11 | Duplicate prevention | Tap Sync now repeatedly; check the admin batch list | Exactly one copy on the server |
| 12 | Failed upload recovery | Stop the backend, save a batch, start the backend | "Will retry", then "Synced" |
| 13 | Server rejection | Register as `demo_agent_pending` | Stays queued with the approval message; syncs after approval |
| 14 | Grade display | Administrator grades the batch on the web; pull to refresh | Grade appears on the phone |
| 15 | Session expiry | Wait for the refresh token to expire or change the password | Returned to login; batches kept |
| 16 | Logout | Log out with unsynced batches | Warning shown; batches remain after logging in again |

## Known limits

- A batch can be edited or deleted on the phone only until its first successful sync. After that the server copy is the reference.
- Sync runs while the app is open. There is no background job that uploads with the app closed.
- Photos are uploaded as JPEG at about 1600 px on the long side.
- iOS is not set up (needs a Mac and `Info.plist` permission texts).
