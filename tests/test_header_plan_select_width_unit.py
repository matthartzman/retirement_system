"""The header's plan select is capped, so a long saved-plan label cannot wrap the header into two rows.

Seen 2026-12-01 at 1854px: with "Saves automatically" showing and a plan list holding "Demo plan (Alex & Morgan)
(demo) (file missing)", the select took 350px and the header went from 86px to 128px. The Playwright header spec
needs a built app, so this pins the rule itself."""
import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "frontend" / "css" / "header_notices.css"


def test_plan_select_in_the_header_has_a_width_cap_and_ellipsis():
    rule = re.search(r"header \.plan-switcher select\{([^}]*)\}", CSS.read_text(encoding="utf-8"))
    assert rule, "header .plan-switcher select must be capped"
    body = rule.group(1)
    assert re.search(r"max-width:\s*\d+px", body)
    assert "text-overflow:ellipsis" in body.replace(" ", "")
