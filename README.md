# Student Support Portal — development prototype
Windows PowerShell, from extracted folder:

1. Run create_databases.sql in SSMS using an authorised provisioning account. Configure restricted database access for the application account; do not use sa. SQL Server only.
2. `python -m venv .venv`
3. `\.venv\Scripts\python.exe` is not the relative path; use ` .\.venv\Scripts\python.exe -m pip install -r requirements.txt` (without leading space).
4. ` .\.venv\Scripts\python.exe setup_env.py` generates .env with unique keys. Edit both ODBC strings and SMTP settings. ODBC 18 requires a trusted server certificate; configure trust properly. Never commit .env.
5. ` .\.venv\Scripts\python.exe -m flask --app app init-db`
6. ` .\.venv\Scripts\python.exe -m flask --app app create-admin`
7. ` .\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1`
8. Open http://127.0.0.1:5000. First login verifies email, second login requires fresh OTP. Admin creates staff accounts. Students register themselves.

Local HTTP only: HTTPS=0. For deployment use a TLS-enabled reverse proxy and production WSGI server, HTTPS=1, restricted database accounts and shared rate limiter. Do not use real student data before security review.

Limitations: no live SQL Server or SMTP verification was performed here. No password recovery, notification centre, full migration framework, separate service illustrations, immutable audit store, or concurrency-safe case updates. Rate limiting is process-local. Cross-database operations are not distributed transactions. Student identity is self-asserted. Dashboard mockups are approximated, not pixel-identical. This is a prototype, not a production-ready or complete assessment submission. See docs/assessment.md for remaining work. Open means new for staff; admin Open aggregates all nonclosed requests.
