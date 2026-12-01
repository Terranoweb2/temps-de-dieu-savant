"""Étape 3 (DPO) sur machine louée : base + adaptateur SFT fusionnés en bf16, nouvel adaptateur LoRA DPO.
chosen = réponse vérifiée du professeur (citations exactes), rejected = réponse de l'élève (citation non exacte).
"""
import json, os, time, torch
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel, LoraConfig
from trl import DPOConfig, DPOTrainer

W = "/workspace/tdd"
t0 = time.time()
tok = AutoTokenizer.from_pretrained(f"{W}/sft_lora")
m = AutoModelForCausalLM.from_pretrained(os.environ["TDD_MODELE_BASE"], dtype=torch.bfloat16, device_map="cuda")
m = PeftModel.from_pretrained(m, f"{W}/sft_lora").merge_and_unload()
print("fusion SFT faite", round(time.time() - t0), "s", flush=True)

rows = [json.loads(l) for l in open(f"{W}/paires.jsonl")]
ds = Dataset.from_list(rows).train_test_split(test_size=0.06, seed=1447)
print("train", len(ds["train"]), "eval", len(ds["test"]), flush=True)

cfg = DPOConfig(
    output_dir=f"{W}/dpo", num_train_epochs=2, per_device_train_batch_size=1, gradient_accumulation_steps=8,
    learning_rate=5e-5, lr_scheduler_type="cosine", warmup_steps=2, beta=0.1, max_length=16384,
    bf16=True, gradient_checkpointing=True, logging_steps=1, eval_strategy="epoch", save_strategy="no",
    report_to="none", per_device_eval_batch_size=1,
)
peft_config = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                         target_modules=["v_proj", "q_proj", "in_proj_qkv", "out_proj"])
tr = DPOTrainer(model=m, args=cfg, train_dataset=ds["train"], eval_dataset=ds["test"],
                processing_class=tok, peft_config=peft_config)
tr.train()
tr.save_model(f"{W}/dpo-lora")
tok.save_pretrained(f"{W}/dpo-lora")
json.dump(tr.state.log_history, open(f"{W}/dpo-lora/historique.json", "w"), indent=1)
print("FIN", round(time.time() - t0), "s", flush=True)
