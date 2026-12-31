
"""Reads the ontology. This is the only file that runs SPARQL.

User input is never joined into a query string: it is passed in with
initBindings, so it cannot change the query (NFR6).
"""
# Path helps us find files. RDFLib reads the ontology and runs the queries.
from pathlib import Path
from rdflib import Graph, Literal, Namespace

# The address that every name in the ontology starts with
MW = Namespace("http://example.org/maizewise#")

# Where the ontology is: go up from this file to the project folder, then into "ontology"
DEFAULT_FILE = Path(__file__).resolve().parent.parent / "ontology" / "maizewise.ttl"

# Short names used in every query, so we can write :Crop instead of the full address
PREFIX = """PREFIX : <http://example.org/maizewise#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""


class KnowledgeBase:
    # Runs when we write KnowledgeBase(). It opens the ontology and loads all the facts.
    def __init__(self, path=DEFAULT_FILE):
        self.graph = Graph().parse(str(path))

    # Runs one query and returns the answers as a list of dictionaries.
    # The other functions use it, so this code is written only once.
    def _rows(self, query, **values):
        # Turn the user's choices into safe values for the query
        bindings = {name: Literal(value) for name, value in values.items()}
        # Ask the ontology the question
        result = self.graph.query(PREFIX + query, initBindings=bindings)
        # Get the column names, such as "code" and "label"
        names = [str(v) for v in result.vars]
        # Make one dictionary for each answer. An empty answer becomes None.
        return [{n: (None if row[n] is None else row[n].toPython()) for n in names} for row in result]

    # Used for facts that have sources. A rule with two sources comes back as two rows,
    # so this joins them into one rule with a list of sources.
    def _with_sources(self, query, key, **values):
        merged = {}
        for row in self._rows(query, **values):
            # The first time we see a rule, save it with an empty list of sources
            item = merged.setdefault(row[key], {**row, "sources": []})
            source = {"label": row["source"], "citation": row["citation"], "url": row["url"]}
            # Add the source if it is not in the list already
            if source not in item["sources"]:
                item["sources"].append(source)
        # Put the sources of each rule in alphabetical order
        for item in merged.values():
            item["sources"].sort(key=lambda s: s["label"])
        return list(merged.values())

    # ---------- Lists for the web form ----------

    # All growth stages, with a hint and whether the crop has leaves yet
    def stages(self):
        return self._rows("""SELECT ?code ?label ?hint ?leaves WHERE {
            ?s a :GrowthStage ; :code ?code ; rdfs:label ?label ; :order ?o ; :leavesVisible ?leaves .
            OPTIONAL { ?s rdfs:comment ?hint } } ORDER BY ?o""")

    # All soil textures: sandy, loam and clay
    def soils(self):
        return self._rows("""SELECT ?code ?label WHERE {
            ?s a :SoilCharacteristic ; :code ?code ; rdfs:label ?label ; :order ?o } ORDER BY ?o""")

    # All nutrients: N, P and K
    def nutrients(self):
        return self._rows("""SELECT ?code ?label WHERE {
            ?n a :Nutrient ; :code ?code ; rdfs:label ?label ; :order ?o } ORDER BY ?o""")

    # ---------- Competency questions from Table 3.6 ----------

    # CQ1: which nutrients does maize need at this stage?
    # Finds the rules for this crop and stage, then the nutrient and source of each rule
    def stage_requirements(self, stage, crop="maize"):
        return self._with_sources("""SELECT ?rule ?code ?label ?location ?source ?citation ?url WHERE {
            ?rule a :NutrientRequirement ; :forCrop/:code ?crop ; :atStage/:code ?stage ;
                  :requiresNutrient ?n ; :supportedBy ?src .
            ?n :code ?code ; rdfs:label ?label ; :order ?o .
            ?src rdfs:label ?source ; :citation ?citation ; :url ?url .
            OPTIONAL { ?rule :location ?location } } ORDER BY ?o""", "rule", stage=stage, crop=crop)

    # CQ2: which fertilisers can be used at this stage, and what do they supply?
    def categories(self, stage):
        found = {}
        # The query gives one row for each fertiliser and nutrient
        for row in self._with_sources("""SELECT ?key ?cat ?code ?label ?about ?nutrient ?location ?source ?citation ?url WHERE {
            ?cat a :FertiliserCategory ; :code ?code ; rdfs:label ?label ; :applicableAtStage/:code ?stage ;
                 :suppliesNutrient/:code ?nutrient ; :supportedBy ?src .
            ?src rdfs:label ?source ; :citation ?citation ; :url ?url .
            OPTIONAL { ?cat rdfs:comment ?about } OPTIONAL { ?cat :location ?location }
            BIND(CONCAT(?code, "/", ?nutrient) AS ?key) }""", "key", stage=stage):
            # Join the rows, so compound basal is one fertiliser with N, P and K
            cat = found.setdefault(row["code"], {**row, "nutrients": set()})
            cat["nutrients"].add(row["nutrient"])
        return sorted(found.values(), key=lambda c: c["code"])

    # CQ4: which nutrients is this soil often low in?
    def soil_rules(self, soil):
        return self._with_sources("""SELECT ?rule ?code ?label ?location ?source ?citation ?url WHERE {
            ?rule a :SoilRule ; :forSoil/:code ?soil ; :raisesPriorityOf ?n ; :supportedBy ?src .
            ?n :code ?code ; rdfs:label ?label ; :order ?o .
            ?src rdfs:label ?source ; :citation ?citation ; :url ?url .
            OPTIONAL { ?rule :location ?location } } ORDER BY ?o""", "rule", soil=soil)

    # CQ5: does every rule have a source? Returns the ones that do not, so [] is good.
    def rules_without_source(self):
        return self._rows("""SELECT ?rule WHERE {
            VALUES ?type { :NutrientRequirement :SoilRule :Symptom :FertiliserCategory :Caution }
            ?rule a ?type . FILTER NOT EXISTS { ?rule :supportedBy ?s } }""")

    # CQ6: is the soil pH low enough to show a warning?
    def cautions(self, ph):
        rows = self._with_sources("""SELECT ?rule ?limit ?message ?location ?source ?citation ?url WHERE {
            ?rule a :Caution ; :belowPH ?limit ; :message ?message ; :supportedBy ?src .
            ?src rdfs:label ?source ; :citation ?citation ; :url ?url .
            OPTIONAL { ?rule :location ?location } }""", "rule")
        # Keep a warning only if the user gave a pH and it is below the limit
        return [r for r in rows if ph is not None and ph < float(r["limit"])]

    # Every warning, whatever the pH. "-inf" is lower than any limit, so all of them match.
    def all_cautions(self):
        return self.cautions(float("-inf"))

    # CQ8: what can each leaf symptom mean, and what else could cause it?
    def symptoms(self):
        return self._with_sources("""SELECT ?rule ?code ?label ?about ?nutrient ?nutrient_label ?other ?location ?source ?citation ?url WHERE {
            ?rule a :Symptom ; :code ?code ; rdfs:label ?label ; rdfs:comment ?about ; :order ?o ;
                  :indicatesShortageOf ?n ; :otherCauses ?other ; :supportedBy ?src .
            ?n :code ?nutrient ; rdfs:label ?nutrient_label .
            ?src rdfs:label ?source ; :citation ?citation ; :url ?url .
            OPTIONAL { ?rule :location ?location } } ORDER BY ?o""", "rule")

    # All the sources, for the page that lists the references
    def sources(self):
        return self._rows("""SELECT ?label ?citation ?url WHERE {
            ?s a :Source ; rdfs:label ?label ; :citation ?citation ; :url ?url } ORDER BY ?label""")