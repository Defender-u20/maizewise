# MaizeWise

An ontology-based fertiliser recommendation system for smallholder maize in Zimbabwe.
Final-year project, NUST Department of Computer Science, by Runyararo Mtazu.

It gives a type of fertiliser, the reasons and the sources. It does not give amounts.

## Run it on Windows

You need Python 3.12. Open a terminal in this folder and type:

```
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

Then open http://127.0.0.1:5000 in a browser. Press Ctrl+C in the terminal to stop.

## Database

Without any setup, results are saved in an SQLite file. To use PostgreSQL:

1. Make a database called `maizewise` in pgAdmin.
2. Make a file called `database_url.txt` beside `run.py` with this line in it:

```
postgresql+psycopg://postgres:YOURPASSWORD@localhost:5432/maizewise
```

Git ignores this file, so the password is not shared.

## Run the tests

```
.\.venv\Scripts\python -m pytest -v
```

## Files

| File | What it does |
| --- | --- |
| `ontology/maizewise.ttl` | The farming rules, each with its source |
| `maizewise/knowledge.py` | Reads the ontology with SPARQL |
| `maizewise/engine.py` | Checks the answers and chooses the fertiliser type |
| `maizewise/models.py` | The two database tables |
| `maizewise/web.py` | The web pages |
| `maizewise/templates`, `maizewise/static` | How the pages look |
| `data` | The 30 test fields |
| `tests` | The automatic tests |
