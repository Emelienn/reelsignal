# Contributing

Issues and patches are welcome. Keep data local and runtime dependency-free where possible. File reproducible bugs with the smallest **fictional** CSV/JSON example; do not attach customer, creator or platform credentials or private exports. Include the command, version and expected vs observed behavior.

Run:
```bash
python -m pip install .
python -m unittest discover -s tests -v
reelsignal demo --out demo-output
```

Add regression tests for changed parsing, selection and metric formulas. Distinguish missing from zero and document changes in calculation semantics. Avoid platform API or scraper coupling without a clear design and privacy review. New code should be covered by the project's MIT license.
