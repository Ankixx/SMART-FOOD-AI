---
description: Phase 1 - Environment audit, architecture, repository structure, database design and project initialization
---

# Phase 1: Fresh Project Initialization

1. Audit the local Windows development environment (Python, Node.js, npm, PostgreSQL, Flutter/Dart, Android SDK/JDK, Tesseract, Docker, Git) and record exact versions and missing blockers.
2. Ensure `GEMINI.md`, `.agents/rules/*.md`, `.agents/workflows/*.md`, and `.antigravityignore` reflect the greenfield architecture and preferred stack.
3. Design the full system architecture and PostgreSQL database schema (`docs/ARCHITECTURE.md`), covering users, sessions, optional health profiles, family profiles, products, nutrition facts, ingredients, additives, allergens, scans, OCR/ML artifacts, recommendations, grocery lists, saved items, complaints, admin roles/audit logs, feature flags, announcements, and APK releases.
4. Initialize the repository structure (`backend/`, `apps/admin-web/`, `apps/public-web/`, `mobile/`, `docs/`, `scripts/`), `.env.example`, and `backups/` directory.
5. Implement initial FastAPI backend skeleton (config, health endpoints, OpenAPI metadata, SQLAlchemy models, Alembic configuration, security primitives) and initial React + Tailwind scaffolding (and Flutter scaffolding if toolchain is installed, or documented scaffold/blocker if not).
6. Run automated tests and checks, create `DEVELOPMENT_AUDIT.md` and `PROGRESS.md`, and report verified results and blockers.
