"""Superseded by report/make_figures.R (the report figures are drawn in R). Kept for reference only."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np

OUT = "research/out/"; FIG = "report/fig/"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
INK, ACC, ACC2, MUT = "#1f2a44", "#2c6e8f", "#b5562f", "#8a94a6"


def box(ax, x, y, w, h, text, fc="#eef3f8", ec=INK, fs=8.5, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK, wrap=True,
            fontweight="bold" if bold else "normal")


def arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))


# ---------- Figure: research design
fig, ax = plt.subplots(figsize=(9.2, 5.6)); ax.set_xlim(0, 10); ax.set_ylim(0, 6.2); ax.axis("off")
box(ax, 0.1, 4.9, 2.2, 1.0, "Ayurvedic Pharmacopoeia\nof Sri Lanka (Vol. I)\nformula section, pp. 172-443", "#f6efe6")
box(ax, 2.8, 4.9, 2.2, 1.0, "OCR + layout parsing\n(existing pipeline)", "#f6efe6")
box(ax, 5.5, 4.9, 2.2, 1.0, "Structured corpus\n701 formulas, 6 fields\n61.7k tokens", "#f6efe6", bold=True)
box(ax, 8.0, 4.9, 1.9, 1.0, "Reference lists\nmateria medica,\ndisease terms, units", "#f6efe6")
for a, b in ((2.3, 2.8), (5.0, 5.5)):
    arrow(ax, a, 5.4, b, 5.4)
arrow(ax, 8.0, 5.4, 7.7, 5.4)
box(ax, 0.1, 2.9, 2.3, 1.4, "RQ1  Register\ncharacterisation\nLNRE fits, constructions,\nJSD separation vs\nsize-matched baselines")
box(ax, 2.6, 2.9, 2.3, 1.4, "RQ2  Segmentation\n27 segmentations x 3 seeds\nRényi efficiency vs\nextraction F\n(partial correlation)")
box(ax, 5.1, 2.9, 2.3, 1.4, "RQ3  Distant supervision\nfield position + lists,\nPU masking, BiLSTM;\nopen vs closed class,\nretention vs extraction")
box(ax, 7.6, 2.9, 2.3, 1.4, "RQ4  Cross-lingual\nIAST bridge; ByT5-Sanskrit\nvs byt5-base vs SinBERT;\nmodel x etymology\ninteraction")
for x in (1.25, 3.75, 6.25, 8.75):
    arrow(ax, 6.6, 4.9, x, 4.3)
arrow(ax, 4.9, 3.6, 5.1, 3.6); ax.text(5.0, 2.72, "adopted unit", ha="center", fontsize=7, color=MUT)
box(ax, 0.1, 1.2, 4.6, 1.2, "Baselines: Sinhala Wikipedia (1.5M tokens), NLPC news (254k),\nparliamentary order papers (control), sinhala-commons web\nand Health register (robustness); interpolated to register size", "#eef6ef", fs=7.8)
arrow(ax, 1.25, 2.4, 1.25, 2.9)
box(ax, 5.1, 1.2, 4.8, 1.2, "Gold evaluation sets (guidelines, Gwet's AC1):\ndev 80 formulas (decisions) | blind test 60 (scored once)\nMonier-Williams etymology labels for RQ4", "#eef6ef", fs=7.8)
arrow(ax, 6.25, 2.4, 6.25, 2.9); arrow(ax, 8.75, 2.4, 8.75, 2.9)
box(ax, 1.9, 0.05, 6.2, 0.8, "Deliverables: register description, segmentation study, extraction results,\nevaluation set + guidelines, cleaned corpus, knowledge graph (in support)", "#fbf6e9", fs=7.8)
plt.tight_layout(); plt.savefig(FIG + "fig_design.png", dpi=220); plt.close()

# ---------- Figure: evaluation protocol / data splits
fig, ax = plt.subplots(figsize=(9, 2.6)); ax.set_xlim(0, 701); ax.set_ylim(0, 3); ax.axis("off")
ax.barh(2.2, 561, left=0, height=0.5, color="#d7e3ee", ec=INK); ax.text(280, 2.2, "train (RQ2): 561 formulas, distant labels only", ha="center", va="center", fontsize=8.5)
ax.barh(2.2, 80, left=561, height=0.5, color="#f3d9c9", ec=INK); ax.text(601, 2.2, "dev 80", ha="center", va="center", fontsize=8.5)
ax.barh(2.2, 60, left=641, height=0.5, color="#c9e7cf", ec=INK); ax.text(671, 2.2, "test 60", ha="center", va="center", fontsize=8.5)
ax.barh(1.2, 641, left=0, height=0.5, color="#d7e3ee", ec=INK); ax.text(320, 1.2, "train (RQ3, RQ4): 641 formulas (dev's gold labels never used for training)", ha="center", va="center", fontsize=8.5)
ax.barh(1.2, 60, left=641, height=0.5, color="#c9e7cf", ec=INK); ax.text(671, 1.2, "test 60", ha="center", va="center", fontsize=8.5)
ax.text(0, 2.7, "RQ2 decisions: dev gold, 3 seeds, epoch 30 (pre-registered)", fontsize=8.5, color=INK)
ax.text(0, 0.55, "RQ3 / RQ4 answers: blind test gold, scored once; paired bootstrap over formulas; negative outcome fixed in advance", fontsize=8.5, color=INK)
plt.tight_layout(); plt.savefig(FIG + "fig_protocol.png", dpi=220); plt.close()

# ---------- Figure: RQ1 lexical intervals (word level, half-N subsampling)
r1 = json.load(open(OUT + "rq1.json"))["A_lexical"]["units"]["word"]
rc = json.load(open(OUT + "rq1_commons.json"))["A_lexical"]["units"]["word"]
rows = [("Formula register", r1["register"]["half_N"]["subsample_ci"])]
for b, lab in (("wiki", "Wikipedia"), ("news", "News (NLPC)")):
    rows.append((lab, r1["baselines"][b]["half_N"]["subsample_ci"]))
for b, lab in (("commons_web", "Commons: web"), ("commons_health", "Commons: Health")):
    rows.append((lab, rc["baselines"][b]["half_N"]["subsample_ci"]))
fig, axs = plt.subplots(1, 3, figsize=(9.2, 2.8))
for ax, (m, lab) in zip(axs, (("V", "Types V at N/2"), ("P", "Productivity P = V1/N"), ("beta", "Heaps exponent β"))):
    for i, (name, ci) in enumerate(rows[::-1]):
        lo, hi = ci[m]; c = ACC2 if name == "Formula register" else ACC
        ax.plot([lo, hi], [i, i], color=c, lw=5, solid_capstyle="butt")
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([n for n, _ in rows[::-1]] if ax is axs[0] else [""] * len(rows))
    ax.set_title(lab, fontsize=9); ax.grid(axis="x", color="#e6e6e6")
plt.tight_layout(); plt.savefig(FIG + "fig_rq1.png", dpi=220); plt.close()

# ---------- Figure: RQ2 F vs granularity, and vs Rényi efficiency
t = json.load(open(OUT + "proto_rq2.json"))["table"]
fam_col = {"bpe": ACC, "unigram": "#6b8e23", "byte": ACC2, "codepoint": ACC2, "grapheme": ACC2, "akshara": ACC2, "word": ACC2}
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.2))
for row in t:
    F = np.array(row["F"]["30"]); fam = row["family"]
    mk = "o" if row["kind"] == "sp" else "s"
    fc = fam_col.get(fam, MUT) if row.get("data") != "reg" else "white"
    for ax, x in ((axs[0], row["units_per_word"]), (axs[1], row["renyi_2.5"])):
        ax.errorbar(x, F.mean(), yerr=F.std(ddof=1), fmt=mk, color=fam_col.get(fam, MUT), mfc=fc, ms=5, capsize=2, lw=0.8)
    if row["kind"] == "fixed":
        axs[0].annotate(row["name"], (row["units_per_word"], F.mean()), xytext=(4, -10), textcoords="offset points", fontsize=7)
axs[0].set_xscale("log"); axs[0].set_xlabel("units per word (log)"); axs[0].set_ylabel("dev micro-F (epoch 30, mean ± SD)")
axs[1].set_xlabel("Rényi efficiency (α = 2.5)")
for ax in axs: ax.grid(color="#eeeeee")
axs[0].plot([], [], "o", color=ACC, label="BPE"); axs[0].plot([], [], "o", color="#6b8e23", label="Unigram")
axs[0].plot([], [], "s", color=ACC2, label="fixed unit"); axs[0].plot([], [], "o", color=MUT, mfc="white", label="register-only tokenizer")
axs[0].legend(fontsize=7, frameon=False, loc="lower center")
plt.tight_layout(); plt.savefig(FIG + "fig_rq2.png", dpi=220); plt.close()

# ---------- Figure: RQ3 cells (revised: position-controlled primary cell)
r3 = json.load(open(OUT + "rq3_refined.json"))
cells = [("all", r3["exact"]["all"]), ("out-of-list", r3["exact"]["out"]),
         ("out-of-list unseen\n(positions mixed)", r3["exact"]["out|unseen"]),
         ("out-of-list unseen\nhome field (primary)", r3["exact"]["out|unseen|home"]),
         ("primary,\n1-2 train formulas", r3["exact"]["out|f1-2|home"]),
         ("primary,\noverlap match", r3["overlap"]["out|unseen|home"])]
ing = [c["F_ING"] for _, c in cells]; ind = [c["F_IND"] for _, c in cells]
fig, ax = plt.subplots(figsize=(8.8, 3.1)); x = np.arange(len(cells))
ax.bar(x - 0.18, ing, 0.36, color=ACC, label="ingredient (open class)"); ax.bar(x + 0.18, ind, 0.36, color=ACC2, label="indication (closed core)")
for i, (a, b) in enumerate(zip(ing, ind)):
    ax.text(i - 0.18, a + 0.01, f"{a:.2f}", ha="center", fontsize=7); ax.text(i + 0.18, b + 0.01, f"{b:.2f}", ha="center", fontsize=7)
ax.axvspan(2.55, 3.45, color="#f3e7da", zorder=0)
ax.set_xticks(x); ax.set_xticklabels([c for c, _ in cells], fontsize=7.5); ax.set_ylim(0.5, 1.02); ax.set_ylabel("test F (5 seeds)")
ax.legend(frameon=False, fontsize=8, loc="upper right"); ax.grid(axis="y", color="#eeeeee")
plt.tight_layout(); plt.savefig(FIG + "fig_rq3.png", dpi=220); plt.close()

# ---------- Figure: RQ4 interaction
enc = [("ByT5-Sanskrit @ IAST", 0.855, 0.871), ("byt5-base @ IAST", 0.855, 0.873), ("SinBERT @ Sinhala", 0.690, 0.808), ("SinBERT @ IAST", 0.587, 0.656)]
fig, ax = plt.subplots(figsize=(6.2, 3.2))
cols = [ACC2, ACC, "#6b8e23", MUT]
for (n, s, o), c in zip(enc, cols):
    ax.plot([0, 1], [s, o], "-o", color=c, label=n, lw=1.6, ms=5)
ax.set_xticks([0, 1]); ax.set_xticklabels(["Sanskrit-derived terms", "other terms"]); ax.set_xlim(-0.3, 1.9)
ax.set_ylabel("test F (3 seeds)"); ax.legend(frameon=False, fontsize=7.5, loc="center right"); ax.grid(axis="y", color="#eeeeee")
plt.tight_layout(); plt.savefig(FIG + "fig_rq4.png", dpi=220); plt.close()

# ---------- Figure: pilot v1 learning curves (distant-label score vs gold score)
import glob, os
fig, ax = plt.subplots(figsize=(7.6, 3.0))
cols = {"akshara": ACC2, "word": ACC, "byte": MUT, "bpe-4000+wiki": "#6b8e23"}
for fpath in sorted(glob.glob("research/out/runs/pilot_v1_rawlabels/*.json")):
    d = json.load(open(fpath)); name = d["config"]; c = cols.get(name, INK)
    ep = sorted(int(e) for e in d["curve"])
    ax.plot(ep, [d["curve"][str(e)]["silver"]["micro_all"] for e in ep], "--", color=c, lw=1.2)
    ax.plot(ep, [d["curve"][str(e)]["gold"]["micro_all"] for e in ep], "-o", color=c, lw=1.6, ms=3, label=name)
ax.set_xlabel("epoch"); ax.set_ylabel("micro-F"); ax.grid(color="#eeeeee")
ax.plot([], [], "--", color=INK, label="vs distant labels"); ax.plot([], [], "-", color=INK, label="vs development gold")
ax.legend(fontsize=7, frameon=False, ncol=2, loc="center right")
plt.tight_layout(); plt.savefig(FIG + "fig_pilot.png", dpi=220); plt.close()

# ---------- Figure: timeline (Gantt)
tasks = [("Ph1 Corpus, baselines, RQ1, pilot annotation", 0, 3, 0, 3.5, True),
         ("Ph2 Segmentation sweep (RQ2)", 2, 6, 2.5, 4.5, True),
         ("RQ2 redesign (fixed vocabulary)", 4.5, 5.5, None, None, False),
         ("Human verification + 2nd annotator (AC1)", 4.5, 6, None, None, False),
         ("Ph3 Guidelines, gold sets, extraction (RQ3)", 4, 9, 4, 4.5, True),
         ("Ph4 Cross-lingual transfer (RQ4)", 7, 10, None, None, False),
         ("Ph5 Consolidation, KG, dissertation", 8, 12, None, None, False)]
fig, ax = plt.subplots(figsize=(9.2, 3.0))
for i, (n, ps, pe, as_, ae, done) in enumerate(tasks[::-1]):
    ax.barh(i, pe - ps, left=ps, height=0.35, color="#d7e3ee", ec=ACC, lw=0.8)
    if as_ is not None:
        ax.barh(i - 0.0, ae - as_, left=as_, height=0.18, color=ACC2)
ax.axvline(4.5, color=INK, ls="--", lw=1); ax.text(4.55, len(tasks) - 0.4, "interim (end Nov 2026)", fontsize=7.5)
ax.set_yticks(range(len(tasks))); ax.set_yticklabels([t[0] for t in tasks[::-1]], fontsize=7.5)
months = ["Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul"]
ax.set_xticks(np.arange(12) + 0.5); ax.set_xticklabels(months, fontsize=7.5); ax.set_xlim(0, 12)
ax.barh([], [], color="#d7e3ee", ec=ACC, label="planned (proposal)"); ax.barh([], [], color=ACC2, label="completed")
ax.legend(frameon=False, fontsize=7.5, loc="lower right"); ax.grid(axis="x", color="#eeeeee")
plt.tight_layout(); plt.savefig(FIG + "fig_timeline.png", dpi=220); plt.close()
print("ok")
