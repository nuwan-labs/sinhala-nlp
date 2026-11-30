# Figures for the interim report, drawn with ggplot2 from research/out/*.json.
# Run from the repository root:  Rscript report/make_figures.R
suppressPackageStartupMessages({
  library(ggplot2); library(jsonlite); library(dplyr); library(tidyr); library(patchwork)
})

OUT <- "research/out/"; FIG <- "report/fig/"
FONT <- "Liberation Sans"  # metric-compatible with Arial (the report font)
theme_report <- function(base = 9) {
  theme_bw(base_size = base, base_family = FONT) +
    theme(panel.grid.minor = element_blank(),
          panel.grid.major = element_line(colour = "grey90", linewidth = 0.3),
          strip.background = element_rect(fill = "white", colour = "black"),
          legend.key = element_blank(), plot.title = element_text(size = base, face = "bold"))
}
INK <- "#1f2a44"; TEAL <- "#2c6e8f"; RUST <- "#b5562f"; OLIVE <- "#6b8e23"; GREY <- "#8a94a6"
SOURCE <- "#f6efe6"; RQFILL <- "#eef3f8"; EVAL <- "#eef6ef"; DELIV <- "#fbf6e9"
save <- function(p, name, w, h) ggsave(paste0(FIG, name), p, width = w, height = h, dpi = 300, bg = "white")

# ---------------------------------------------------------------- design diagram
box <- function(x, y, w, h, label, fill = "white", face = "plain", size = 2.35)
  list(annotate("rect", xmin = x, xmax = x + w, ymin = y, ymax = y + h, fill = fill, colour = INK, linewidth = 0.4),
       annotate("text", x = x + w / 2, y = y + h / 2, label = label, size = size, family = FONT, fontface = face, lineheight = 0.95, colour = INK))
arr <- function(x1, y1, x2, y2)
  annotate("segment", x = x1, y = y1, xend = x2, yend = y2, linewidth = 0.4,
           colour = INK, arrow = arrow(length = unit(0.12, "cm"), type = "closed"))

p_design <- ggplot() + coord_cartesian(xlim = c(0, 10), ylim = c(0, 6.2), expand = FALSE) + theme_void() +
  box(0.1, 4.9, 2.2, 1.0, "Ayurvedic Pharmacopoeia\nof Sri Lanka (Vol. I)\npp. 172–443", SOURCE) +
  box(2.8, 4.9, 2.2, 1.0, "OCR + layout parsing\n(existing pipeline)", SOURCE) +
  box(5.5, 4.9, 2.2, 1.0, "Structured corpus\n701 formulas, 6 fields\n61.7k tokens", "#ead9c2", "bold") +
  box(8.0, 4.9, 1.9, 1.0, "Reference lists\nmateria medica,\ndisease terms, units", SOURCE) +
  arr(2.3, 5.4, 2.8, 5.4) + arr(5.0, 5.4, 5.5, 5.4) + arr(8.0, 5.4, 7.7, 5.4) +
  box(0.1, 2.9, 2.3, 1.4, "RQ1  Register\ncharacterisation\nLNRE fits, constructions,\nJSD vs size-matched\nbaselines", RQFILL) +
  box(2.6, 2.9, 2.3, 1.4, "RQ2  Segmentation\n27 segmentations × 3 seeds\nRényi efficiency vs F\n(partial correlation)", RQFILL) +
  box(5.1, 2.9, 2.3, 1.4, "RQ3  Distant supervision\nlayout + lists, PU masking,\nBiLSTM; open vs closed\nclass; unseen entities", RQFILL) +
  box(7.6, 2.9, 2.3, 1.4, "RQ4  Cross-lingual\nIAST input; ByT5-Sanskrit\nvs byt5-base vs SinBERT;\nmodel × etymology", RQFILL) +
  arr(6.6, 4.9, 1.25, 4.3) + arr(6.6, 4.9, 3.75, 4.3) + arr(6.6, 4.9, 6.25, 4.3) + arr(6.6, 4.9, 8.75, 4.3) +
  arr(4.9, 3.6, 5.1, 3.6) + annotate("text", x = 5.0, y = 2.72, label = "adopted unit", size = 2.1, family = FONT, colour = RUST) +
  box(0.1, 1.2, 4.6, 1.2, "Baselines: Sinhala Wikipedia, NLPC news,\norder papers (control), sinhala-commons web\nand Health (robustness); interpolated to size", EVAL, size = 2.25) +
  arr(1.25, 2.4, 1.25, 2.9) +
  box(5.1, 1.2, 4.8, 1.2, "Gold evaluation sets (guidelines, Gwet's AC1):\ndev 80 (decisions); exploratory test 60; fresh test 60;\nMonier-Williams etymology labels (RQ4)", EVAL, size = 2.25) +
  arr(6.25, 2.4, 6.25, 2.9) + arr(8.75, 2.4, 8.75, 2.9) +
  box(1.9, 0.05, 6.2, 0.8, "Deliverables: register description, segmentation study, extraction results,\nevaluation set and guidelines, cleaned corpus, knowledge graph", DELIV, size = 2.25)
