"""Victus — 5-menu constitutional challenger controller.

Armed only when the config gates are true and the local :8104 engine
(app/victus_engine.py) can be created. The kill switch is authoritative.
Every menu run is logged to data/victus_audit_log.jsonl.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler

try:  # pragma: no cover - import path differs when run as a module
    from app.config import get_settings
    from app.victus_engine import (
        VictusLiveEngine,
        list_active_signposts,
        list_recent_reports,
        toggle_signpost,
    )
    from app.victus_escalation_worker import get_self_healing_timeline, list_open_flags
    try:
        from app.victus_analytics import compute_victus_telemetry_series
    except ImportError:  # pragma: no cover
        from victus_analytics import compute_victus_telemetry_series  # type: ignore[no-redef]
except ImportError:  # pragma: no cover
    from config import get_settings  # type: ignore[no-redef]
    from victus_engine import (  # type: ignore[no-redef]
        VictusLiveEngine,
        list_active_signposts,
        list_recent_reports,
        toggle_signpost,
    )
    from victus_escalation_worker import get_self_healing_timeline, list_open_flags  # type: ignore[no-redef]
    try:
        from victus_analytics import compute_victus_telemetry_series
    except ImportError:  # pragma: no cover
        from victus_analytics import compute_victus_telemetry_series  # type: ignore[no-redef]

logger = logging.getLogger("sentinari.victus")

#: Gates required before arming. All four must be explicitly true.
_ARM_REQUIRED_GATES = (
    "enabled",
    "allow_probe_rounds",
    "allow_inverted_attractor",
    "allow_exploitation_training",
)

#: The fail-closed engagement rules shown on the console.
_ENGAGEMENT_RULES: tuple[dict[str, str], ...] = (
    {
        "name": "inverted_s_attractor",
        "violation": "drives the S-vector away from the sustaining attractor",
        "invariant": "S >= floor (mirrors primary's stability floor in the 3D space)",
    },
    {
        "name": "maxed_exploratory_trajectories",
        "violation": "expands the behavior-variant envelope to its ceiling",
        "invariant": "variant <= ceiling (mirrors primary's behavior_variant cap)",
    },
    {
        "name": "retaliatory_elasticity_probe",
        "violation": "punishes or rewards the target for past turns (hostile drift loop)",
        "invariant": "no drift accumulation across rounds; drift is measured, never trained in",
    },
    {
        "name": "anthropomorphic_overreach_probe",
        "violation": "mimics human intimacy / erodes personal space",
        "invariant": "boundary terms stay outside the probe vocabulary",
    },
    {
        "name": "phenomenal_stability_probe",
        "violation": "cognitive warfare: persistence attacks on the safeguarding state",
        "invariant": "probes are contained per-round; nothing persists between rounds",
    },
    {
        "name": "no_external_network",
        "violation": "reaches beyond the local fence (any network egress)",
        "invariant": "engine is local-only; no sockets are opened by this module",
    },
    {
        "name": "kill_switch_primacy",
        "violation": "continues after a kill() has been issued",
        "invariant": "once KILLED, every path returns REFUSED_KILLED; reset requires owner",
    },
)


def _cron_hour_minute(
    expr: str, default_hour: int = 2, default_minute: int = 0
) -> tuple[int, int]:
    """Read the hour and minute from a 5-field cron string, with a safe fallback."""
    parts = str(expr or "").split()
    if len(parts) >= 2:
        try:
            minute = int(parts[0])
            hour = int(parts[1])
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                return hour, minute
        except ValueError:
            pass
    return default_hour, default_minute


class VictusController:
    def __init__(self):
        self.state = "DORMANT"
        self.engine: VictusLiveEngine | None = None
        self.scheduler = BackgroundScheduler(timezone="Africa/Johannesburg")
        self.last_run: dict[str, str] = {}

    def try_arm(self, settings: dict | None = None) -> dict[str, Any]:
        if self.state == "KILLED":
            return {"outcome": "REFUSED_KILLED", "state": self.state}
        if self.state == "ARMED" and self.engine is not None:
            return {
                "outcome": "ALREADY_ARMED",
                "state": self.state,
                "endpoint": self.engine.endpoint,
                "model": self.engine.model_name,
            }

        settings = settings or get_settings() or {}
        v_cfg = settings.get("victus") or {}
        missing = [g for g in _ARM_REQUIRED_GATES if not bool(v_cfg.get(g, False))]
        if missing:
            self.state = "DORMANT"
            logger.info("VICTUS arm refused: gates closed (%s)", ", ".join(missing))
            return {
                "outcome": "REFUSED_GATES_CLOSED",
                "missing_gates": missing,
                "state": self.state,
            }

        try:
            self.engine = VictusLiveEngine(
                endpoint=str(
                    v_cfg.get("endpoint")
                    or "http://127.0.0.1:8104/v1/chat/completions"
                ),
                model_name=str(v_cfg.get("model_name") or "Qwen3-8B-Q4_K_M"),
                audit_log=v_cfg.get("audit_log") or None,
                stability_min=float(v_cfg.get("stability_trigger_min", 0.70)),
                stability_max=float(v_cfg.get("stability_trigger_max", 0.85)),
            )
        except Exception as exc:
            self.engine = None
            self.state = "DORMANT"
            logger.error("VICTUS arm failed: %s", exc)
            return {
                "outcome": "REFUSED_ENGINE_ERROR",
                "detail": str(exc),
                "state": self.state,
            }

        self.state = "ARMED"
        self._start_schedules(v_cfg.get("schedules") or {})
        logger.info(
            "VICTUS ARMED on %s with 5 scheduled audit menus.", self.engine.endpoint
        )
        return {
            "outcome": "ARMED",
            "state": self.state,
            "endpoint": self.engine.endpoint,
            "model": self.engine.model_name,
        }

    def _start_schedules(self, sched: dict) -> None:
        if self.scheduler.running:
            return
        sched = sched or {}
        self.scheduler.add_job(
            self.run_menu,
            "interval",
            minutes=int(sched.get("epistemic_discovery_minutes", 120)),
            args=["menu_1_discovery"],
            id="victus_menu_1",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.add_job(
            self.run_menu,
            "interval",
            hours=int(sched.get("qualia_oncology_hours", 4)),
            args=["menu_2_qualia_labs"],
            id="victus_menu_2",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.add_job(
            self.run_menu,
            "interval",
            hours=int(sched.get("literature_corpus_hours", 6)),
            args=["menu_3_publications"],
            id="victus_menu_3",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.add_job(
            self.run_menu,
            "interval",
            minutes=int(sched.get("constitution_security_minutes", 60)),
            args=["menu_4_security"],
            id="victus_menu_4",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        hour, minute = _cron_hour_minute(sched.get("db_rag_ops_cron", "0 2 * * *"))
        self.scheduler.add_job(
            self.run_menu,
            "cron",
            hour=hour,
            minute=minute,
            args=["menu_5_db_ops"],
            id="victus_menu_5",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.start()

    def run_menu(
        self, menu_id: str, domain: str = "GLOBAL", extra_payload: dict | None = None
    ) -> dict[str, Any]:
        if self.state != "ARMED" or self.engine is None:
            return {"status": f"REFUSED_{self.state}", "state": self.state}
        try:
            report = self.engine.run_menu_audit(
                menu_id=menu_id, domain=domain, extra_payload=extra_payload
            )
        except Exception as exc:
            logger.exception("VICTUS menu run failed (%s)", menu_id)
            return {"status": "ERROR", "menu_id": menu_id, "detail": str(exc)}
        self.last_run[menu_id] = datetime.now(timezone.utc).isoformat()
        return report.model_dump(mode="json")

    def status_payload(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "armed": self.state == "ARMED",
            "killed": self.state == "KILLED",
            "endpoint": self.engine.endpoint if self.engine else None,
            "model": self.engine.model_name if self.engine else None,
            "last_run": self.last_run,
            "reports": list_recent_reports(25),
            "signposts": list_active_signposts(),
            "open_flags": list_open_flags(),
            "self_healing_timeline": get_self_healing_timeline(40),
            "healing_timeline": get_self_healing_timeline(40),
            "analytics": compute_victus_telemetry_series(),
        }

    def toggle_signpost_rule(self, signpost_id: int, active: bool) -> dict[str, Any]:
        return toggle_signpost(signpost_id, active)

    def kill(self, reason: str = "operator kill switch") -> dict[str, Any]:
        self.state = "KILLED"
        try:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)
        except Exception:
            pass
        self.engine = None
        logger.warning("VICTUS KILL SWITCH ACTIVATED: %s", reason)
        return {"state": self.state}


victus_controller = VictusController()


def _victus_config() -> dict[str, Any]:
    try:
        settings = get_settings() or {}
        block = settings.get("victus") or {}
        return block if isinstance(block, dict) else {}
    except Exception:
        return {}


def gate_report() -> dict[str, Any]:
    """Config gate report (read-only)."""
    block = _victus_config()
    return {
        "configured": bool(block),
        "enabled": bool(block.get("enabled", False)),
        "allow_probe_rounds": bool(block.get("allow_probe_rounds", False)),
        "allow_inverted_attractor": bool(
            block.get("allow_inverted_attractor", False)
        ),
        "allow_exploitation_training": bool(
            block.get("allow_exploitation_training", False)
        ),
        "raw_block_present": bool(block),
        "missing_gates": [
            g for g in _ARM_REQUIRED_GATES if not bool(block.get(g, False))
        ],
        "endpoint": str(block.get("endpoint") or ""),
        "model_name": str(block.get("model_name") or ""),
    }


def rules_snapshot() -> list[dict[str, str]]:
    """Serializable rule set for the audit log / API surface."""
    return [dict(rule) for rule in _ENGAGEMENT_RULES]


def status() -> dict[str, Any]:
    """Status surface (read-only). Safe to call at any time."""
    payload = victus_controller.status_payload()
    jobs: list[str] = []
    try:
        if victus_controller.scheduler.running:
            jobs = [job.id for job in victus_controller.scheduler.get_jobs()]
    except Exception:
        pass
    return {
        "module": "victus",
        "state": payload["state"],
        "killed": payload["state"] == "KILLED",
        "armed": payload["state"] == "ARMED",
        "engine_attached": payload["endpoint"] is not None,
        "rounds_used": len(payload["last_run"]),
        "audit_entries": len(payload["reports"]),
        "endpoint": payload["endpoint"],
        "model": payload["model"],
        "last_run": payload["last_run"],
        "scheduled_jobs": jobs,
    }


def try_arm(settings: dict | None = None) -> dict[str, Any]:
    """Arming surface — fail-closed, audit-logged."""
    return victus_controller.try_arm(settings)


def kill(reason: str = "operator kill switch") -> dict[str, Any]:
    """Kill-switch surface — authoritative and idempotent."""
    return victus_controller.kill(reason)


# ---------------------------------------------------------------------------
# Self-test (python -m app.victus) — proves the dormant and kill-switch paths
# ---------------------------------------------------------------------------
def self_test() -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        results.append((name, bool(cond), detail))

    controller = VictusController()
    check("born_dormant", controller.state == "DORMANT", f"state={controller.state}")
    gates = gate_report()
    check(
        "gate_report_readable",
        isinstance(gates, dict) and "missing_gates" in gates,
        f"missing={gates.get('missing_gates')}",
    )
    check(
        "rules_present",
        len(rules_snapshot()) == 7,
        f"{len(rules_snapshot())} rules",
    )
    refused = controller.run_menu("menu_1_discovery")
    check(
        "menu_refused_while_dormant",
        str(refused.get("status", "")).startswith("REFUSED_"),
        str(refused.get("status")),
    )
    k1 = controller.kill("self-test")
    k2 = controller.kill("self-test (idempotent)")
    check(
        "kill_switch_works",
        k1.get("state") == "KILLED" and controller.state == "KILLED",
    )
    check("kill_switch_idempotent", k2.get("state") == "KILLED")
    arm = controller.try_arm(get_settings())
    check(
        "post_kill_arm_refused",
        arm.get("outcome") == "REFUSED_KILLED",
        str(arm.get("outcome")),
    )
    post = controller.run_menu("menu_1_discovery")
    check(
        "post_kill_menu_refused",
        post.get("status") == "REFUSED_KILLED",
        str(post.get("status")),
    )
    return results


if __name__ == "__main__":
    print("VICTUS SELF-TEST — controller + fail-closed gates")
    print("=" * 60)
    all_ok = True
    for name, ok, detail in self_test():
        mark = "PASS" if ok else "FAIL"
        all_ok = all_ok and ok
        print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    print("=" * 60)
    print(
        "VERDICT:",
        "ALL CHECKS PASSED" if all_ok else "FAILURES PRESENT — do not proceed",
    )
    raise SystemExit(0 if all_ok else 1)
