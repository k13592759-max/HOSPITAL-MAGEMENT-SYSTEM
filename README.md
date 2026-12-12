# SmartCare HMS

**One Hospital. One Platform. Complete Healthcare Management.**

SmartCare HMS is a staged hospital operations platform for small and medium hospitals, with a local hospital server as the system of record. The implemented development workflows and remaining work are listed in [the roadmap](docs/ROADMAP.md).

## Current delivery status

- Phases 1–4: authentication, hospital setup, patient register, OPD, IPD beds/admissions, emergency and nursing workflows.
- Phase 5: pharmacy catalog, batch stock, FEFO dispensing, prescriptions and lab orders with separate result release.
- Phase 6: invoice issue, payment receipts, discharge planning and server-checked billing clearance.
- Phases 7–8: radiology report review, non-overlapping OT bookings, insurance claims, purchase-order receiving and HR attendance.
- Phase 9: aggregate reports/CSV, a static PWA shell and encrypted local patient-registration drafts with explicit online submit. Automatic sync and AI/voice documentation are not implemented.
- Phase 10: setup/security guidance is present; independent review, backup/restore drills and deployment remain pending.

This is a development product, not a certified or validated clinical system. Do not use it for real patient care until the clinical, security, privacy, backup and deployment reviews in `docs/SECURITY.md` are complete.

## Requirements

- Node.js 20.19+ (tested with Node 24)
- Python 3.11+
- npm

## Start the backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
python -m app.cli create-admin
uvicorn app.main:app --reload
```

The backend serves OpenAPI documentation at `http://127.0.0.1:8000/docs`. The CLI command prompts for a hospital and administrator; it does not ship a default account.

In development mode, the frontend supports registration of multiple hospital and independent clinic workspaces. Clinic workspaces save clinic profile details and their initial administrator. Each workspace has its own organization ID and tenant-scoped records. Development registration does not verify email or mobile ownership; new accounts remain marked unverified. Keep development servers on a trusted local network. Public registration and unverified login are disabled in production until an email/SMS verification provider is integrated.

Clinic login accepts email or a validated Indian mobile number. If the same credentials are used in more than one workspace, enter that workspace's code. A shared organization switcher, user memberships across multiple workspaces, refresh tokens, password reset, rate limiting, clinic logo uploads and subscription payments are not implemented.

For a fictional demo dataset, run `python -m app.cli seed-demo`. The command is idempotent and uses clearly labeled fictitious records. Start a clean production database with migrations only; do not run the demo seed.

## Start the frontend

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

The browser calls `/api`; the Vite development server forwards those requests to the FastAPI service at `http://127.0.0.1:8000`. For a deployment where frontend and API use different hosts, set `VITE_API_BASE_URL` to the API's `/api` URL and allow the frontend origin in the backend's `FRONTEND_ORIGINS` setting. The backend reads `DATABASE_URL` from `backend/.env`; run Alembic migrations from the `backend` directory before starting it.

The production build is installable as a PWA and can reopen its static application shell offline. Its service worker does not cache `/api` responses. Patient-registration drafts can be stored encrypted in this browser and manually submitted after the server returns; they are not official records until the server confirms them. All other clinical and financial operations need a live server response.

## Checks

```powershell
cd backend
pytest
```

```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Database and deployment notes

SQLite is supported for a single local hospital server. Every request is scoped to the authenticated user's `hospital_id`; client devices must connect to that one server instead of maintaining independent databases. The SQLAlchemy models and Alembic setup are PostgreSQL compatible for a future hosted deployment. Configure a strong random `SECRET_KEY`, TLS termination, restricted network access, encrypted backups, and an incident recovery procedure before deployment. See `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, and `docs/ROADMAP.md`.

