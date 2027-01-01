# Security & privacy

ReelSignal performs no network calls, logins or telemetry. It reads specified local CSV/JSON paths and writes local outputs. Treat exports and reports as private unless reviewed; metadata and stats may identify accounts.

For malformed or malicious data, the project rejects ambiguous required columns and invalid types, escapes HTML, emits a restrictive content security policy, mitigates spreadsheet formula-like text and does not invoke subprocesses based on input. It will refuse direct input overwrite and symbolic-link targets. No guarantee is made against all browser or spreadsheet behaviors; do not open unknown files with sensitive external data access enabled.

The project has no private external disclosure channel yet. For a vulnerability, avoid including actual secrets or private exports; use a minimal synthetic reproduction, and contact the maintainers privately through the repository if a security reporting channel is enabled. Otherwise open an issue describing the impact at a high level and request a private disclosure channel.
