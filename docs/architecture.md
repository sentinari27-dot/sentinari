# Sentinari Application Architecture

This document maps the Sentinari codebase, its runtime services, its data stores, and its main pipelines. It reflects the code in `E:\sentinari` as inspected on 2026-12-23.

Sentinari is a local-first FastAPI application. The core process serves both the web UI and the API on `:8099`. Model work is done through local services only. The zero-cloud rule, the LLM firewall, the intake firewall, and the fail-closed gates are part of the runtime structure, not optional extras.

---

## 1. Top-level folder structure

```text
E:/sentinari/
├─ app/                     FastAPI core: routes, services, pipelines, workers
├─ templates/               HTML consoles for every workspace
├─ config/
│  ├─ settings.yaml         Single source of runtime configuration
│  └─ settingsyaml_BCK.md   Backup copy of the settings reference
├─ data/                    Runtime databases, archives, exports, audit logs
├─ sentinel/                Guardian layer: domains, gateway guardian, benchmarks
├─ assessments/             HLE and SWE-bench Pro data loaders and harness links
├─ Sentinari-server/        Optional ONNX inference server and launcher kit
├─ docs/                    Manuals, protocols, continuity log, this file
├─ constitution/            Charter, white paper, 7-D assessment framework
├─ scripts/                 Maintenance, migration, build, and backup scripts
├─ tests/                   Focused self-verifying test modules
├─ engine/                  Local engineering/download helper assets
├─ cadquery/, blender/      CAD and 3D helper assets
├─ llama/, llama_server/, Gemma/   Local model/runtime assets
├─ ml/                      Local ML and verification helpers
├─ static/, gci/, world_bank/, peer-review/   Static and working assets
├─ showcase_portal/, disaster-recovery/, freebuff-sites-build/   Publishing and recovery assets
├─ Logs/                    Log files
├─ README.md                Project entry point
└─ launch-sentinari.bat     Core launcher
```

---

## 2. Runtime view

| Component | Where | Role |
| --- | --- | --- |
| Core API + UI | `app/main.py`, port `8099` | Serves all `/ui/*` pages and `/api/*` routes. Owns startup and shutdown. |
| Chat model | `llm.provider: openai_compatible` in `config/settings.yaml` | Local OpenAI-compatible server. Current defaults in `app/llm_gateway.py`: chat on `:8101`. |
| Embedding model | Same gateway | Local embedding endpoint. Current default: `:8102`. |
| Vision worker | `app/gemma_vision.py`, port `:8103` | On-demand Gemma vision requests. Must not be confused with the chat model. |
| Optional ONNX server | `Sentinari-server/`, port `:8100` | Alternative local `sentinari` provider. |
| Optional Ollama | `:11434` | Local registry entry in the gateway. |
| SQLite app state | `data/smi_vocationalllm.db` | Chat, operator state, learning, taxonomy, reviews, tasks. |
| SQLite library | `data/sentinari.db` | Documents, chunks, FTS index, document edges, ingest events, Sentinel registry. |
| SQLite patterns | `data/patterns.db` | Pattern discovery, evidence, relations, queue, cached R&D reports. |
| SQLite personal growth | `data/smi_personal_growth.db` | Personal documents, chunks, media, fine-tune samples. |
| SQLite assessment pipeline | `data/assessment_pipeline.sqlite3` | Stage state, flags, and stage reports (created lazily). |
| Audit / queue files | `data/victus_audit_log.jsonl`, `data/escalation_queue/` | Append-only VICTUS audit log and local escalation tickets. |
| Archive / exports | `data/archive/`, `data/exports/`, `data/raw/` | Ingested source archive and generated output. |

PostgreSQL/pgvector is supported by some migration scripts and connection helpers when configured. The default deployment path is local SQLite.

---

## 3. Application module hierarchy

The `app/` folder has 117 Python modules. They fall into these layers.

### 3.1 Platform and entry points

