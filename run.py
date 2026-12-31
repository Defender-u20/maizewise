# Starts the website. Run this file, then open http://127.0.0.1:5000 in a browser.
import os
from pathlib import Path
from maizewise.web import create_app

# The file that holds the address of the PostgreSQL database.
# It has the password inside, so it is kept apart from the code.
ADDRESS_FILE = Path(__file__).resolve().parent / "database_url.txt"

if __name__ == "__main__":
    # If the file is there, use PostgreSQL. If not, web.py uses the SQLite file.
    if ADDRESS_FILE.exists():
        os.environ["DATABASE_URL"] = ADDRESS_FILE.read_text(encoding="utf-8-sig").strip()
    # Say which database is in use, without showing the password
    print("Database:", "PostgreSQL" if os.environ.get("DATABASE_URL", "").startswith("postgresql") else "SQLite")
    # 127.0.0.1 means this computer only, so nobody else can open it
    create_app().run(host="127.0.0.1", port=5000)