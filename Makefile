PYTHON ?= python3
.PHONY: test verify plots

test:
	$(PYTHON) -m unittest discover -s tests

verify: test
	@set -eu; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	$(PYTHON) report.py --dest "$$tmp"; \
	$(PYTHON) load_report.py --dest "$$tmp"; \
	$(PYTHON) stale_report.py --dest "$$tmp"; \
	for path in results/*.csv; do cmp "$$path" "$$tmp/$$(basename "$$path")"; done; \
	for path in "$$tmp"/*.csv; do test -f "results/$$(basename "$$path")"; done; \
	status=0; $(PYTHON) report.py --enforce --dest "$$tmp" || status=$$?; \
	test "$$status" = 2; echo "Tables match and the example release is blocked."

plots:
	$(PYTHON) plot.py
