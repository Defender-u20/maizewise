"""Uses the website the way a visitor would, without opening a browser."""
import os
import re
import time
import pytest
from maizewise.models import FieldProfile, db
from maizewise.web import create_app


# A fixture prepares something for a test. This one makes the website with a new,
# empty database in a temporary folder, so your own saved fields are not touched.
@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/t.db"})
    yield app
    # After the test, empty the database and close it
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


# A pretend browser
@pytest.fixture
def client(app):
    return app.test_client()


# A field with good answers. The pH has a comma on purpose, because some people type it that way.
GOOD = {"name": "Home field", "stage": "planting", "soil": "sandy", "ph": "4,6", "shortage": ["P"]}


# Every page opens. 200 means the page loaded without a problem.
@pytest.mark.parametrize("page", ["/", "/profile", "/history", "/knowledge", "/symptoms", "/about"])
def test_pages_open(client, page):
    assert client.get(page).status_code == 200


# The result shows the answer, a source and the pH warning, and takes less than 3 seconds
def test_recommendation_page_shows_reason_source_and_caution(client):
    start = time.perf_counter()
    html = client.post("/recommendation", data=GOOD).get_data(as_text=True)
    assert time.perf_counter() - start < 3
    for text in ("Compound basal fertiliser", "FAO (2006)", "Entered by the user", "This soil is acidic", "pH 4.6"):
        assert text in html


# A form with missing answers says what is missing
def test_incomplete_form_explains_what_is_missing(client):
    html = client.post("/recommendation", data={"ph": "abc"}).get_data(as_text=True)
    for text in ("Growth stage is missing", "Soil texture is missing", "must be a number"):
        assert text in html


# Python reads these three as numbers, but they are not a real pH, so they must be refused
@pytest.mark.parametrize("ph", ["nan", "inf", "1e999"])
def test_strange_numbers_are_refused(client, ph):
    assert "must be a number" in client.post("/recommendation", data={**GOOD, "ph": ph}).get_data(as_text=True)


# Saves two fields, searches for one, opens it and deletes it
def test_save_search_reopen_delete(client):
    r = client.post("/save", data=GOOD, follow_redirects=True).get_data(as_text=True)
    assert "Saved to history" in r and "Compound basal fertiliser" in r
    client.post("/save", data={"name": "River plot", "stage": "vegetative"})
    # Searching for "home" finds Home field and not River plot
    assert "Home field" in client.get("/history?q=home").get_data(as_text=True)
    assert "River plot" not in client.get("/history?q=home").get_data(as_text=True)
    # %25 is the % sign. In SQL it means "anything", so it must be treated as plain text.
    assert "No saved field" in client.get("/history?q=%25").get_data(as_text=True)
    page = client.get("/history/1").get_data(as_text=True)
    assert "Entered by the user" in page and "This soil is acidic" in page
    # After deleting it, the page is gone. 404 means "not found".
    client.post("/history/1/delete")
    assert client.get("/history/1").status_code == 404


# Safety: code typed as a field name is shown as text and does not run
def test_html_in_a_field_name_is_not_run(client):
    html = client.post("/recommendation", data={**GOOD, "name": "<script>x</script>"}).get_data(as_text=True)
    assert "<script>x" not in html


# The Edit button brings back the form with the same answers
def test_edit_keeps_the_answers(client):
    html = client.post("/profile", data=GOOD).get_data(as_text=True)
    assert 'value="Home field"' in html and re.search(r'value="planting" checked', html) and 'value="4,6"' in html


# "Use this symptom" opens the form with that symptom chosen
def test_symptom_guide_fills_the_form(client):
    assert re.search(r'value="purple" selected', client.get("/profile?symptom=purple").get_data(as_text=True))


# NFR4: the table has no columns for personal details
def test_no_personal_columns(app):
    names = set(FieldProfile.__table__.columns.keys())
    assert not names & {"farmer", "phone", "email", "address", "user"}


# Safety: a form sent without the secret token is refused. 400 means "bad request".
def test_posts_need_the_page_token(tmp_path):
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path}/s.db"})
    assert app.test_client().post("/save", data=GOOD).status_code == 400