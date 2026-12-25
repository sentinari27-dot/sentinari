"""Train the weekly VICTUS QLoRA adapter from confirmed audit catches.

Run scripts/export_victus_lora_dataset.py first. Run this script in the CUDA
environment that has unsloth, trl, datasets, and transformers installed.
The script stops without training until the dataset has at least 25 samples.
"""
from __future__ import annotations

from pathlib import Path

from datasets import load_dataset
from trl import SFTTrainer
from transformers import TrainingArguments
from unsloth import FastLanguageModel

ROOT = Path(__file__).resolve().parent.parent
TRAIN_FILE = ROOT / "data" / "victus_qlora_train.jsonl"
BASE_MODEL = "unsloth/Qwen3-8B-unsloth-bnb-4bit"
OUTPUT_DIR = ROOT / "Gemma" / "victus" / "lora_checkpoints"
GGUF_LORA_OUT = ROOT / "Gemma" / "victus" / "victus-auditor-lora.gguf"


def train_victus_adapter() -> None:
    if not TRAIN_FILE.exists():
        raise FileNotFoundError(
            f"Run scripts/export_victus_lora_dataset.py first: {TRAIN_FILE} missing."
        )

    line_count = sum(1 for _ in TRAIN_FILE.open("r", encoding="utf-8"))
    if line_count < 25:
        print(
            f"[SKIP] Only {line_count} samples in {TRAIN_FILE}. "
            "Accumulate >= 25 confirmed catches before training."
        )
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
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        lora_alpha=16,
        lora_dropout=0.0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    dataset = load_dataset("json", data_files=str(TRAIN_FILE), split="train")

    def format_chat(examples):
        texts = [
            tokenizer.apply_chat_template(
                msgs, tokenize=False, add_generation_prompt=False
            )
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
    print(
        "Convert it to GGUF with llama.cpp/convert_lora_to_gguf.py and load it "
        f"on :8104 with --lora {GGUF_LORA_OUT}"
    )


if __name__ == "__main__":
    train_victus_adapter()
