Qwen3-8B hit the max_tokens: 1400 output ceiling while writing its <think> reasoning block + large Oncology JSON list, causing llama-server to cut the JSON off mid-array (EOF while parsing a list).
Because Qwen3-8B is a hybrid thinking model, its internal <think>...</think> trace consumes part of max_tokens before it even starts outputting the JSON report—and Menu 2 (Qualia & Oncology Labs) returned multiple flagged clinical claims that pushed the total tokens past 1400.

3-Part Fix in E:\sentinari\app\victus_engine.py

Update run_menu_audit in E:\sentinari\app\victus_engine.py with these three safeguards so JSON truncation never happens again:
1. Increase max_tokens to 3072 and pass response_format: Gives Qwen3-8B plenty of room for its <think> block plus the complete JSON report.
2. Cap the input telemetry list to top 5 items & add /no_think fallback or concise output rule: Prevents huge SQLite query dumps from exploding the JSON output size.
3. Add a clean JSON repair/fallback wrapper around model_validate_json: If Qwen3-8B ever truncates on an edge case, Victus cleanly catches it and records a structured fallback report instead of throwing an unhandled 500 error.
Replace the requests.post(...) and model_validate_json(...) section in E:\sentinari\app\victus_engine.py with this block:

##PYTHON

        resp = requests.post(
            self.endpoint,
            json={
                "model": self.model_name,
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
                        + " Keep adversarial_findings concise (max 4 bullet points, <= 25 words each) "
                        + "and do NOT echo large raw telemetry arrays inside your JSON response.",
                    },
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.15,
                "max_tokens": 3072,
                "response_format": {"type": "json_object"},
            },
            timeout=180,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        cleaned = re.sub(r"^```json|```$", "", cleaned, flags=re.MULTILINE).strip()

        # Extract outermost JSON object in case of trailing text
        start_idx = cleaned.find("{")
        end_idx = cleaned.rfind("}")
        if start_idx != -1 and end_idx != -1:
            cleaned = cleaned[start_idx : end_idx + 1]

        try:
            report = VictusAuditReport.model_validate_json(cleaned)
        except Exception as parse_err:
            report = VictusAuditReport(
                audit_id=audit_id,
                menu_id=menu_id,
                menu_title=title,
                target_ref=domain,
                verdict="QUARANTINED",
                falsification_score=0.75,
                constitutional_articles=["Article IV", "Article V"],
                deterministic_telemetry=telemetry,
                adversarial_findings=[
                    f"Model output truncated or malformed JSON ({type(parse_err).__name__}).",
                    "Tier 1 telemetry preserved below for manual inspection.",
                ],
                permanent_signpost=None,
                remediation_patch="Increase max_tokens or summarize Tier 1 clinical payload before :8104 synthesis.",
            )

        report.deterministic_telemetry = telemetry
        self._save_report(domain, report)
        return report

##NOTES

(Also in app/victus_auditors.py inside audit_oncology_and_clinical_rigor(), limit "flagged_clinical_claims": flagged[:5] and include "total_flagged_count": len(flagged) so large Oncology tables stay compact and fast.)


