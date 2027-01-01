# Security & privacy

ReelSignal performs no external network calls, logins or telemetry. The CLI reads specified local CSV/JSON paths and writes local outputs. Studio uses only its loopback HTTP endpoint. Treat exports and reports as private unless reviewed; metadata and stats may identify accounts.

For malformed or malicious data, the project rejects ambiguous required columns and invalid types, escapes HTML, emits a restrictive content security policy, mitigates spreadsheet formula-like text and does not invoke subprocesses based on input. It will refuse direct input overwrite and symbolic-link targets. No guarantee is made against all browser or spreadsheet behaviors; do not open unknown files with sensitive external data access enabled.

The project has no private external disclosure channel yet. For a vulnerability, avoid including actual secrets or private exports; use a minimal synthetic reproduction, and contact the maintainers privately through the repository if a security reporting channel is enabled. Otherwise open an issue describing the impact at a high level and request a private disclosure channel.

## Studio threat model

Studio is for a trusted local single-user environment. It binds only to
`127.0.0.1`, verifies the exact Host header, exact browser Origin and
per-process token for POST /api/report, rejects cross-origin requests, uses no
CORS, and serves only explicit static paths. A request can contain text
snapshots, not arbitrary local paths. File contents are parsed in memory
without application persistence or request logging; no source IDs or private
exports are included in the repository. Reports and downloads remain in the
browser until cleared or closed. Browser/OS behavior such as swap, cache,
download history and extensions is outside the tool's guarantees.

Studio bounds input, request and response sizes, row/post count and concurrent
report work; local heavy datasets can still consume resources. The generated
report escapes user strings, restricts network and script access with CSP and
is previewed in a sandboxed iframe with no same-origin access. Downloaded
HTML is self-contained with an embedded trusted script hash. The Studio shell
uses same-origin scripts and a local-only CSP, frame denial, no-store
responses and no external assets. The protocol is plain HTTP on loopback,
not TLS or a remote login. Don't expose the port via proxy/tunnel, deploy it
on a server, or treat local OS users or privileged browser extensions as
untrusted tenants.
