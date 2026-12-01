# Stadium Evacuation: Crowd Flow Simulator

A local Tkinter desktop simulator for exploring a single-floor crowd evacuation plan. It is an educational/planning model, not an engineering or code-compliance tool.

## Requirements

- Python 3.10 or newer
- Tkinter support in the selected Python installation

Install ReportLab for PDF report export:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.

## Run

From this directory, launch the interface with:

```bash
python app.py
```

On systems that do not provide a `python` command, use `python3 app.py` or activate the virtual environment first.

## Tests

Run the focused automated checks with:

```bash
python -m unittest discover -s tests -v
```

Saved scenarios are stored in the current user's application-data directory.
