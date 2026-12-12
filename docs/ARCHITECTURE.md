# Architecture

## Runtime shape

```text
React 18 + TypeScript + Vite
  React Router / Axios / Hook Form + Zod / Recharts / Dexie encrypted draft store
                    │ HTTPS or trusted organization LAN
                    ▼
FastAPI + Pydantic v2 + JWT + Argon2
                    │ SQLAlchemy 2 + Alembic
                    ▼
SQLite on one organization server (PostgreSQL-compatible model layer)
```

The SQLite file on the hospital server is authoritative. Browsers never open that file directly. The PWA caches only static shell assets. Patient registration supports encrypted local drafts with explicit online submit; they are not server records until confirmed. Broader offline writes must keep encrypted drafts separate from server-confirmed clinical records and use idempotent synchronization with conflict review.

## Boundaries

- `backend/app/models.py`: tenant-owned relational records and constraints.
- `backend/app/routers/`: HTTP endpoints, grouped by workflow.
- `backend/app/security.py`: password hashing, token issuance, role checks.
- `backend/app/services/`: audit and transactional domain operations.
- `frontend/src/pages/`: role-aware screens backed by APIs.
- `backend/migrations/`: schema change history.

Tenant-owned records carry a `hospital_id`; this column is the organization ID for both hospitals and independent clinics. The `hospitals` table stores the organization type and clinic profile in the current schema. Child records inherit scope through their organization-owned parent. The API derives the identifier from the validated bearer token, never from an untrusted request body. Clinic routes for disabled modules are blocked server-side. PostgreSQL Row Level Security is not assumed in SQLite mode; application queries are tenant-scoped and require a separate security review before deployment.

Development registration can create multiple isolated organization rows. Email/SMS verification is unavailable: registration sets a new admin account to unverified, allows it only in development, and does not claim ownership verification. Production self-registration is disabled. Login accepts email or Indian mobile; an organization code disambiguates credentials present in multiple workspaces. One account's multi-organization membership and an authenticated organization switcher are not implemented.