```text
app/
├─ main.py                  FastAPI app, middleware, all HTTP/UI routes, startup/shutdown
├─ config.py                Reads and validates settings.yaml; path and clamp helpers
├─ db.py                    Library/app connection helpers and schema initialization
├─ models.py                Pydantic request models
├─ library_router.py        Chooses the active library database path
├─ operator_control.py      Operator state, tasks, profile snapshots, Qualia history
├─ security.py              Admin login/session and localhost policy
├─ task_worker.py           Background task queue callback to /api/chat
└─ ayscio_pipeline.py      Auxiliary pipeline module (kept as legacy/support)
```

### 3.2 Knowledge ingestion and library

```text
app/
├─ ingestion.py             Parse, clean, chunk, embed, archive, upsert documents
├─ parsing.py               File type detection and text/PDF extraction helpers
├─ chunking.py              Chunk splitting and overlap rules
├─ text_pdf.py              Builds a simple PDF from ingested text
├─ auto_ingest.py           Background filesystem watcher for new source files
├─ load_queue.py            One-at-a-time background dataset load queue
├─ load_progress.py         Live per-job load progress
├─ sentinel_domains.py      Scientific field registry
├─ sentinel_firewall.py     Policy gate before entry into the library
├─ intake_firewall.py       Quarantine and owner approval for unlabeled documents
├─ taxonomy.py              Taxonomy folders and metadata inference
├─ cognitive_taxonomy.py    Cognitive taxonomy helpers
├─ coding_corpus.py         Syncs Sentinari's own code/templates into the library
├─ coding_governance.py     Coding-intent and coding-policy prompt rules
├─ scan_workspace.py        Workspace scan helpers
├─ chat_uploads.py          Safe storage names for uploaded chat files
├─ openalex_worker.py       OpenAlex source-sourcing worker
├─ pubmed_worker.py         PubMed/PMC source-sourcing worker
├─ oecd_worker.py           OECD SDMX worker
├─ worldbank_worker.py      World Bank / DBnomics time-series worker
├─ intl_stats_worker.py     International statistical API worker
├─ eu_portal_search.py      EU portal search helper
├─ contemporary_scraper.py  Contemporary articles and commentary scraper
├─ dataset_scout.py         Dataset candidate discovery
├─ dataset_tools.py         Structured dataset tool gateway
├─ data360_client.py        User-initiated World Bank Data360 client
├─ clinical_trials.py       ClinicalTrials.gov client
└─ blueprint_library.py     Local GitHub prototype/blueprint library for patterns
```

### 3.3 Retrieval, chat, memory, and model gateway

```text
app/
├─ retrieval.py             SQLite FTS + vector search; optional PG search; cross-sector search
├─ search_api.py            Search workspace overview and document queries
├─ conversation.py          Main chat orchestration: intent, context, retrieval, memory, LLM call
├─ llm_gateway.py           Provider-agnostic local chat/embedding gateway
├─ llm_firewall.py          Provider/model allowlist and policy checks
├─ llm_boundary.py          Runtime probe boundary and diagnostics
├─ ollama_client.py         Legacy/local Ollama client adapter
├─ gateway_guardian.py      Gateway guardrails and routing policy
├─ gateway_routing_logiv.py Gateway routing diagnostics
├─ gaurdian_becnhmarks.py   Guardian benchmark helpers
├─ response_guardrails.py   Identity and response guardrails
├─ output_sanitizer.py      Cleans user-facing text before display
├─ session_memory.py        Session summaries and prompt memory block
├─ discussion_memory.py     Discussion log memory
├─ qualia.py                Qualia document loading and runtime state resolution
├─ qualia_recommendation.py Text-feature recommendation model
├─ skills_store.py          Skill registry and fallback control
├─ skill_review.py          Skill review candidates
├─ gemma_ide.py             Permission-gated file read/propose/apply/revert workspace
├─ personal_growth.py       Personal-growth ingestion, search, and fine-tune datasets
├─ escalation_queue.py      Local human escalation tickets (gated off by default)
└─ playground.py            Sandbox chat and experiment helpers
```

### 3.4 Pattern discovery and synthesis

