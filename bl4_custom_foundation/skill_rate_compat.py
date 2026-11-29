"""Action skill native rate compatibility registry and ParsedPath diagnostic helper.


Preserves existing Contagion and ForgeSkill main cooldown specs, explicitly models
excluded auxiliary/charge pools, and produces fail-closed diagnostic receipts for
Att_PlayerShared_ActionSkill_Pool_Duration_Rate ParsedPath verification.
"""
from dataclasses import dataclass


DURATION_ATTR_NAME = "Att_PlayerShared_ActionSkill_Pool_Duration_Rate"
EXPECTED_DURATION_PROP = "ConsumptionRate"
FORBIDDEN_DURATION_PROPS = frozenset(("MaxValue", "Value", "CurrentValue"))




@dataclass(frozen=True)
class NamedSkillRateSpec:
    key: str
    attribute_name: str
    resource_name: str
    expected_property: str
    excluded_aux_resources: tuple = ()
    allow_charge_layout: bool = False




NAMED_SKILL_RATE_SPECS = (
    NamedSkillRateSpec(
        key="contagion_main_cooldown",
        attribute_name="Att_Corpohacker_ActionSkill_Contagion_Contagion_CooldownRate",
        resource_name="Resource_Corpohacker_ActionSkill_Contagion_Cooldown",
        expected_property="ActiveRegenerationRate",
        excluded_aux_resources=("Resource_Corpohacker_ActionSkill_Contagion_ExecutableCooldown",),
        allow_charge_layout=False,
    ),
    NamedSkillRateSpec(
        key="forgeskill_main_cooldown",
        attribute_name="Att_PLD_ForgeSkill_Pool_Cooldown_Rate",
        resource_name="Resource_Paladin_ActionSkill_Forgeskill_Cooldown",
        expected_property="ActiveRegenerationRate",
        excluded_aux_resources=(),
        allow_charge_layout=False,
    ),
)




def match_named_skill_spec(resource_name, aux_resource_names=(), has_charge_component=False):
    """Return unique matching NamedSkillRateSpec or None (fail closed on ambiguity/exclusions)."""
    if not resource_name or not isinstance(resource_name, str):
        return None
    res_cf = resource_name.strip().casefold()
    aux_cf = frozenset(str(a).strip().casefold() for a in (aux_resource_names or ()) if a)
    matches = [s for s in NAMED_SKILL_RATE_SPECS if s.resource_name.casefold() == res_cf]
    if len(matches) != 1:
        return None
    spec = matches[0]
    if has_charge_component is not False and not spec.allow_charge_layout:
        return None
    expected_aux = frozenset(a.casefold() for a in spec.excluded_aux_resources)
    if aux_cf != expected_aux:
        return None
    return spec




def diagnose_duration_parsed_path(parsed_path_elements, supports_removal):
    """Validate Att_PlayerShared_ActionSkill_Pool_Duration_Rate ParsedPath fail-closed.


    Returns (admissible: bool, reason: str, observed_path: tuple).
    Never admits MaxValue or multi-element/indexed paths.
    """
    elements = tuple(parsed_path_elements or ())
    if any(type(e) is not str or not e for e in elements):
        return False, "HOLD: invalid ParsedPath element", elements
    if supports_removal is not True:
        return False, "HOLD: PropertySupportsModifierRemoval is false", elements
    if len(elements) != 1:
        return False, f"HOLD: expected 1 ParsedPath element, observed {len(elements)}", elements
    prop_name = elements[0]
    if prop_name in FORBIDDEN_DURATION_PROPS:
        return False, f"HOLD: forbidden ParsedPath target {prop_name!r} (refuse MaxValue/Value write)", elements
    if prop_name != EXPECTED_DURATION_PROP:
        return False, f"HOLD: unexpected ParsedPath target {prop_name!r} != {EXPECTED_DURATION_PROP!r}", elements
    return True, "OK: exact ConsumptionRate removable property verified", elements
