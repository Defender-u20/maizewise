"""Checks that the engine gives the right answer, and refuses when it should."""
import csv
from pathlib import Path
import pytest
from maizewise.engine import ENTERED, Profile, recommend
from maizewise.knowledge import DEFAULT_FILE, KnowledgeBase

kb = KnowledgeBase()
# The folder that holds the test fields
DATA = Path(__file__).resolve().parent.parent / "data"


# Reads a file of test fields and returns one dictionary for each line
def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


# Turns one line of the file into a Profile
def profile(row):
    return Profile(stage=row["stage"], soil=row["soil"], ph=float(row["ph"]) if row["ph"] else None,
                   shortages=row["shortage"].split("+") if row["shortage"] else [],
                   none_known=row.get("none_known") == "yes", symptom=row["symptom"])


# CQ7: runs once for each of the 10 bad fields.
# Each one must be refused, and for the right reason.
@pytest.mark.parametrize("row", load("scenarios_invalid.csv"), ids=lambda r: r["no"])
def test_invalid_profiles_are_refused_with_the_right_reason(row):
    r = recommend(profile(row), kb)
    # "|" separates the reasons when a field has more than one problem
    wanted = row["reason"].split("|")
    assert r.status == "insufficient" and len(r.problems) == len(wanted)
    assert all(any(w in p for p in r.problems) for w in wanted)


# Runs once for each of the 20 good fields.
# Every reason shown must have a source or come from the user.
@pytest.mark.parametrize("row", load("scenarios_valid.csv"), ids=lambda r: r["no"])
def test_every_fact_has_a_source_or_was_entered_by_the_user(row):
    r = recommend(profile(row), kb)
    assert r.facts or r.problems
    assert all(f["sources"] or f["location"] == ENTERED for f in r.facts)
    assert all(c["sources"] for c in r.cautions)


# CQ3: the example worked out by hand: N 2, P 4, K 2, so compound basal
def test_scoring_example():
    r = recommend(Profile("planting", "sandy", shortages=["P"]), kb)
    assert r.scores == {"N": 2, "P": 4, "K": 2}
    assert r.category_code == "compound_basal" and r.targets == ["phosphorus"]


# A potassium shortage at the vegetative stage does not change the answer, but the user is told
def test_shortage_not_needed_now_becomes_a_note():
    r = recommend(Profile("vegetative", "clay", shortages=["K"]), kb)
    assert r.category_code == "nitrogen_top" and "potassium" in r.notes[0]


# No rule for tasselling means no recommendation
def test_no_rule_means_no_guess():
    assert recommend(Profile("tasselling", "loam"), kb).status == "insufficient"


# The pH warning shows at 4.9 and not at 5.0
def test_ph_boundaries():
    assert recommend(Profile("planting", "loam", 4.9), kb).cautions
    assert not recommend(Profile("planting", "loam", 5.0), kb).cautions


# NFR5: adds an invented rule to a copy of the ontology. The answer must change
# although the Python has not. tmp_path is a temporary folder, so your file is safe.
def test_new_rule_in_the_file_is_used_without_changing_python(tmp_path):
    extra = """
:Test_K a :NutrientRequirement ; :forCrop :Maize ; :atStage :Vegetative ; :requiresNutrient :Potassium ; :supportedBy :FAO2006 .
:Test_NK a :FertiliserCategory ; :code "test_nk" ; rdfs:label "Test N and K" ; :suppliesNutrient :Nitrogen , :Potassium ;
  :applicableAtStage :Vegetative ; :supportedBy :FAO2006 .
"""
    f = tmp_path / "changed.ttl"
    f.write_text(DEFAULT_FILE.read_text(encoding="utf-8") + extra, encoding="utf-8")
    assert recommend(Profile("vegetative", "clay", shortages=["K"]), KnowledgeBase(f)).category_code == "test_nk"


# Adds an invented fertiliser that is equal to nitrogen top dressing.
# The system must refuse and not pick one by chance.
def test_equal_categories_are_refused(tmp_path):
    extra = """
:Twin a :FertiliserCategory ; :code "twin" ; rdfs:label "Twin" ; :suppliesNutrient :Nitrogen ; :applicableAtStage :Vegetative ; :supportedBy :FAO2006 .
"""
    f = tmp_path / "twin.ttl"
    f.write_text(DEFAULT_FILE.read_text(encoding="utf-8") + extra, encoding="utf-8")
    assert "equally well" in recommend(Profile("vegetative", "clay"), KnowledgeBase(f)).problems[0]