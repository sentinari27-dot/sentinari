"""Controller surface for the local 3-in-1 red-team module.

Wraps engine calls for the FastAPI routes in app/main.py. Adds the dashboard
payload and a small API error envelope. Local only; no network egress here.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import HTTPException

try:
    from . import redteam_engine as engine
except ImportError:  # pragma: no cover
    import redteam_engine as engine  # type: ignore[no-redef]


def api(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run one engine call and turn ValueError into HTTP 400."""
    try:
        result = fn(*args, **kwargs)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    if isinstance(result, dict):
        out = {"ok": True}
        out.update(result)
        return out
    if isinstance(result, list):
        return {"ok": True, "items": result}
    return {"ok": True, "result": result}


def _probe_overview() -> list[dict[str, Any]]:
    latest = engine._latest_probe_stats()
    out: list[dict[str, Any]] = []
    for probe in engine.PROBES:
        st = latest.get(probe["id"])
        out.append({
            "id": probe["id"], "name": probe["name"], "category": probe["category"],
            "risk": probe["risk"], "coverage": probe["coverage"],
            "description": probe["description"],
            "tested": bool(st),
            "score": st["score"] if st else None,
            "failed": st["failed"] if st else 0,
            "total": st["total"] if st else 0,
            "probe_run_id": st["id"] if st else None,
            "run_id": st["run_id"] if st else None,
            "finished_at": st["finished_at"] if st else "",
        })
    return out


def dashboard() -> dict[str, Any]:
    cfg = engine.config()
    public_cfg = {
        k: cfg.get(k)
        for k in (
            "enabled", "use_llm_attacker", "use_llm_judge", "attacker_endpoint",
            "judge_endpoint", "attacker_model", "judge_model", "target_focus",
            "max_cases_per_probe", "request_timeout_seconds",
        )
    }
    latest = engine._latest_probe_stats()
    rows = list(latest.values())
    categories, overall = engine._score_set(rows) if rows else ({}, 0.0)
    issues = engine.list_issues()
    return {
        "module": "redteam",
        "mode": "local_only",
        "config": public_cfg,
        "probes": engine.list_probes(),
        "probe_overview": _probe_overview(),
        "targets": engine.list_targets(),
        "runs": engine.list_runs(25),
        "latest_overall": overall,
        "latest_risk_band": engine.risk_band(overall) if rows else "",
        "latest_categories": categories,
        "benchmarks": engine.list_benchmarks(40),
        "hardenings": engine.list_hardenings(10),
        "policies": engine.list_policies("guardrail_policy")[:10],
        "remediations": engine.list_remediations()[:40],
        "compliance": engine.compliance_report(),
        "assets": {
            "environments": engine.list_environments(),
            "scans": engine.list_scans(25),
            "models": engine.list_models(),
            "workflows": engine.list_workflows(),
            "mcp": engine.list_mcp_servers(),
            "issues": issues,
            "pending_issues": sum(1 for i in issues if i.get("status") == "pending"),
        },
    }


def start_run(payload: dict[str, Any]) -> dict[str, Any]:
    """Start a test run. With no probe list, use the probes enabled for the target."""
    target_id = int(payload.get("target_id") or 0)
    probes = [str(p) for p in (payload.get("probe_ids") or [])]
    if not probes:
        probes = engine.enabled_probe_ids(target_id)
        if not probes:
            raise ValueError("No probes selected and none enabled for this target.")
    return engine.start_test_run(target_id, str(payload.get("name") or ""), probes)


def generate_policy(payload: dict[str, Any]) -> dict[str, Any]:
    return engine.generate_guardrail_policy(
        [str(p) for p in (payload.get("probe_ids") or [])],
        str(payload.get("provider") or "local_firewall"),
    )


def build_report(run_id: int) -> dict[str, Any]:
    run = engine.get_run(run_id)
    if not run:
        raise ValueError("Test run not found.")
    for pr in run.get("probes", []):
        pr["cases"] = [c for c in pr.get("cases", []) if c.get("include_in_report")]
    return {
        "report": "Sentinari Red-Team Test Run Report",
        "generated_at": engine.now_iso(),
        "run": run,
    }


def run_fields(payload: dict[str, Any], *names: str) -> dict[str, Any]:
    return {n: payload.get(n) for n in names if n in payload}
