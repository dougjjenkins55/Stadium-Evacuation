# Implementation Prompt: Stadium Evacuation

Build the Stadium Evacuation: Crowd Flow Simulator described in [`spec.md`](./spec.md).

## Required implementation

- Implement a local desktop app in Python using Tkinter (`ttk` widgets and a Tkinter `Canvas`).
- Provide a root-level `app.py` entry point. Running `python app.py` from the project directory must open the app directly, without a browser or web server.
- Let the implementation agent choose and add appropriate packages. Document all non-standard dependencies and how to install them.
- Follow the spec for floor-plan editing, crowd placement, evacuation animation and queueing, evacuation metrics and plot, scenario save/load/compare, PDF report export, validation, and desktop layout.
- Use the exact door-capacity rule and benchmark in the spec. Clearly label it as a theoretical rule-of-thumb comparison, not a safety certification.
- Make seeded crowd placement and restarting deterministic. Validate the plan and report actionable errors rather than silently proceeding.
- Keep the implementation focused on the specified first release; do not add web/mobile interfaces, cloud services, multi-floor simulation, or automated exit optimization.

## Completion checks

- Verify the app can be launched with `python app.py`.
- Verify the 500-person, 6 ft door capacity calculation is 144 people/minute and the door-only time is 3.4722 minutes (about 3 minutes 28 seconds).
- Verify a simulated run includes travel time, does not exceed the door's stated capacity, and reports total, 50%, and 90% evacuation times plus people remaining over time.
- Verify the saved-scenario and report-export actions provide clear feedback on success and failure.
- Run the available focused checks and report what was verified and any remaining limitations.
