# Security and privacy rules

- Hash passwords with argon2 or bcrypt. Never store or return plaintext passwords.
- Use JWT access + refresh tokens with secure session management (token revocation/rotation, logout, email verification, forgot/reset password, duplicate-account prevention, account deletion).
- Validate all inputs via Pydantic schemas. Protect against SQL injection (parameterized ORM queries), XSS, and unsafe file uploads (MIME/magic-byte type, size, and content checks).
- Rate limiting, request timeouts, graceful external API failure handling, health-check endpoints, and structured error/audit logging.
- Auth middleware and strict RBAC: customers can only access their own records (test explicitly for IDOR).
- Admin panel: separate login flow, no public admin registration, brute-force lockout protection, optional 2FA, immutable audit logs, no remote command execution, and no exposed server secrets. Admins must never see plaintext passwords or unrestricted private health data.
- Explicit user consent before collecting optional sensitive health data (age, weight, height, blood group, health conditions, allergies, goals) and before sending any label image to external AI.
- API keys, JWT secrets, DB credentials, and Android signing keys live only in `.env` or secure local env vars. Maintain `.env.example`. Never commit secrets.
- Enforce HTTPS in production. Flutter Android app must use a configurable runtime/build API base URL (never hardcoded localhost in release builds).
- PDF reports and shared summaries must not leak unnecessary private health information.