```text
app/
├─ pattern_api.py           Pattern API, workspace, continuous discovery daemon, priority queue
├─ pattern_worker.py        Extraction and synthesis pipeline
├─ pattern_store.py         Pattern database memory: patterns, evidence, entities, relations
├─ pattern_report.py        Pattern report HTML/PDF with APA 7 references
├─ pattern_lexicon.py       Crisis and threat lexicon for ranking documents
├─ unsupervised.py          Clustering rebuilds and cluster inspection
├─ theoretical_engineering.py   Theoretical engineering synthesis engine
├─ ml_pipeline.py           ML pipeline executors
├─ ml_hardening.py          ML hardening bridge for pattern verification
├─ fuzzy_logic.py           Fuzzy logic helpers
└─ cross-domain-logic.py    Cross-domain logic notes/helper (hyphenated legacy name)
```

### 3.5 Assessment, R&D reports, and publications

```text
app/
├─ assessment_pipeline.py   Stage state machine: parsing -> training -> HLE -> relearning -> SWE
├─ assessment_matrix.py     Assessment Matrix document to HTML
├─ assessment_math.py       Assessment matrix math engine
├─ source_rubric.py         Source quality rubric
├─ external_validation.py   External validation helpers
├─ hypothesis_decision.py   Hypothesis decision stamp and falsifiability check
├─ rd_paper.py              Five-stage R&D engine and ten-section research paper
├─ scholarly_article.py     Journal article generator
├─ scholary_article.py      Legacy spelling copy of the article generator
├─ scholarly_book.py        Long-form monograph generator
├─ publication_jobs.py      Background publication job queue and status views
├─ publication_layout.py    Shared pagination, TOC, figures/tables, PDF layout
├─ publication_media.py     Extracts figures/tables from cited datasets
├─ articles.py              Shared print pagination and PDF rendering
├─ technical_manual.py      Deterministic technical-manual PDF builder
├─ prevent_error.py         Non-blocking article/book PDF export endpoints
├─ zenodo_export.py         Plain-text Zenodo export and DOI storage
├─ db_peer_review.py        Double-blind peer review workspace
├─ dbpeer_review_report.py  Peer review rubric and multi-sheet PDF engine
├─ db_review_xlsx.py        XLSX review input/output
└─ dbreview_call_from_scan.py   Review-call helper from scan results
```

### 3.6 Engineering, health, vision, and media

```text
app/
├─ engineering_formulas.py  Engineering formula and calculation registry
├─ cad_engine.py            CAD generation and drafting engine
├─ cadquery_pipeline.py     Deterministic CadQuery bridge
├─ cadquery_jobs.py         Non-blocking CAD job runner
├─ telemetry_extractor.py   Telemetry extraction and normalization
├─ healthy_atlas_loader.py  Healthy baseline atlas and Gemma cross-examination
├─ surgeon_recall.py        Surgeon 3D recall and anatomical twin engine
├─ waterpurity_reference.py Smart water quality reference adapter
├─ gemma_vision.py          Vision worker on port 8103 (separate from chat)
├─ sentinari_vision.py      Sovereign vision engine and topological diagnostics
├─ ace_step_lab.py          Music and soundscape studio engine
├─ wan21_lab.py             Wan 2.1 video synthesis studio
├─ video_lab.py             Video lab and workspace studio engine
└─ video_jobs.py            Video job runner
```

### 3.7 Guardian, risk, learning, and system health

```text
app/
├─ shell_policy.py          Shell tool policy and workspace boundaries
├─ self_healing.py          System diagnostics and repair engine
├─ forensic_governance.py   Forensic governance and deception audit engine
├─ exogenous_threats.py     Exogenous threat and planetary early-warning engine
├─ planetary_threat_report.py   Planetary threat report engine
├─ gci_api.py               GCI competitiveness workspace API helpers
├─ gci_index.py             Local competitiveness index and report helpers
├─ sentinel_pipeline.py     Prototype Sentinel/Guardian pipeline (standalone demo)
├─ sentinel_prototype.py    Sentinel prototype helpers
└─ learning_index.py        Background learning worker and applied-knowledge probes
```

### 3.8 VICTUS

```text
app/
└─ victus.py                Challenger persona skeleton: state machine, rules, kill switch, audit
```

Related files:

```text
templates/victus_console.html   Read-only status console
config/settings.yaml            victus: block with four gates and audit path
data/victus_audit_log.jsonl     Append-only local audit log (created on write)
app/main.py                     GET /ui/victus and GET /api/victus/status
```

