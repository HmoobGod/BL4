"""Deterministic classifier for live AOakPlayerController.LuckCategoryAttributesState rows.


Extends read-only luck_categories snapshots to classify which live player-owned
categories are safely admissible as ScaleMultiply ModifiableAttribute targets
versus read-only Formula or additive categories. Zero runtime writes.
"""
import math


GEAR_LUCK_CATEGORY = "LuckCategory_Gear"
ADMISSIBLE_CATEGORY_TYPE = "ModifiableAttribute"
ADMISSIBLE_MODIFIER_TYPE = "ScaleMultiply"




def classify_luck_category_rows(rows):
    """Classify immutable luck snapshot rows into read-only scale_candidates, formula_readonly, and rejected.


    Each row is expected to be a mapping with keys:
    - name (str): FGbxDefPtr._name
    - category_type (str): e.g. 'ModifiableAttribute' or 'Formula'
    - modifier_type (str): e.g. 'ScaleMultiply' or 'PostAdd'
    - value (float)
    - base_value (float)
    """
    writable_scale = []
    formula_readonly = []
    rejected = []
    rows = tuple(rows or ())
    if len(rows)>128:raise ValueError("oversized luck snapshot")
    names = [r.get("name") for r in rows]
    counts = {}
    for n in names:
        if type(n) is str:counts[n.casefold()]=counts.get(n.casefold(),0)+1


    for row in (rows or ()):
        name = row.get("name", "")
        if type(name) is not str:raise ValueError("invalid category token")
        cf = name.casefold()
        if not name or name != name.strip() or cf in ("none","null") or counts.get(cf)!=1:
            rejected.append((name, "missing_or_duplicate_name"))
            continue


        cat_type = str(row.get("category_type", "")).strip()
        mod_type = str(row.get("modifier_type", "")).strip()
        val = row.get("value")
        base = row.get("base_value")


        if cat_type == "Formula":
            formula_readonly.append(name)
            continue
        if cat_type != ADMISSIBLE_CATEGORY_TYPE:
            rejected.append((name, f"unsupported_category_type:{cat_type}"))
            continue
        if mod_type != ADMISSIBLE_MODIFIER_TYPE:
            rejected.append((name, f"unsupported_modifier_type:{mod_type}"))
            continue
        if (
            isinstance(val, bool)
            or isinstance(base, bool)
            or not isinstance(val, (int, float))
            or not isinstance(base, (int, float))
            or not math.isfinite(val)
            or not math.isfinite(base)
            or val <= 0.0
            or base <= 0.0
            or abs(float(val) - float(base)) > 1e-6 * max(1.0, abs(float(base)))
        ):
            rejected.append((name, "invalid_or_unequal_baseline"))
            continue


        writable_scale.append(name)


    return {
        "scale_candidates": tuple(sorted(writable_scale, key=str.casefold)),
        "formula_readonly": tuple(sorted(formula_readonly, key=str.casefold)),
        "rejected": tuple(rejected),
        "has_gear_category": any(n.casefold() == GEAR_LUCK_CATEGORY.casefold() for n in writable_scale),
    }
