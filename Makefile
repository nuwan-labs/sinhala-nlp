# Sinhala Traditional Medicine NLP — pipeline orchestration
#
# Determinism note: every target is a pure function of committed inputs.
# Re-running produces byte-identical outputs (see `make audit`).
#
# The Python interpreter: prefer the project venv if present, else python3.
PY := $(shell [ -x ../.venv/bin/python ] && echo ../.venv/bin/python || echo python3)
PIPE := pipeline
LEX := data/lexicons
KG := knowledge_graph

.PHONY: help text gazetteer lexicons kg validate prose-demo audit gap clean-derived

help:
	@echo "Targets:"
	@echo "  text        read Vol I from its PDF, then extract the formulas"
	@echo "  gazetteer   build data/lexicons/gazetteer.json (Block A)"
	@echo "  lexicons    rebuild materia_medica / pratinidhi / mahakashaya"
	@echo "  kg          rebuild the knowledge graph"
	@echo "  validate    run the 4-layer KG validator"
	@echo "  prose-demo  run the prose extractor on the built-in demo"
	@echo "  audit       run the determinism / exactness / completeness gates (Block E)"
	@echo "  gap         run the iteration-loop gap report (Block F)"

# ── exact text of Vol I and the structured formulas ────────────────────────
BATCHES := 151-to-200 201-to-250 251-to-300 301-to-350 351-to-400 401-to-450
text:
	$(PY) $(PIPE)/pdf_text.py
	for b in $(BATCHES); do $(PY) $(PIPE)/extract_pharma_v4.py \
	  data/rows/$${b}_rows.json data/structured/$${b}_structured.json || exit 1; done

# ── closed-vocabulary lexicons (Stage-3 reference tables) ──────────────────
lexicons:
	$(PY) $(PIPE)/extract_materia_medica.py
	$(PY) $(PIPE)/extract_pratinidhi.py
	$(PY) $(PIPE)/extract_mahakashaya.py

# ── Block A: gazetteer (depends on the lexicons above) ─────────────────────
gazetteer:
	$(PY) $(PIPE)/build_gazetteer.py

# ── knowledge graph + validation ──────────────────────────────────────────
kg:
	$(PY) $(KG)/build.py

validate:
	$(PY) validate/validate_kg.py

# ── prose extractor (Blocks B–F) ───────────────────────────────────────────
prose-demo:
	$(PY) $(PIPE)/extract_prose.py --demo

audit:
	$(PY) $(PIPE)/audit_prose.py --demo

gap:
	$(PY) $(PIPE)/gap_report.py --limit 200
