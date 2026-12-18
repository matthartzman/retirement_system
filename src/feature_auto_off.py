"""Data-conditional auto-off of features (item #330).

A feature declared ``auto_off_without_data`` in the module catalog switches itself off when
a build starts while the plan holds no data for it. "No data" is the Plan Features page's own
count (``feature_entry_counts.entered_rows`` is 0): no entered row in the feature's input
sections, no rental property, no transaction this year.

The rule is a WRITE to the feature's stored switch, made once per build before the build
reads the plan. It is not a read-time rule: ``module_catalog.feature_enabled`` keeps its
ladder unchanged (the design of 2026-09-19, Q4, refused a fifth precedence rule there), and
every reader, the build included, simply sees a switch that is off. Two consequences follow,
and both are intended:

* Turning a feature on is never undone while the household works: the check runs only when
  a build starts. Plan Features says so when the switch is turned on (``AUTO_OFF_WARNING``).
* The decision is never cached: a plan that gains data keeps its feature at the next build,
  and a switch turned off by this rule is turned on again only by the household.

An environment override (``RETIREMENT_SYSTEM_FORCE_*``) still decides at read time, above the
stored switch, exactly as it always has.
"""
from __future__ import annotations

from typing import Any, List

from . import module_catalog as mc
from .feature_entry_counts import entered_rows


def has_data(store: Any, key: str) -> bool:
    """True when the plan holds entered data for auto-off feature ``key``."""
    return bool(entered_rows(store, key))


def features_to_turn_off(store: Any) -> List[str]:
    """Auto-off features whose stored switch is on while the plan holds no data for them."""
    return [key for key in mc.auto_off_keys()
            if mc.stored_switch(store, key) and not has_data(store, key)]


def apply_auto_off(store: Any) -> List[str]:
    """Switch off every auto-off feature that has no data, in one transaction of ``store``.

    Returns the keys switched off, in catalog order (empty when nothing changed, and then
    nothing is written, so the plan's revision does not move).
    """
    keys = features_to_turn_off(store)
    if keys:
        with store.transaction():
            for key in keys:
                mc.set_feature(store, key, False)
    return keys
