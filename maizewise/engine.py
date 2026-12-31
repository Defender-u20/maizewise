"""The recommendation algorithm from section 3.5.2 of the report."""
from dataclasses import dataclass, field

# Points a nutrient gets from each kind of evidence.
# A shortage the user already knows about is the strongest evidence, so it gets 2.
WEIGHTS = {"stage": 1, "soil": 1, "symptom": 1, "shortage": 2}

# The lowest and highest soil pH the system accepts
PH_MIN, PH_MAX = 3.0, 10.0

# Shown in place of a source when the fact came from the user
ENTERED = "Entered by the user"


# What the user tells us about the field
@dataclass
class Profile:
    stage: str = ""                                 # for example "planting"
    soil: str = ""                                  # for example "sandy"
    ph: float | None = None                         # None means the user does not know it
    shortages: list = field(default_factory=list)   # for example ["N", "K"]
    none_known: bool = False                        # True if the user chose "None known"
    symptom: str = ""                               # for example "yellow_v"
    name: str = ""                                  # the name of the field
    ph_error: bool = False                          # True if the pH typed is not a number


# What the system gives back
@dataclass
class Result:
    status: str                                     # "recommended" or "insufficient"
    category: str = ""                              # the fertiliser type chosen
    category_code: str = ""                         # its short code
    about: str = ""                                 # what that fertiliser does
    targets: list = field(default_factory=list)     # nutrients with the highest score
    facts: list = field(default_factory=list)       # the reasons, each with its sources
    notes: list = field(default_factory=list)       # extra things the user should know
    cautions: list = field(default_factory=list)    # warnings, such as low pH
    problems: list = field(default_factory=list)    # why no recommendation was made
    scores: dict = field(default_factory=dict)      # the points of each nutrient


# CQ7: checks the user's answers (Table 3.8).
# Returns a list of problems. An empty list means the answers are fine.
def validate(profile, kb):
    problems = []
    # Get the allowed choices from the ontology, so they are not typed into the code
    stages = {s["code"]: s for s in kb.stages()}
    soils = {s["code"] for s in kb.soils()}
    symptoms = {s["code"] for s in kb.symptoms()}
    nutrients = {n["code"] for n in kb.nutrients()}

    # The growth stage must be given and must be one we know
    if not profile.stage:
        problems.append("Growth stage is missing. Choose the stage your maize has reached.")
    elif profile.stage not in stages:
        problems.append("This growth stage is not in the knowledge base. Choose one from the list.")

    # The soil texture must be given and must be one we know
    if not profile.soil:
        problems.append("Soil texture is missing. Ask your extension officer to help you identify it.")
    elif profile.soil not in soils:
        problems.append("This soil texture is not in the knowledge base. Choose one from the list.")

    # The pH can be left empty, but if it is given it must be a possible number
    if profile.ph_error:
        problems.append("Soil pH must be a number, for example 5.4. Leave it empty if you do not know it.")
    elif profile.ph is not None and not PH_MIN <= profile.ph <= PH_MAX:
        problems.append(f"Soil pH {profile.ph:g} is outside the possible range. Check the value on your soil test.")

    # "None known" and a shortage cannot both be true
    if profile.none_known and profile.shortages:
        problems.append("You chose “None known” and also a shortage. Choose only the one that is correct.")
    # Every shortage must be N, P or K
    if set(profile.shortages) - nutrients:
        problems.append("One of the shortages is not in the knowledge base. Choose N, P or K.")

    # The leaf symptom must be one we know, and the crop must have leaves
    if profile.symptom and profile.symptom not in symptoms:
        problems.append("This leaf symptom is not in the knowledge base. Choose one from the list.")
    elif profile.symptom and profile.stage in stages and not stages[profile.stage]["leaves"]:
        problems.append("A leaf symptom was chosen, but the crop has no leaves at this stage. Check the growth stage.")
    return problems
