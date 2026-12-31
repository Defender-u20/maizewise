"""The two tables from Figure 3.2. No names or contact details are stored (NFR4)."""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

# db is our link to the database. The web app connects it when it starts.
db = SQLAlchemy()


# Table 1: what the user entered about a field. Each db.Column is one column in the table.
class FieldProfile(db.Model):
    __tablename__ = "field_profile"
    id = db.Column(db.Integer, primary_key=True)        # a different number for each field
    field_name = db.Column(db.String(60))               # for example "Bottom field"
    crop = db.Column(db.String(30), nullable=False, default="maize")
    growth_stage = db.Column(db.String(30))
    soil_texture = db.Column(db.String(30))
    ph = db.Column(db.Float)                            # empty if the user does not know it
    known_shortages = db.Column(db.JSON, nullable=False, default=list)   # a list, such as ["P"]
    symptom = db.Column(db.String(30))
    created = db.Column(db.DateTime, nullable=False, default=datetime.now)   # date and time saved
    # Links the field to its one result. If the field is deleted, the result is deleted too.
    recommendation = db.relationship("Recommendation", back_populates="profile", uselist=False,
                                     cascade="all, delete-orphan")


# Table 2: what the system answered for that field
class Recommendation(db.Model):
    __tablename__ = "recommendation"
    id = db.Column(db.Integer, primary_key=True)
    # Says which field this result belongs to. unique=True means one result for each field.
    profile_id = db.Column(db.Integer, db.ForeignKey("field_profile.id"), nullable=False, unique=True)
    status = db.Column(db.String(20), nullable=False)   # "recommended" or "insufficient"
    category = db.Column(db.String(60))                 # the fertiliser type, empty if none was given
    explanation = db.Column(db.JSON, nullable=False, default=dict)   # facts, notes, problems, targets
    cautions = db.Column(db.JSON, nullable=False, default=list)      # warnings, such as low pH
    sources = db.Column(db.JSON, nullable=False, default=list)       # the published sources used
    created = db.Column(db.DateTime, nullable=False, default=datetime.now)
    # The same link, seen from the result back to the field
    profile = db.relationship("FieldProfile", back_populates="recommendation")
    