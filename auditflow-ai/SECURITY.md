# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability in AuditFlow AI, please report it privately to your organization's security contact rather than opening a public issue.

## Implemented Security Controls
- **Authentication**: Argon2id password hashing, JWT access/refresh tokens with session tracking and revocation.
- **Authorization**: Backend-enforced RBAC (`org_admin`, `trade_operator`, `compliance_reviewer`, `auditor`) and strict organization-level data isolation.
- **File Upload Safety**: Magic-byte signature verification, MIME validation, SHA-256 hashing, size/page limits, path traversal protection, and non-executable private storage.
- **AI Prompt Injection Resistance**: Untrusted document text is isolated inside structured delimiters and validated against strict Pydantic schemas with source-evidence verification.
- **Audit Logging**: Append-oriented audit events for authentication, document uploads, reviews, corrections, and report exports without logging secrets or passwords.