# CQ3: works out which fertiliser type suits the field
def recommend(profile, kb, weights=WEIGHTS):
    # Check the answers first. If something is wrong, stop and say why.
    problems = validate(profile, kb)
    if problems:
        return Result("insufficient", problems=problems)

    # Get the names to show in the sentences, such as "nitrogen" for "N"
    names = {n["code"]: n["label"] for n in kb.nutrients()}
    stage = next(s["label"].lower() for s in kb.stages() if s["code"] == profile.stage)
    soil = next(s["label"].lower() for s in kb.soils() if s["code"] == profile.soil)

    # score holds the points, facts holds the reasons, notes holds extra messages
    score, facts, notes = {}, [], []

    # Saves one reason. If it came from a rule, its sources are saved with it.
    def add(text, rule=None):
        facts.append({"text": text, "sources": rule["sources"] if rule else [],
                      "location": (rule or {}).get("location") or ("" if rule else ENTERED)})

    # Step 1: what does the crop need at this stage? Each nutrient gets 1 point.
    for rule in kb.stage_requirements(profile.stage):
        score[rule["code"]] = weights["stage"]
        add(f"Maize needs {rule['label']} at the {stage} stage.", rule)
    # No rule for this stage means no evidence, so the system does not guess
    if not score:
        return Result("insufficient", problems=[
            f"The knowledge base has no published rule for maize at the {stage} stage, so MaizeWise will not guess."])

    # Step 2: what is this soil often low in? Add 1 point if the crop also needs it now.
    for rule in kb.soil_rules(profile.soil):
        if rule["code"] in score:
            score[rule["code"]] += weights["soil"]
            add(f"{soil.capitalize()} soils are often low in {rule['label']}.", rule)

    # Step 3: which shortages does the user know about? Add 2 points.
    for code in profile.shortages:
        if code in score:
            score[code] += weights["shortage"]
            add(f"The field is known to be short of {names[code]}.")
        else:
            # The crop does not need it at this stage, so tell the user but give no points
            notes.append(f"The field is short of {names[code]}, but the rules do not call for it at the {stage} stage. "
                         "Ask your extension officer about it.")

    # Step 4: what do the leaves suggest? Add 1 point.
    if profile.symptom:
        rule = next(s for s in kb.symptoms() if s["code"] == profile.symptom)
        if rule["nutrient"] in score:
            score[rule["nutrient"]] += weights["symptom"]
            add(f"The leaf symptom “{rule['label']}” can mean a shortage of {rule['nutrient_label']}. {rule['other']}", rule)
        else:
            notes.append(f"The leaf symptom can mean a shortage of {rule['nutrient_label']}, but the rules do not call "
                         f"for it at the {stage} stage. {rule['other']} Ask your extension officer about it.")

    # Step 5: choose the fertiliser type.
    # Find the highest score and every nutrient that has it
    best = max(score.values())
    top = {code for code, value in score.items() if value == best}
    # Keep the fertilisers that supply at least one of those nutrients
    candidates = [c for c in kb.categories(profile.stage) if c["nutrients"] & top]
    if not candidates:
        wanted = " and ".join(names[c] for c in names if c in top)
        return Result("insufficient", scores=score, facts=facts, notes=notes,
                      problems=[f"No fertiliser category in the knowledge base supplies {wanted} at the {stage} stage."])

    # Decides which fertiliser comes first. The minus sign puts the biggest number first.
    def rank(category):
        supplied = category["nutrients"]
        return (-len(supplied & top),                       # 1st: supplies the most top nutrients
                -sum(score.get(n, 0) for n in supplied),    # 2nd: has the most points in total
                len(supplied - set(score)))                 # 3rd: has the fewest nutrients not needed

    candidates.sort(key=rank)
    # If the first two are equal, the system does not pick one by chance
    if len(candidates) > 1 and rank(candidates[0]) == rank(candidates[1]):
        return Result("insufficient", scores=score, facts=facts, notes=notes,
                      problems=["Two fertiliser categories fit equally well. A soil test is advised."])

    # Take the best one and write what it supplies, such as "nitrogen, phosphorus and potassium"
    chosen = candidates[0]
    supplied = [names[c] for c in names if c in chosen["nutrients"]]
    listed = supplied[0] if len(supplied) == 1 else ", ".join(supplied[:-1]) + " and " + supplied[-1]
    add(f"{chosen['label']} supplies {listed}.", chosen)

    # Send back the answer with its reasons, notes and any pH warning
    return Result("recommended", category=chosen["label"], category_code=chosen["code"], about=chosen["about"] or "",
                  targets=[names[c] for c in names if c in top], facts=facts, notes=notes,
                  cautions=[{"text": c["message"], "sources": c["sources"], "location": c["location"]}
                            for c in kb.cautions(profile.ph)], scores=score)