save(p_design, "fig_design.png", 6.3, 4.4)

# ---------------------------------------------------------------- data splits
splits <- tibble::tribble(
  ~row, ~start, ~end, ~label, ~fill,
  "RQ2", 0, 561, "train: 561 formulas, distant labels only", "#d7e3ee",
  "RQ2", 561, 641, "dev 80", "#f3d9c9",
  "RQ2", 641, 701, "exploratory\ntest 60", "#e6efd9",
  "RQ3 / RQ4", 0, 641, "train: 641 formulas, distant labels only (incl. dev and exploratory test)", "#d7e3ee",
  "RQ3 / RQ4", 641, 701, "fresh\ntest 60", "#c9e7cf")
splits$row <- factor(splits$row, levels = c("RQ3 / RQ4", "RQ2"))
p_protocol <- ggplot(splits) +
  geom_rect(aes(xmin = start, xmax = end, ymin = as.numeric(row) - 0.3, ymax = as.numeric(row) + 0.3, fill = fill), colour = INK, linewidth = 0.4) +
  geom_text(aes(x = (start + end) / 2, y = as.numeric(row), label = label,
                colour = INK), size = 2.6, family = FONT) +
  scale_fill_identity() + scale_colour_identity() +
  scale_y_continuous(breaks = 1:2, labels = levels(splits$row)) +
  scale_x_continuous(breaks = c(0, 561, 641, 701), expand = c(0.01, 0)) +
  labs(x = "formulas", y = NULL,
       caption = "RQ2: development gold, 3 seeds, epoch 30.  RQ3/RQ4: a fresh test set, drawn from unannotated formulas and scored once.") +
  theme_report() + theme(panel.grid = element_blank(), plot.caption = element_text(hjust = 0, size = 7))
save(p_protocol, "fig_protocol.png", 6.3, 2.1)

# ---------------------------------------------------------------- RQ1 intervals
r1 <- fromJSON(paste0(OUT, "rq1.json"), simplifyVector = FALSE)$A_lexical$units$word
rc <- fromJSON(paste0(OUT, "rq1_commons.json"), simplifyVector = FALSE)$A_lexical$units$word
src <- list("Formula register" = r1$register, "Wikipedia" = r1$baselines$wiki, "News (NLPC)" = r1$baselines$news,
            "Commons: web" = rc$baselines$commons_web, "Commons: Health" = rc$baselines$commons_health)
meas <- c(V = "Types V at N/2", P = "Productivity P = V1/N", beta = "Heaps exponent β")
d1 <- bind_rows(lapply(names(src), function(n) bind_rows(lapply(names(meas), function(m) {
  ci <- unlist(src[[n]]$half_N$subsample_ci[[m]]); tibble(source = n, measure = meas[[m]], lo = ci[1], hi = ci[2])
}))))
d1$source <- factor(d1$source, levels = rev(names(src))); d1$measure <- factor(d1$measure, levels = meas)
d1$reg <- d1$source == "Formula register"
p_rq1 <- ggplot(d1, aes(y = source, yend = source, x = lo, xend = hi, colour = reg)) +
  geom_segment(linewidth = 2.2) + facet_wrap(~measure, scales = "free_x") +
  scale_colour_manual(values = c(`TRUE` = RUST, `FALSE` = TEAL), guide = "none") +
  labs(x = "95% document-subsampling interval", y = NULL) + theme_report()
save(p_rq1, "fig_rq1.png", 6.3, 2.3)

# ---------------------------------------------------------------- RQ2 scatter
t2 <- fromJSON(paste0(OUT, "proto_rq2.json"), simplifyVector = FALSE)$table
d2 <- bind_rows(lapply(t2, function(r) {
  F <- unlist(r$F[["30"]])
  tibble(name = r$name, kind = r$kind, family = r$family, data = ifelse(is.null(r$data), "", r$data),
         upw = r$units_per_word, renyi = r[["renyi_2.5"]], mean = mean(F), sd = sd(F))
}))
d2$group <- ifelse(d2$kind == "fixed", "fixed unit", ifelse(d2$family == "bpe", "BPE", "Unigram"))
long2 <- bind_rows(mutate(d2, x = upw, panel = "units per word (log scale)"),
                   mutate(d2, x = renyi, panel = "Rényi efficiency (α = 2.5)"))
