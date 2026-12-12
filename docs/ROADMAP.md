# SmartCare delivery roadmap

Implementation order follows the product brief. A phase is considered complete only after its workflows, permission checks, database constraints and automated tests have run.

| Phase | Scope | Status |
|---|---|---|
| 1 | Hospital and clinic registration, email/mobile login, tenant setup, departments, staff/doctors, patient registration | Core organization registration/login implemented; verification provider, refresh/revocation and multi-organization membership remain open |
| 2 | Appointments, walk-ins, token queue, consultation, follow-up | Implemented and tested for development |
| 3 | Admissions, wards, beds, allocation and transfer history | Implemented and tested for development |
| 4 | Nursing observations/tasks and emergency intake | Implemented and tested for development |
| 5 | Pharmacy inventory and laboratory order/result verification | Implemented and tested for development |
| 6 | Invoice issue, payments and discharge clearance | Implemented and tested for development |
| 7 | Radiology and OT booking | Implemented and tested for development |
| 8 | Insurance, HR and procurement | Implemented and tested for development |
| 9 | Aggregate reports, static PWA shell, AI documentation and offline drafts | Reports/PWA shell and encrypted patient-registration drafts implemented; broader sync and AI pending |
| 10 | Security, performance, backup/restore and deployment review | Setup guidance exists; independent review and production deployment pending |

## Acceptance rules

- Each endpoint enforces role authorization and the authenticated hospital boundary.
- Clinical and financial actions are auditable and use transactions where needed.
- Bed allocation and appointment token assignment are protected by database constraints and concurrency tests.
- Demo data is synthetic, labeled and idempotent; empty installations do not appear populated.
- No certification, clinical validity or production readiness is claimed without independent verification.

## Verified scope and open work

- The PWA service worker caches the app shell and hashed static assets only. It bypasses `/api` requests. Patient-registration drafts are separately encrypted in browser IndexedDB and require a user to review and explicitly submit online; other clinical writes are not queued.
- Report exports contain aggregate counts and finance totals for authorized finance roles; they do not contain patient identifiers.
- Pharmacy dispenses are server transactions that consume unexpired batches by earliest expiry and create an issued invoice. They do not replace prescription review, medicine reconciliation or a pharmacy's regulatory workflow.
- Lab and radiology results require a separate authorized reviewer before release. Reference ranges, analyzer interfaces and diagnostic validity are not supplied.
- Insurance review records a claim decision only. It does not create a payment or settle an invoice; received money must be entered as a payment.
- Automatic offline work queues, conflict resolution/sync, voice documentation, AI, radiology image storage, analyzer integrations, payment-gateway integrations, PDF exports, invoice credits/refunds, full HR/payroll, expanded procurement controls, server-side encryption at rest, backup restore drills and external security review remain open.
- Clinic registration stores the practice profile and feature flags. Clinic dashboard, navigation and backend routes hide/block hospital-only modules; billing/revenue/follow-up dashboard totals and incremental clinic onboarding checklist remain open. Clinic logo accepts a URL; upload/hosting is not implemented.
- Development registration is available only outside production and leaves email/mobile ownership unverified. No verification provider, password reset, refresh tokens, server-side logout revocation, rate limiting or shared organization switcher is implemented.