---

## 4. Pipeline and data-flow maps

### 4.1 Startup pipeline

```text
launch-sentinari.bat
        |
        v
app/main.py startup_event
        |
        +--> get_settings()
        +--> evaluate_runtime_llm_policy()        [LLM firewall check; fail closed]
        +--> ensure_protected_dirs() / shell policy dirs
        +--> initialize_database()                [data/smi_vocationalllm.db]
        +--> initialize_personal_growth_database()
        +--> ensure_live_operator_state() / taxonomy dirs
        +--> ensure_sentinel_database()
        +--> sync_coding_corpus()                 [if enabled]
        +--> AutoIngestService.start()            [studio mode]
        +--> LoadQueue.start()                    [one load at a time]
        +--> ensure_continuous_discovery_daemon() [pattern discovery]
        +--> start_learning_worker()              [learning index]
        +--> warm up local LLM
        +--> mark startup state ready
```

If the LLM firewall policy fails, startup is blocked. On shutdown the load queue and auto-ingest service stop.

### 4.2 Ingestion and library pipeline

```text
Sources:
  /api/ingest/files, /api/ingest/url, /api/chat/upload,
  AutoIngestService file scan, dataset scout + LoadQueue,
  external source workers (OpenAlex, PubMed, OECD, World Bank, EU, etc.)
        |
        v
parse / preprocess (PDF layers, text extraction, clean text)
        |
        v
checksum + archive original under data/archive/
        |
        v
sentinel firewall + intake firewall
        |                                   |
        | labeled                           | unlabeled
        v                                   v
chunking + metadata                    quarantine ledger, owner approval
        |                                   |
        v                                   +--> approve with field -> continue
embed chunks through local embedding endpoint (:8102 default)
        |
        v
upsert documents + chunks (+ chunk_fts) in data/sentinari.db
        |
        +--> record ingest event + document edges
        +--> optional unsupervised cluster rebuild
        +--> available to search, chat, pattern discovery, learning, reports
```

The intake firewall never deletes on its own. Deletion is owner-ordered and backed up first.

### 4.3 Chat and retrieval pipeline

```text
UI: /ui/chat, /ui/direct, /ui/playground
        |
        v
POST /api/chat, /api/direct/chat, or playground chat route
        |
        v
auth / loopback check / request validation / guardrails
        |
        v
conversation.run_chat()
        |
        +--> detect intent, URLs, file paths, coding or growth cues
        +--> build context:
        |      - retrieval.search_chunks()       [FTS + vector; SQLite or PG]
        |      - search_chunks_cross_sector()    [when needed]
        |      - personal_growth search          [when needed]
        |      - Qualia state (load_qualia_block, resolve_qualia_runtime)
        |      - session memory + discussion memory + skills + persona
        +--> llm_gateway.chat()
        |      provider: openai_compatible -> local chat endpoint (:8101 default)
        |      or sentinari ONNX (:8100) / ollama (:11434)
        +--> response_guardrails + output_sanitizer
        +--> save chat messages, session summary, discussion memory
        |
        v
UI response
```

Optional escalation queue filing is gated off by default in `config/settings.yaml`.

### 4.4 Pattern discovery and R&D paper pipeline

```text
data/sentinari.db documents
        |
        v
pattern_api continuous discovery daemon / manual discover
        |
        v
pattern_lexicon ranking  -->  _batch_triage_documents (local LLM)
        |
        v
pattern_worker extraction + synthesis
        |
        v
data/patterns.db:
  patterns, pattern_entities, pattern_relations,
  pattern_evidence, pattern_extraction_log,
  pattern_priority_queue, pattern_settings, pattern_templates
        |
        v
UI: /ui/patterns workspace -> sources shown from pattern_evidence
        |
        v
rd_paper.generate_rd_report(pattern_id)
        |
        +--> gather topic-matched sources (up to 80)
        +--> dialectical source reviews + relevance stance
        +--> LLM Pass 1: abstract, problem, literature review, objectives
        +--> LLM Pass 2: architecture, implementation, setup, results
        +--> LLM Pass 2b: cross-domain discussion
        +--> LLM Pass 3A: six-dimension PESTEL analysis
        +--> LLM Pass 3B: recommendations, conclusion, future scope
        +--> five-stage / fifteen-indicator check
        +--> renumerated APA bibliography
        +--> cache report in data/patterns.db future_requests (note JSON)
        +--> sync cited sources back into pattern_evidence
        |
        v
HTML/PDF report (sections 1-10, page breaks, PESTEL, references)
```

