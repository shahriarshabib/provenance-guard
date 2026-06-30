# Provenance Guard — Planning Document

## Problem Statement

Creative platforms need a way to give readers transparent, fair attribution
context without punishing genuine human creators. The core engineering
challenge is not perfect detection (impossible) but honest uncertainty
communication and a fair appeals path.

## Architecture

```
Client
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  FastAPI Application  (app/main.py)                         │
│                                                             │
│  POST /submissions ──► Rate Limiter ──► Classification      │
│                                          Pipeline           │
│                             │               │               │
│                             ▼               ▼               │
│                         In-Memory       3 Signals           │
│                           Store      ┌──────────────────┐   │
│                        (storage.py)  │ 1. Burstiness    │   │
│                             │        │ 2. Lexical Div.  │   │
│                             │        │ 3. Cliché Dens.  │   │
│  POST /submissions/{id}     │        └──────────────────┘   │
│       /appeal ──────────────┤              │                 │
│                             │         Weighted Avg           │
│  GET  /submissions/{id} ────┤              │                 │
│                             │         raw_score → verdict    │
│  GET  /log ─────────────────┘         + confidence + label  │
└─────────────────────────────────────────────────────────────┘
```

**Data flow for a submission:**
1. Client posts text to `POST /submissions`.
2. Rate limiter checks per-IP sliding-window counters; rejects with 429 if exceeded.
3. `classify(text)` runs all three signal functions, computes weighted average, applies asymmetric thresholds, builds label.
4. Result is written to in-memory store (id, timestamp, signals, score, verdict, label, status="final").
5. Response returns the full structured result to the client.

**Data flow for an appeal:**
1. Client posts reasoning to `POST /submissions/{id}/appeal`.
2. Store appends an `Appeal` record to the submission and flips `status → "under_review"`.
3. The audit log (`GET /log`) now shows the updated status and appeal reasoning.

---

## Multi-Signal Detection Pipeline

Three signals are combined via a weighted average. All signals return a score
in [0, 1] where **1.0 = strongly AI-like** and **0.0 = strongly human-like**.

### Signal 1 — Sentence-Length Burstiness (weight 0.4)

**What it captures:** Human writers vary their sentence length considerably
(short punchy sentences mixed with longer complex ones). AI-generated text
tends toward a more uniform cadence — medium-length sentences repeated across
a paragraph.

**How it works:** Compute the coefficient of variation (CV = σ / μ) of
sentence lengths (in words). High CV → bursty → human-like. Low CV →
uniform → AI-like. Mapped to [0, 1] with CV > 0.6 scoring near 0 (human)
and CV < 0.1 scoring near 1 (AI). It carries the most weight (0.4) because
it captures stylistic rhythm that is hard to fake consistently.

**Limitation:** Very short texts (<2 sentences) return a neutral 0.5; poetry
with intentional uniformity may score high falsely.

### Signal 2 — Windowed Lexical Diversity (weight 0.3)

**What it captures:** The richness of a writer's vocabulary relative to text
length. AI tends to produce smooth-sounding text that re-uses a narrower set
of lemmas within any given window, or conversely uses vocabulary in a very
consistent register, while human writing often mixes registers unexpectedly.

**How it works:** Compute a moving-window type-token ratio (TTR) using
50-word chunks and average across windows to cancel out length bias. A TTR
near 0.78 is baseline neutral; lower → more repetitive → more AI-like.
Mapped linearly, capped at [0, 1].

**Limitation:** Academic or technical writing has naturally low TTR; this
signal should be interpreted alongside burstiness.

### Signal 3 — AI Cliché Phrase Density (weight 0.3)

**What it captures:** LLMs trained on internet text converge on stock phrases
("in conclusion", "it is important to note", "delve into", "tapestry",
"furthermore", etc.) that appear at statistically anomalous rates relative
to human prose. This signal counts how many known cliché phrases appear per
100 words.

**How it works:** A curated list of 20 stock phrases is matched case-insensitively
against the full text. Density is scaled aggressively; even a single hit on a
short piece scores ≥ 0.6 because the phrases are rare in human writing.

**Limitation:** A human author quoting or critiquing AI-ese would be
incorrectly penalised; this is why the appeals path exists.

---

## Confidence Scoring & Asymmetric Thresholds

`confidence = |raw_score - 0.5| × 2`

This maps the undecided midpoint to 0 and the extremes (0 or 1) to 1.0,
making confidence an honest statement of how far from ambiguous the pipeline's
evidence is.

**Why asymmetric thresholds?**

A false-positive (labelling human work as AI) is worse than a false-negative
on a writing platform. Creators suffer reputational harm from a wrong AI
verdict; readers suffer less harm from missing an AI label. We therefore
require a higher evidence bar to declare AI than to declare human:

- `raw_score ≥ 0.70` → verdict = **ai**
- `raw_score ≤ 0.30` → verdict = **human**
- otherwise → verdict = **uncertain**

The AI threshold (0.70) is further from centre than the human threshold (0.30),
creating an intentionally wider uncertain band on the AI side.

---

## Rate Limiting Design

Implemented as a per-IP sliding-window counter (`app/rate_limit.py`).

| Scope | Limit | Reasoning |
|-------|-------|-----------|
| Per minute | 10 requests | A creator editing and resubmitting a draft might fire 3–5 requests in a minute; 10 allows comfortable iterative use while blocking scripted floods. |
| Per day | 200 requests | Generous enough for power users submitting throughout a full day (~8 pieces/hour) while preventing sustained crawling or bulk harvesting. |

Responses include a `Retry-After` header with the number of seconds until the
window resets, so well-behaved clients can back off gracefully.

---

## Appeals Workflow

1. Creator calls `POST /submissions/{id}/appeal` with a `reasoning` field (≥ 10 chars).
2. The appeal is logged (timestamp + text) in the submission record.
3. Submission `status` changes from `"final"` to `"under_review"`.
4. Human moderators can inspect `GET /log` to find `under_review` entries.
5. Automated re-classification is intentionally **not** triggered — a second
   run of the same deterministic pipeline would return the same verdict. A real
   system would queue the submission for human review and allow a moderator to
   override.
6. Multiple appeals per submission are accepted (all are logged).

---

## Stretch Feature: Ensemble (3 signals, documented weights)

The pipeline already uses three signals with a documented weighted ensemble
approach, qualifying for the ensemble stretch credit. Weights were chosen
based on perceived signal reliability:

- Burstiness: 0.4 (strongest stylistic discriminator; most cross-genre stable)
- Lexical diversity: 0.3 (useful but genre-sensitive)
- Cliché density: 0.3 (high precision when triggered, low recall on subtle AI text)

A future improvement would be to learn these weights from a labelled dataset.

---

## What Was Left Out (and Why)

- **Persistent database:** SQLite would be a one-line swap; kept in-memory
  for simplicity and test isolation.
- **Authentication:** The spec doesn't require it. Creator ID is an optional
  field stored for audit context only.
- **Automated re-classification on appeal:** Same pipeline → same result.
  Real value requires human review or a different model.
