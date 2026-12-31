"""Asks the ontology the competency questions from Table 3.6 and checks the answers."""
from maizewise.knowledge import KnowledgeBase

# Open the ontology once. All the tests below use it.
kb = KnowledgeBase()


# Takes a list of answers and keeps only their codes, such as {"N", "P", "K"}
def codes(rows):
    return {r["code"] for r in rows}


# CQ1: maize needs N, P and K at planting, only N when leafy, and has no rule at tasselling
def test_cq1_nutrients_by_stage():
    assert codes(kb.stage_requirements("planting")) == {"N", "P", "K"}
    assert codes(kb.stage_requirements("vegetative")) == {"N"}
    assert kb.stage_requirements("tasselling") == []


# CQ2: two fertiliser types supply phosphorus at planting
def test_cq2_categories_that_supply_a_nutrient():
    supply_p = {c["code"] for c in kb.categories("planting") if "P" in c["nutrients"]}
    assert supply_p == {"compound_basal", "phosphorus"}


# CQ4: sandy soil has three rules. Clay has none, because no source supports one.
def test_cq4_soil_rules():
    assert codes(kb.soil_rules("sandy")) == {"N", "P", "K"}
    assert kb.soil_rules("clay") == []


# CQ5: no rule is missing a source
def test_cq5_every_rule_has_a_source():
    assert kb.rules_without_source() == []


# CQ6: the warning shows at pH 4.9, but not at 5.0 and not when the pH is unknown
def test_cq6_low_ph_caution():
    assert len(kb.cautions(4.9)) == 1
    assert kb.cautions(5.0) == []
    assert kb.cautions(None) == []


# CQ8: each symptom points to the right nutrient and lists other possible causes
def test_cq8_symptoms_and_other_causes():
    assert {s["code"]: s["nutrient"] for s in kb.symptoms()} == {"yellow_v": "N", "purple": "P", "dry_edges": "K"}
    assert all(s["other"] for s in kb.symptoms())


# Safety: text that looks like SPARQL is treated as plain text, so it finds nothing
def test_user_text_cannot_change_a_query():
    assert kb.stage_requirements('planting" . ?a ?b ?c . #') == []