# Contributing

Issues and patches are welcome. Keep data local and runtime dependency-free where possible. File reproducible bugs with the smallest **fictional** CSV/JSON example; do not attach customer, creator or platform credentials or private exports. Include the command, version and expected vs observed behavior.

Run:
```bash
python -m pip install .
python -m unittest discover -s tests -v
reelsignal demo --out demo-output
node --test tests/dashboard.test.cjs tests/studio.test.cjs
```

Add regression tests for changed parsing, selection and metric formulas. Distinguish missing from zero and document changes in calculation semantics. Avoid platform API or scraper coupling without a clear design and privacy review. New code should be covered by the project's MIT license.

Studio endpoint tests exercise a real loopback server and the same analysis
pipeline as the CLI. Keep security boundaries intact: no arbitrary path reads,
remote bind flag, cross-origin access, external dependencies or user input
logged. The Node harness checks client logic only; visual browser testing
should use a local browser when available.