long2$panel <- factor(long2$panel, levels = c("units per word (log scale)", "Rényi efficiency (α = 2.5)"))
mk <- function(dd, logx) {
  p <- ggplot(dd, aes(x = x, y = mean, shape = group, colour = group)) +
    geom_errorbar(aes(ymin = mean - sd, ymax = mean + sd), width = 0, linewidth = 0.3, alpha = 0.6) +
    geom_point(size = 1.5, fill = "white") +
    scale_shape_manual(values = c("BPE" = 16, "Unigram" = 17, "fixed unit" = 15), name = NULL) +
    scale_colour_manual(values = c("BPE" = TEAL, "Unigram" = OLIVE, "fixed unit" = RUST), name = NULL) +
    labs(y = "dev micro-F (mean ± SD, 3 seeds)", x = unique(dd$panel)) + theme_report()
  if (logx) p <- p + scale_x_log10(expand = expansion(mult = c(0.04, 0.12))) +
    geom_text(data = subset(dd, kind == "fixed"), aes(label = name), size = 2.3, family = FONT, colour = RUST, show.legend = FALSE, hjust = -0.2, vjust = 1.2)
  p
}
p_rq2 <- (mk(subset(long2, panel == levels(long2$panel)[1]), TRUE) +
          (mk(subset(long2, panel == levels(long2$panel)[2]), FALSE) + labs(y = NULL))) +
  plot_layout(guides = "collect") & theme(legend.position = "bottom")
save(p_rq2, "fig_rq2.png", 6.3, 3.1)

# ---------------------------------------------------------------- pilot curves
files <- Sys.glob("research/out/runs/pilot_v1_rawlabels/*.json")
d3 <- bind_rows(lapply(files, function(f) {
  d <- fromJSON(f, simplifyVector = FALSE)
  bind_rows(lapply(names(d$curve), function(e) tibble(
    config = d$config, epoch = as.integer(e),
    `against distant labels` = d$curve[[e]]$silver$micro_all,
    `against development gold` = d$curve[[e]]$gold$micro_all)))
})) %>% pivot_longer(starts_with("against"), names_to = "target", values_to = "F")
p_pilot <- ggplot(d3, aes(epoch, F, linetype = target, colour = config, shape = config, group = interaction(config, target))) +
  geom_line(linewidth = 0.5) + geom_point(data = subset(d3, target == "against development gold"), size = 1.8) +
  scale_linetype_manual(values = c("against distant labels" = "dashed", "against development gold" = "solid"), name = NULL) +
  scale_shape_manual(values = c(16, 17, 15, 18), name = "segmentation") +
  scale_colour_manual(values = c(akshara = RUST, word = TEAL, byte = GREY, `bpe-4000+wiki` = OLIVE), name = "segmentation") +
  labs(y = "micro-F") + theme_report() + theme(legend.position = "right")
save(p_pilot, "fig_pilot.png", 6.3, 2.8)

# ---------------------------------------------------------------- timeline
tasks <- tibble::tribble(
  ~task, ~ps, ~pe, ~as, ~ae,
  "Ph1 Corpus, baselines, RQ1, pilot annotation", 0, 3, 0, 3.5,
  "Ph2 Segmentation sweep (RQ2)", 2, 6, 2.5, 4.5,
  "RQ2 redesign (fixed vocabulary)", 4.5, 5.5, NA, NA,
  "Human verification + second annotator (AC1)", 4.5, 6, NA, NA,
  "Ph3 Guidelines, gold sets, extraction (RQ3)", 4, 9, 4, 4.5,
  "Ph4 Cross-lingual transfer (RQ4)", 7, 10, NA, NA,
  "Ph5 Consolidation, knowledge graph, dissertation", 8, 12, NA, NA)
tasks$y <- rev(seq_len(nrow(tasks)))
months <- c("Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul")
p_time <- ggplot(tasks) +
  geom_rect(aes(xmin = ps, xmax = pe, ymin = y - 0.3, ymax = y + 0.3, fill = "planned (proposal)"), colour = TEAL, linewidth = 0.3) +
  geom_rect(data = subset(tasks, !is.na(as)), aes(xmin = as, xmax = ae, ymin = y - 0.13, ymax = y + 0.13, fill = "completed by interim")) +
  geom_vline(xintercept = 4.5, linetype = "dashed", linewidth = 0.4, colour = INK) +
  annotate("text", x = 4.6, y = nrow(tasks) + 0.55, label = "interim (end Nov 2026)", hjust = 0, size = 2.4, family = FONT) +
  scale_fill_manual(values = c("planned (proposal)" = "#d7e3ee", "completed by interim" = RUST), name = NULL) +
  scale_x_continuous(breaks = 0:11 + 0.5, labels = months, limits = c(0, 12), expand = c(0, 0)) +
  scale_y_continuous(breaks = tasks$y, labels = tasks$task, expand = expansion(add = c(0.5, 0.9))) +
  labs(x = "2026–2027", y = NULL) + theme_report() +
  theme(legend.position = "bottom", panel.grid.major.y = element_blank())
save(p_time, "fig_timeline.png", 6.3, 3.0)
cat("ok\n")