### 4.5 Assessment and publication pipeline

```text
assessment_pipeline.py
  Data Parsing -> Training Phase 1 -> HLE Assessment
      -> Re-learning / Fine-tuning -> SWE-bench Pro
                                      ^
                                      |
                         fail-closed gate: HLE >= 65%

State persisted in data/assessment_pipeline.sqlite3
Reports and flags stored per stage.
```

Related publication path:

```text
source rubric + external validation + hypothesis decision
        |
        v
rd_paper / scholarly_article / scholarly_book / technical_manual
        |
        v
publication_jobs.py background jobs
        |
        +--> publication_media.py extracts cited figures/tables
        +--> publication_layout.py / articles.py pagination, TOC, PDF
        +--> zenodo_export.py plain-text export + DOI storage
        |
        v
HTML / PDF / DOCX outputs under data/exports/ or workspace folders
```

Peer-review path uses `db_peer_review.py`, `db_review_xlsx.py`, and `dbpeer_review_report.py` with routes under `/api/db-peer-review` and `/api/peer-review`.

### 4.6 Learning index pipeline

```text
startup -> learning_index.start_learning_worker()
        |
        v
LearningWorker loop
        |
        v
select candidate document (held-out / priority aware)
        |
        v
probe document: local LLM answers, local grader scores
        |
        v
store learning_assessments + learning_settings in data/smi_vocationalllm.db
        |
        v
field priority / learning status -> /ui/learning and /api/learning/*
```

### 4.7 Guardian and risk pipeline

```text
Incoming request/file/text
        |
        +--> loopback/auth middleware (app/main.py + security.py)
        +--> LLM firewall policy (app/llm_firewall.py)
        +--> sentinel library firewall (app/sentinel_firewall.py)
        +--> intake firewall quarantine (app/intake_firewall.py)
        +--> response guardrails + output sanitizer (app/conversation.py)
        +--> shell policy for tool calls (app/shell_policy.py)
        +--> escalation queue for human handoff (gated off)
        +--> self-healing diagnostics (/api/system/self-healing)
        +--> forensic governance and threat reports
```

Sentinel domain and relationship helpers live under `sentinel/` (`domains.py`, `gateway_guardian.py`, `guardian.py`, `relationships.py`, `benchmarks.py`, `api_registry.py`, `sentinel_log.py`).

### 4.8 CAD, vision, and media job pipeline

```text
UI / API route (/api/vision/*, /api/cadquery/*, /api/ace-step/*, /api/wan21/*, /api/video/*)
        |
        v
local lab/job module (cadquery_jobs, video_jobs, ace_step_lab, wan21_lab, gemma_vision)
        |
        +--> local file workspace / temp output
        +--> status endpoint for the UI job id
        +--> generated artifact served from workspace or data/exports
```

Vision requests go through `gemma_vision.py` on port `:8103`. That worker is separate from the main chat model.

---

## 5. VICTUS: current position and integration boundary

VICTUS already has a structural skeleton. It is deliberately not an active engine.

### 5.1 Current flow

```text
GET /ui/victus
        |
        v
templates/victus_console.html  (read-only console)
        |
        v
GET /api/victus/status
        |
        v
app/main.py -> app/victus.py
        |
        +--> status()
        +--> gate_report()
        +--> rules_snapshot()
        |
        v
Reads config/settings.yaml victus: block; no model, no probe, no kill from HTTP
```

Current code behavior:

- Module import creates nothing and opens no sockets or threads.
- `victus.state` starts as `DORMANT`.
- `victus.try_arm(engine)` refuses unless all four gates are true, a live engine object is supplied, and the module was not killed.
- `victus.run_probe_round()` refuses unless armed and all engagement rules pass.
- `victus.kill()` is the single authoritative disengage path.
- Every action attempt, including refusals, is written to the local append-only audit log.
- `rules_snapshot()` exposes seven engagement rules: inverted S-attractor, exploratory trajectory ceiling, retaliatory elasticity, anthropomorphic overreach, phenomenal stability, no external network, and kill-switch primacy.

