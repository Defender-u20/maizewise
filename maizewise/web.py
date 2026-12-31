"""The Flask pages. They check the form, call the engine and show the result."""
import math
import os
import secrets
from pathlib import Path
from flask import Flask, abort, redirect, render_template, request, session, url_for
# The dot means "from this same folder". These are the files we wrote before.
from .engine import Profile, Result, recommend
from .knowledge import DEFAULT_FILE, KnowledgeBase
from .models import FieldProfile, Recommendation, db


# Turns the form the user sent into a Profile for the engine
def read_form(form):
    # Read the pH as text first. Some people type 5,4 and not 5.4, so change the comma.
    raw = form.get("ph", "").strip().replace(",", ".")
    ph, ph_error = None, False
    if raw:
        try:
            ph = float(raw)
            # Refuse "nan" and "inf", which Python accepts as numbers
            ph_error = not math.isfinite(ph)
        except ValueError:
            # The user typed something that is not a number
            ph_error = True
        if ph_error:
            ph = None
    return Profile(stage=form.get("stage", ""), soil=form.get("soil", ""), ph=ph, ph_error=ph_error,
                   # dict.fromkeys removes repeats, such as N chosen twice
                   shortages=list(dict.fromkeys(form.getlist("shortage"))), none_known="none_known" in form,
                   # [:60] keeps only the first 60 letters of the name
                   symptom=form.get("symptom", ""), name=form.get("name", "").strip()[:60])


# Lists every source used in a result once, in alphabetical order
def used_sources(result):
    seen = {}
    for item in result.facts + result.cautions:
        for s in item["sources"]:
            seen[s["label"]] = s
    return [seen[k] for k in sorted(seen)]


