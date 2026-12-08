# Engineering and testing rules

- Keep modules clean, typed, and well-structured. Avoid duplicating business logic between customer app, admin panel, and website — centralize domain logic in the FastAPI backend.
- Database: PostgreSQL is the primary persistent database, managed with SQLAlchemy models and Alembic migrations, proper foreign keys, constraints, and indexes, plus documented backup/restore scripts.
- Test every major feature before marking it done. Test several food categories (biscuits, noodles, beverages, dairy, snacks, sweets), not a single product.
- Keep `PROGRESS.md` as the source of truth with sections: `Implemented`, `Tested`, `Partially working`, `Pending`, `Blockers`.
- After each phase report: completed functionality, files created, files modified, tests actually run and exact results, remaining issues, blockers, and next priority.
- State clearly which terminal (PowerShell or VS Code terminal) to use for any user-run command and how to verify the feature.
- After each major module, include a brief plain-language explanation of the concepts used.
- Run independent tasks in parallel only when editing separate files.
- Do not mark the project complete until backend, PostgreSQL database, ML/OCR engine, customer Android APK, admin panel, and public website are each verified and tested.
