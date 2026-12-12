# Security and clinical safety notes

SmartCare is a development foundation. It is not certified, and this repository does not establish compliance with ABDM, HIPAA, DPDP, NABH, ISO or any other standard.

Before storing real patient data:

- Keep development registration on a trusted local network. Multiple hospital and clinic workspaces can be registered in development; new administrator accounts are explicitly marked unverified because no email/SMS provider is configured. Production self-registration and unverified sign-in are disabled. Do not expose the development registration endpoint publicly.
- Set a unique high-entropy `SECRET_KEY`, run behind TLS, and restrict access to the hospital LAN or an authenticated gateway.
- Enforce OS access controls and encrypted, tested backups for the SQLite database and uploaded documents.
- Review tenant isolation, session revocation, rate limiting, audit-log retention, incident response and least-privilege roles. User accounts currently belong to one workspace; secure multi-workspace memberships and switching are not implemented. Enter the organization code at login when the same email/mobile is registered in more than one workspace.
- Validate local privacy, consent, retention and breach-notification obligations with qualified counsel/security reviewers.
- Require clinician review of notes, prescriptions, test results, triage and discharge summaries.
- Keep AI features disabled until an approved provider, data-processing arrangement and retention configuration are in place.
- Treat local SQLite data as unencrypted at rest. Restrict file access and add an approved encryption/backup design before real records are used.
- Use individual staff accounts, promptly disable leavers, and review administrator activity and audit-log retention.
- Validate payment handling, invoice corrections, insurance submissions and pharmacy inventory controls against local operational policies.
- The PWA service worker caches only static UI files and bypasses API responses. Patient-registration drafts use AES-GCM encryption with a non-exportable browser key stored in the same origin's IndexedDB; this does not protect against same-origin script compromise or replace device controls. Draft submission is manual, and conflict resolution is not automated.
- Run the automated test suite before deployment, then arrange an independent threat model and security assessment. Passing the included tests is not a security certification.

No AI output should diagnose, prescribe, triage, verify a result, administer a medicine or approve a discharge. Such steps require an authorized human and an auditable server-side confirmation.

The implementation has no rate limiting, refresh-token issuance/rotation, password reset, server-side logout revocation, field-level encryption, backup automation, restore drill, malware scanning or external security review. Clinic logo URLs are supported; file upload/hosting is not. JWTs are short-lived and held in browser `sessionStorage`; this does not mitigate an active XSS vulnerability.

