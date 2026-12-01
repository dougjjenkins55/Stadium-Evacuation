# Stadium Evacuation: Crowd Flow Simulator

A local Tkinter desktop simulator for exploring a single-floor crowd evacuation plan. It is an educational/planning model, not an engineering or code-compliance tool.

## Requirements

- Python 3.10 or newer
- Tkinter support in the selected Python installation

The app is designed to use the Python standard library only; no `pip` packages are required.

## Run

From this directory, launch the interface with:

```bash
python app.py
```

## Tests

Run the focused automated checks with:

```bash
python -m unittest discover -s tests -v
```

Saved scenarios are stored in the current user's application-data directory.