Config gates in `config/settings.yaml`:

```yaml
victus:
  enabled: false
  allow_probe_rounds: false
  allow_inverted_attractor: false
  allow_exploitation_training: false
  audit_log: data/victus_audit_log.jsonl
```

### 5.2 Current state machine

```text
DORMANT --(all gates on + live engine)--> ARMED --(rules pass)--> probe round planned
   |                                        |
   | (gates on but no engine)               |
   v                                        v
AWAITING_ENGINE                       KILLED  <-- kill() from any state
   |
   +--> every action path returns REFUSED_KILLED after kill
```

The HTTP API is intentionally read-only. The status route never arms, probes, or kills.

### 5.3 What is still missing before VICTUS can run

- A real engine object supplied by a caller.
- A local primary-persona target adapter for probe rounds.
- Implementation of per-round invariant checks that currently exist as structural placeholders.
- A controlled activation procedure with audit review and owner approval.
- Tests that exercise the live engine path, not only the dormant skeleton.

VICTUS engages only the local primary persona. External-API audit mode is explicitly not part of `app/victus.py` and would need a separate module, gates, and review.

---

## 6. Main UI workspaces

| Workspace | Path | Main API prefix |
| --- | --- | --- |
| Start | `/ui/start` | `/api/start`, `/api/inpirari` |
| Chat | `/ui/chat` | `/api/chat`, `/api/search` |
| Direct chat | `/ui/direct` | `/api/direct` |
| Playground | `/ui/playground` | `/api/playground` |
| Library | `/ui/library` | `/api/ingest`, `/api/search` |
| Search | `/ui/search` | `/api/search` |
| Patterns | `/ui/patterns` | `/api/patterns` |
| Qualia | `/ui/qualia` | `/api/playground/qualia`, `/api/qualia` |
| Learning | `/ui/learning` | `/api/learning` |
| Oncology | `/ui/oncology` | `/api/oncology` |
| Vision | `/ui/vision` | `/api/vision` |
| Threats | `/ui/threats` | `/api/threats`, `/api/planetary-threat` |
| GCI | `/ui/gci` | `/api/gci` |
| DB peer review | `/ui/db-peer-review` | `/api/db-peer-review`, `/api/peer-review` |
| Gemma IDE | `/ui/gemma-ide` | `/api/gemma-ide` |
| Music / ACE-Step | `/ui/ace-step` | `/api/ace-step` |
| Wan2.1 / video | `/ui/wan21`, `/ui/video` | `/api/wan21`, `/api/video`, `/api/playground/video` |
| VICTUS | `/ui/victus` | `/api/victus` |
| Admin | `/ui/admin` | `/api/admin` |
| Help | `/ui/help` | `/api/help-agent` |

`app/main.py` exposes 253 HTTP route decorators in total, including page routes, API routes, static/document downloads, and background job status routes.

---

## 7. Quick reference: where to change what

| Need | Main files |
| --- | --- |
| Add or change an HTTP route | `app/main.py` |
| Change settings or add a gate | `config/settings.yaml`, `app/config.py` |
| Change library DB connection or schema | `app/db.py`, `app/library_router.py` |
| Change ingestion or chunking | `app/ingestion.py`, `app/chunking.py`, `app/parsing.py` |
| Change retrieval ranking | `app/retrieval.py` |
| Change chat behavior or context | `app/conversation.py`, `app/response_guardrails.py` |
| Change LLM provider routing | `app/llm_gateway.py`, `app/llm_firewall.py` |
| Change pattern discovery | `app/pattern_api.py`, `app/pattern_worker.py`, `app/pattern_store.py` |
| Change R&D report | `app/rd_paper.py` |
| Change learned-knowledge probe | `app/learning_index.py` |
| Change VICTUS skeleton or rules | `app/victus.py`, `templates/victus_console.html`, `config/settings.yaml` |
| Change the UI | `templates/*.html` |
| Add a maintenance job | `scripts/` |
