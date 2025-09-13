# Collaborative Markdown Notebook

A real-time collaborative Markdown editor built with **Streamlit**, **SQLite**, and **difflib** for conflict resolution.

---

## 🚀 Quick Start

### Installation

```bash
# Clone or download the repository
# Ensure you have Python 3.7+ installed

# (Optional) create & activate a virtual environment
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install streamlit markdown
```

### Run the application

```bash
streamlit run app.py
```

---

## Files structure

```
collaborative-notebook/
├── app.py              # Main Streamlit application
├── requirements.txt    # Python dependencies
├── README.md           # This file
└── notebooks.db        # SQLite database (created automatically)
```

---

## 🎯 Key features

### ✅ Implemented MVP features

* **📝 Notebook management** — Create and manage multiple Markdown notebooks.
* **👥 Multi-user support** — Light authentication via username input (to identify editors).
* **🔄 Real-time sync** — Auto-save every few seconds and short-polling to surface updates from other users.
* **🔀 Conflict resolution** — Visual diff viewer and merge options (difflib).
* **💾 Persistent storage** — All notebooks and edit history saved in SQLite.
* **📱 Responsive UI** — Clean, intuitive interface with live Markdown preview.

---

## 🛠 Technical implementation

* **Frontend:** Streamlit for interactive web UI and rapid prototyping.
* **Backend / storage:** SQLite for persistence (ACID-safe local DB).
* **Conflict detection:** Content hashing and timestamp comparisons to detect concurrent edits.
* **Merge interface:** `difflib.HtmlDiff` (or similar) to show differences and let users accept local/remote/merged changes.
* **Real-time updates:** Streamlit's rerun/polling approach (short-polling) to keep clients reasonably synchronized without WebSockets.

---

## Usage notes & tips

* The first time you run the app, `notebooks.db` will be created automatically in the project folder.
* Open the app in **multiple browser windows/tabs**, use the same notebook name and different usernames to test collaboration.
* Conflict resolution triggers when the server detects that the remote version changed since the last local save — you'll be offered a visual diff and options to merge.
* Keep the autosave interval short (e.g., every 2–3 seconds) for a smoother experience, but consider network/CPU tradeoffs.

---

## Stretch ideas (optional)

* Add revision history and "revert to version" capability.
* Implement a lightweight locking or optimistic concurrency scheme for fewer conflicts.
* Replace polling with WebSockets (e.g., FastAPI + WebSockets) for lower-latency sync and cursor presence indicators.
* Add user avatars, inline editor cursors, or collaborator presence indicators.

---

## License & notes

This project is intended for learning and demo purposes. If you later add third-party data or hosting, ensure you comply with licensing and privacy requirements.
