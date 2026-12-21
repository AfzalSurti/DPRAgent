"""The list of report types (specs/reports.yaml), read once."""
from functools import lru_cache

import yaml

from ..config import PRIVATE_DIR, SPECS_DIR


@lru_cache
def registry() -> dict:
    return yaml.safe_load((SPECS_DIR / "reports.yaml").read_text(encoding="utf-8"))["reports"]


def report_types():
    return list(registry())


def report_info(report_type: str) -> dict:
    return registry().get(report_type) or {}


def report_title(report_type: str) -> str:
    return report_info(report_type).get("title") or (report_type or "").title()


def submission_code(report_type: str, revision: str) -> str | None:
    codes = report_info(report_type).get("codes") or []
    if not codes:
        return None
    return codes[0] if revision == "R0" else codes[-1]


def template_path(report_type: str):
    """The Word file that gives page setup, styles and header. Falls back to the inception template."""
    for name in (report_info(report_type).get("template"), f"{report_type}_base.docx", "inception_base.docx"):
        if name and (PRIVATE_DIR / name).exists():
            return PRIVATE_DIR / name
    return None


def public_list():
    return [{"key": k, "title": v["title"], "short": v.get("short", v["title"]), "stage": v.get("stage"),
             "requires": v.get("requires", []), "recommends": v.get("recommends", []), "recce": bool(v.get("recce"))}
            for k, v in registry().items()]
