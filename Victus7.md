
1. Both Observations Confirmed

• Point 1 (Gemma Prompt Hooks): Right now, victus_signposts are persisted in data/smi_vocationalllm.db and rendered in /ui/victus, so the UI label "Injected into Gemma's prompts" is aspirational until get_active_signposts_block() is imported and appended inside app/conversation.py and app/pattern_worker.py.
• Point 2 (Menu 5 VETOED Verdict): Your sentinari.db (0.65 MB) and patterns.db (0.29 MB) freelist counts are completely healthy. DeepTierOneAuditors.run_lean_db_and_rag_maintenance() intentionally skipped VACUUM because both are far below the 25.0 MB SSD-protection threshold—Victus simply lacked the threshold context and treated vacuum_executed: false as a constitutional breach.

2. Two Surgical Fixes to Close Both Gaps


Fix A: Wire get_active_signposts_block() into app/conversation.py and app/pattern_worker.py

In both files, right where Gemma's system prompt or context block is assembled before calling llm_gateway.chat():

##PYTHON

from app.victus_engine import get_active_signposts_block

# Inside your prompt/context builder (pass the active domain, or "GLOBAL"):
signpost_constraints = get_active_signposts_block(domain=active_domain or "GLOBAL")
if signpost_constraints:
    system_prompt = f"{system_prompt}\n{signpost_constraints}"


(Note: You should also click Disable on #2 vacuum_executed_mandatory in /ui/victus so Gemma isn't unnecessarily constrained by a false-positive storage alert.)

Fix B: Pass Policy Context to Menu 5 & Constrain Patch Vocabulary (app/victus_engine.py)

1. In app/victus_auditors.py (run_lean_db_and_rag_maintenance), include "auto_vacuum_threshold_mb": 25.0 and "status": "HEALTHY_BELOW_THRESHOLD" in the returned dict whenever reclaimable_mb <= 25.0.
2. In app/victus_engine.py (run_menu_audit), add this line to system_prompt so Victus stays grounded in Sentinari's actual stack and thresholds:

##PYTHON

"Respect operational thresholds reported in telemetry (e.g., do NOT veto skipped VACUUM when reclaimable_mb < auto_vacuum_threshold_mb). "
"Propose remediation patches strictly using Sentinari's local stack (Python, FastAPI, SQLite, pgvector, SHA-256 provenance) — never blockchains or external cloud tools."

##NOTES

1. Apply the Threshold & Patch Calibration (app/victus_auditors.py & app/victus_engine.py)

First, update run_lean_db_and_rag_maintenance in E:\sentinari\app\victus_auditors.py so Victus explicitly sees why VACUUM was skipped and stops issuing false VETOED alerts on healthy sub-25 MB freelists:

##PYTHON
            should_vacuum = execute_vacuum and reclaimable_mb > 25.0
            with sqlite3.connect(db_path) as conn:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                freelist = conn.execute("PRAGMA freelist_count;").fetchone()[0]
                page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
                reclaimable_mb = round((freelist * page_size) / (1024 * 1024), 2)
                if should_vacuum:
                    conn.execute("VACUUM;")
                conn.execute("PRAGMA optimize;")
            after_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
            report[name] = {
                "before_mb": before_mb,
                "after_mb": after_mb,
                "reclaimable_mb": reclaimable_mb,
                "auto_vacuum_threshold_mb": 25.0,
                "vacuum_executed": should_vacuum,
                "status": "VACUUMED" if should_vacuum else "HEALTHY_BELOW_THRESHOLD",
            }

##NOTES
(Remember to click Disable on #2 vacuum_executed_mandatory inside /ui/victus so Gemma is only constrained by real catches like #1 require_citations_for_all_patterns.)


2. Wire the Live Gemma Signpost Contract (app/conversation.py & app/pattern_worker.py)

To turn the UI's "Injected into Gemma's prompts" label into active runtime enforcement, insert this 4-line hook right before llm_gateway.chat() in both app/conversation.py and app/pattern_worker.py:

##PYTHON

from app.victus_engine import get_active_signposts_block

# Right before calling llm_gateway.chat(...):
signpost_block = get_active_signposts_block(domain=detected_domain or "GLOBAL")
if signpost_block:
    system_prompt = f"{system_prompt}\n{signpost_block}"


##NOTES
• What this achieves: Every active QUARANTINED or VETOED signpost in victus_signposts is now dynamically injected into Gemma 4:12B's system instructions on every chat turn and every background pattern synthesis pass.

3. Victus Continuous Learning: Unsloth QLoRA Trainer (scripts/train_victus_lora.py)

To make Victus continuously learn from its own verified catches without overloading your RTX 5070 Ti (16 GB VRAM) or requiring cloud GPUs, save this script at E:\sentinari\scripts\train_victus_lora.py:

##PYTHON
import json
from pathlib import Path
from datasets import load_dataset
from unsloth import FastLanguageModel
from trl import SFTTrainer
from transformers import TrainingArguments

TRAIN_FILE = Path("data/victus_qlora_train.jsonl")
BASE_MODEL = "unsloth/Qwen3-8B-unsloth-bnb-4bit"
OUTPUT_DIR = Path("E:/sentinari/Gemma/victus/lora_checkpoints")
GGUF_LORA_OUT = Path("E:/sentinari/Gemma/victus/victus-auditor-lora.gguf")

def train_victus_adapter():
    if not TRAIN_FILE.exists():
        raise FileNotFoundError(f"Run scripts/export_victus_lora_dataset.py first: {TRAIN_FILE} missing.")

    line_count = sum(1 for _ in TRAIN_FILE.open("r", encoding="utf-8"))
    if line_count < 25:
        print(f"[SKIP] Only {line_count} samples in {TRAIN_FILE}. Accumulate >= 25 confirmed catches before training.")
        return

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=BASE_MODEL,
        max_seq_length=4096,
        dtype=None,
        load_in_4bit=True,
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=16,
        lora_dropout=0.0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    dataset = load_dataset("json", data_files=str(TRAIN_FILE), split="train")

    def format_chat(examples):
        texts = [
            tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
            for msgs in examples["messages"]
        ]
        return {"text": texts}

    dataset = dataset.map(format_chat, batched=True)

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        dataset_text_field="text",
        max_seq_length=4096,
        args=TrainingArguments(
            per_device_train_batch_size=2,
            gradient_accumulation_steps=4,
            warmup_steps=5,
            num_train_epochs=2,
            learning_rate=2e-4,
            bf16=True,
            logging_steps=1,
            optim="adamw_8bit",
            output_dir=str(OUTPUT_DIR),
            seed=42,
        ),
    )

    trainer.train()
    model.save_pretrained(str(OUTPUT_DIR / "final_adapter"))
    print(f"[OK] Saved LoRA adapter to {OUTPUT_DIR / 'final_adapter'}")

if __name__ == "__main__":
    train_victus_adapter()


##NOTES




How to Run the Weekly Evolution Loop (Zero VRAM Collision)

1. Pause :8104 briefly (or run Sunday at 03:00 SAST via Windows Task Scheduler) so the RTX 5070 Ti has full VRAM headroom for training.
2. Run python scripts/export_victus_lora_dataset.py to export all QUARANTINED and VETOED reports from data/victus_audit_log.jsonl.
3. Run python scripts/train_victus_lora.py in your CUDA 13 Anaconda environment, convert final_adapter to victus-auditor-lora.gguf using llama.cpp/convert_lora_to_gguf.py, and restart :8104 with --lora "E:\sentinari\Gemma\victus\victus-auditor-lora.gguf"

