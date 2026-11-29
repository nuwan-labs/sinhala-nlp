"""RQ1 robustness: repeat the lexical (A) and constructional (B) tests against
two sinhala-commons baselines -- general web text and the near-topic Health
register (modern Sinhala health writing).  The Health control asks whether the
restriction is a property of the formula register or simply of medical topic.

    python -m research.rq1_commons [--fast]
"""
from __future__ import annotations

import argparse
import time

from . import baselines as B
from . import common as C
from . import rq1


def main(fast=False):
    B.BASELINES, B.PRIMARY = dict(B.EXTRA), tuple(B.EXTRA)
    n_boot, n_rep = (40, 40) if fast else (200, 200)
    rng = C.rng(11)
    rows = C.read_jsonl(C.RDATA / "formulas.jsonl")
    t0 = time.time()
    res = {"settings": {"n_boot": n_boot, "n_rep": n_rep,
                        "baseline_tokens": {b: sum(len(d.split()) for d in fn()) for b, fn in B.EXTRA.items()},
                        "source": "heymeowcat/sinhala-commons (web/test sanitized_crawl 'web'; minuri_diverse 'Health')"}}
    res["B_constructional"] = rq1.constructional_dimension(rows, n_rep, rng)
    res["A_lexical"] = rq1.lexical_dimension(rq1.register_docs(rows), None, n_boot, n_rep, rng, print)
    res["summary"] = {"lexical_by_measure": res["A_lexical"]["verdict_by_measure"],
                      "closing_predicates_restricted": res["B_constructional"]["closing_predicate_k2"]["restricted"],
                      "process_chains_restricted": res["B_constructional"]["process_verb_chains"]["restricted"],
                      "runtime_s": time.time() - t0}
    C.dump(res, C.OUT / ("rq1_commons_fast.json" if fast else "rq1_commons.json"))
    print(res["summary"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--fast", action="store_true")
    main(**vars(ap.parse_args()))