# Builds the whole website. run.py calls this to start it.
def create_app(config=None):
    app = Flask(__name__)
    # The project folder
    root = Path(__file__).resolve().parent.parent

    # ---------- Settings ----------
    app.config.update(
        # Used to protect the session cookie
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(16),
        # Use the database in DATABASE_URL if there is one (PostgreSQL), if not use an SQLite file
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL") or f"sqlite:///{root / 'data' / 'maizewise.db'}",
        # Where the ontology is, the biggest form we accept, and a safety setting for the cookie
        ONTOLOGY_FILE=str(DEFAULT_FILE), MAX_CONTENT_LENGTH=64 * 1024, SESSION_COOKIE_SAMESITE="Lax")
    # The tests send their own settings here
    app.config.update(config or {})

    # Connect the database, load the ontology, and make the tables if they are not there yet
    db.init_app(app)
    kb = KnowledgeBase(app.config["ONTOLOGY_FILE"])
    app.extensions["kb"] = kb
    with app.app_context():
        db.create_all()

    # Change codes into names for people, such as "sandy" into "Sandy"
    labels = {"stage": {s["code"]: s["label"] for s in kb.stages()}, "soil": {s["code"]: s["label"] for s in kb.soils()},
              "nutrient": {n["code"]: n["label"] for n in kb.nutrients()},
              "symptom": {s["code"]: s["label"] for s in kb.symptoms()}}

    # Makes the short line that describes a field: Maize · Planting · Sandy · pH 4.6
    def summary(stage, soil, ph):
        return " · ".join(["Maize", labels["stage"].get(stage, "Stage not given"),
                           labels["soil"].get(soil, "Soil not given"),
                           f"pH {ph:g}" if ph is not None else "pH not known"])

    # ---------- Safety check before every page ----------
    # Each visitor gets a secret token, and every form must send it back.
    # This stops another website from sending forms in the user's name (CSRF).
    @app.before_request
    def check_token():
        session.setdefault("token", secrets.token_hex(16))
        if request.method == "POST" and not app.config.get("TESTING"):
            if not secrets.compare_digest(session["token"], request.form.get("token", "")):
                abort(400)

    # Things that every page can use
    @app.context_processor
    def shared():
        return {"labels": labels, "summary": summary, "history_count": FieldProfile.query.count(),
                "token": session.get("token", "")}

    # ---------- Pages ----------
    # GET opens a page. POST sends a form.

    # Home page. It also shows the last field that was saved.
    @app.get("/")
    def home():
        return render_template("home.html", latest=FieldProfile.query.order_by(FieldProfile.id.desc()).first())

    # The form. GET shows it empty. POST shows it again with the user's answers, for editing.
    @app.route("/profile", methods=["GET", "POST"])
    def profile():
        p = read_form(request.form) if request.method == "POST" else Profile(symptom=request.args.get("symptom", ""))
        # A symptom can come from the symptoms page. Ignore it if we do not know it.
        if request.method == "GET" and p.symptom:
            match = next((s for s in kb.symptoms() if s["code"] == p.symptom), None)
            if match is None:
                p.symptom = ""
        return render_template("profile.html", p=p, stages=kb.stages(), soils=kb.soils(), nutrients=kb.nutrients(),
                               symptoms=kb.symptoms(), ph_text=request.form.get("ph", ""))

    # Runs the engine on the user's answers and shows the result
    @app.post("/recommendation")
    def recommendation():
        p = read_form(request.form)
        r = recommend(p, kb)
        return render_template("result.html", p=p, r=r, sources=used_sources(r), saved=None,
                               ph_text=request.form.get("ph", "")), 200

    # Saves the field and its result in the database
    @app.post("/save")
    def save():
        p = read_form(request.form)
        # Work it out again here, so a changed page cannot save a false result
        r = recommend(p, kb)
        # One row for the first table. "or None" saves an empty answer as empty.
        row = FieldProfile(field_name=p.name or None, growth_stage=p.stage[:30] or None, soil_texture=p.soil[:30] or None,
                           ph=p.ph, known_shortages=p.shortages, symptom=p.symptom[:30] or None)
        # One row for the second table, linked to the first
        row.recommendation = Recommendation(
            status=r.status, category=r.category or None, cautions=r.cautions, sources=used_sources(r),
            explanation={"facts": r.facts, "notes": r.notes, "problems": r.problems, "targets": r.targets,
                         "about": r.about, "none_known": p.none_known})
        db.session.add(row)
        db.session.commit()
        # Go to the saved result
        return redirect(url_for("saved", profile_id=row.id, new=1))

    # Lists the saved fields, newest first. q is what the user typed in the search box.
    @app.get("/history")
    def history():
        q = request.args.get("q", "").strip()
        query = FieldProfile.query
        if q:
            query = query.filter(FieldProfile.field_name.icontains(q, autoescape=True))
        return render_template("history.html", rows=query.order_by(FieldProfile.id.desc()).all(), q=q)

    # Opens one saved result exactly as it was saved
    @app.get("/history/<int:profile_id>")
    def saved(profile_id):
        row = db.get_or_404(FieldProfile, profile_id)
        rec, ex = row.recommendation, row.recommendation.explanation
        # Turn the database rows back into a Profile and a Result, so the same page can show them
        p = Profile(stage=row.growth_stage or "", soil=row.soil_texture or "", ph=row.ph, shortages=row.known_shortages,
                    none_known=ex.get("none_known", False), symptom=row.symptom or "", name=row.field_name or "")
        r = Result(rec.status, category=rec.category or "", about=ex["about"], targets=ex["targets"], facts=ex["facts"],
                   notes=ex["notes"], problems=ex["problems"], cautions=rec.cautions)
        return render_template("result.html", p=p, r=r, sources=rec.sources, saved=row,
                               ph_text="" if p.ph is None else f"{p.ph:g}")

    # Deletes one saved field and its result
    @app.post("/history/<int:profile_id>/delete")
    def delete(profile_id):
        db.session.delete(db.get_or_404(FieldProfile, profile_id))
        db.session.commit()
        return redirect(url_for("history"))

    # Shows every rule in the ontology with its source
    @app.get("/knowledge")
    def knowledge():
        stages = [{**s, "rules": kb.stage_requirements(s["code"]), "categories": kb.categories(s["code"])} for s in kb.stages()]
        soils = [{**s, "rules": kb.soil_rules(s["code"])} for s in kb.soils()]
        return render_template("knowledge.html", stages=stages, soils=soils, symptoms=kb.symptoms(),
                               cautions=kb.all_cautions(), sources=kb.sources())

    # Shows the leaf symptoms with drawings
    @app.get("/symptoms")
    def symptoms():
        return render_template("symptoms.html", symptoms=kb.symptoms())

    # Says what the system can and cannot do
    @app.get("/about")
    def about():
        return render_template("about.html")

    # ---------- Error pages ----------

    # 404: the page does not exist
    @app.errorhandler(404)
    def missing(_):
        return render_template("error.html", title="Page not found", text="This page or saved result does not exist."), 404

    # 400: the token was missing or wrong
    @app.errorhandler(400)
    def bad(_):
        return render_template("error.html", title="Please try again", text="The form was open for too long. Go back and send it again."), 400

    return app