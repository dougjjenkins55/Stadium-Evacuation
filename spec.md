# Stadium Evacuation: Crowd Flow Simulator — Product Specification

## 1. Purpose

The app is a desktop planning and teaching tool for estimating how a crowd might evacuate a single floor of a stadium or other large venue. Venue planners, safety educators, students, and event staff can draw a simplified floor plan, place a crowd, run an animated evacuation, and compare evacuation times and exit use.

The simulator is for exploring layouts and assumptions, not for certifying a real building's life safety or predicting an actual emergency.

Build the interface with Python's Tkinter, using `ttk` for standard controls and a Tkinter `Canvas` for the floor plan and animation. Provide a root-level `app.py` entry point: running `python app.py` from the project directory opens the desktop app directly, without starting a web server or requiring a browser. The implementation agent may choose and add packages needed for this specification and must document installation steps for any non-standard dependencies.

## Platform

- Desktop app for macOS, Windows, and Linux, implemented in Python 3.10 or newer with Tkinter/ttk.
- Start the app from the project directory with `python app.py`; no browser, network connection, or server is required.
- Keep runtime dependencies to the Python standard library where practical. Document any optional packages and their installation.
- Store saved scenarios in a per-user local application-data directory; do not write user data into the source tree.

## 2. Inputs

All distances are entered in metres by default; a units switch changes displayed and entered distances to feet. The simulation converts values to SI units internally.

| Input | Units and range | Default | Control |
|---|---|---|---|
| Floor width and height | m; each 5–200 m | 40 m × 25 m | Number fields; changing either resizes the editable plan |
| Plan elements | Position and dimensions in m; within the floor boundary | Sample plan with one exit and one seat-block obstacle | Canvas editor: draw horizontal/vertical wall segments, add exits on the floor perimeter, and draw rectangular obstacles (including seat blocks/rows); select and drag elements; resize obstacles from their lower-right handle; edit exit width numerically; delete with the keyboard |
| Exit clear width | m; 0.6–6 m per exit | 1.8 m | Select an exit and edit its width in a number field |
| Crowd size | people; integer 100–2,000 | 500 | Number field or slider |
| Crowd placement | Random across walkable space, or one user-drawn rectangular region | Random across walkable space | Radio buttons; “Draw region” canvas tool |
| Random seed | Integer 0–2,147,483,647 | 42 | Number field; a fixed seed makes crowd placement repeatable |
| Free walking speed | m/s; 0.3–2.0 m/s | 1.2 m/s | Number field |
| Simulation time step | s; fixed at 0.1 s | 0.1 s | Display-only advanced setting in the first release |
| Display units | m or ft | m | Units toggle |
| Saved scenario name | 1–40 characters | “Scenario 1” | Tkinter text field shown when saving; names must be unique, with an option to replace an existing scenario |

Walls and obstacles are impassable; exits are openings on the floor perimeter. Crowd placement excludes walls, obstacles, and exit openings. The editor must reject exits that do not connect to walkable interior space and warn when an obstacle or wall leaves any person without a route to an exit. If a placement region contains insufficient walkable area for the selected crowd, the app explains the problem and asks the user to enlarge the region or reduce the crowd.

## 3. Calculations

### Space, routing, and movement

- Represent the floor as a walkability grid with 0.25 m cells. Mark walls, obstacles, and cells outside the floor as blocked; represent each exit by its clear-width opening and adjacent interior cells. Use the same geometry for crowd placement, routing, and animation.
- Place people uniformly at random without overlap in walkable cells of the floor or selected rectangle; use the seed to make positions reproducible. For each person, calculate shortest walkable paths to all reachable exits using 8-direction grid pathfinding, with diagonal moves allowed only when both adjacent orthogonal cells are walkable. Assign the person to the exit with the shortest path; break equal-distance ties by the fewest people already assigned to that exit, then by stable exit identifier. The assignment remains fixed for the run, so people do not switch to a farther exit as queues change. Before the run, report any person with no reachable exit and prevent the simulation from starting.
- Move people along their assigned paths in 0.1 s simulation steps. Let `v0` be the entered free walking speed in m/s. Let `rho` be the number of other people within 1 m divided by the area of a 1 m radius circle, `pi × (1 m)^2`, giving local density in people/m^2. The target speed is `v = v0 × max(0.1, 1 - rho/5)`, in m/s. Each person occupies one grid cell at a time; people cannot occupy the same cell or enter blocked cells. If the next position is occupied, they wait. This creates queues and slows movement near crowded areas.
- A person is evacuated when they cross the exit opening. People waiting for the same exit are served first-in, first-out.

### Exit capacity

- Use the SFPE Handbook of Fire Protection Engineering rule of thumb of 24 people per minute per foot of clear door width as the maximum flow capacity. This is a maximum, not a guaranteed real-world rate.
- For exit `i`, let `wi` be its clear width in metres. Convert width to feet with `wi_ft = wi / 0.3048`. Its capacity is `Ci = 24 × wi_ft` people/minute, or `Ci = (24 × wi_ft)/60` people/second.
- Let `Ci_s = Ci/60` be the exit capacity in people/second. The service interval is `1/Ci_s` seconds. When a queue forms at an empty exit, its first person exits after one full service interval; each later person exits one interval after the previous person. Reset the schedule when the queue empties so unused capacity is not banked. The model advances in 0.1 s steps and records crossings at their scheduled service times; this prevents the exit from exceeding its stated capacity.

### Evacuation metrics

- Record simulation time `t` in seconds from the start. Let `N` be the initial crowd and `E(t)` the cumulative number evacuated by time `t`.
- Evacuation time is the first time at which `E(t) = N`.
- The 50% and 90% times are the first times at which `E(t) >= ceil(0.50 × N)` and `E(t) >= ceil(0.90 × N)`, respectively. Record times at the simulation-step resolution of 0.1 s.
- Also calculate an idealized door-only lower bound: `Tdoor = N / sum(Ci)`, in minutes, where the sum is the combined maximum capacity of all configured exits. This assumes every person can use any exit and no time is spent walking to one; show it as a theoretical comparison, not a prediction. With the no-pre-earned-service rule, simulated completion cannot beat this capacity bound.

## 4. Outputs

- An animated floor plan showing walls, exits, obstacles, people, each person's assigned exit, and queues. Use distinct colours or shapes for moving people and people waiting at exits; show a legend.
- Live elapsed time and number/percentage of people remaining and evacuated.
- At completion, total evacuation time in minutes and seconds, 50% evacuation time, and 90% evacuation time.
- A plot of people remaining versus elapsed time, with time in seconds or minutes on the horizontal axis and people in the crowd on the vertical axis. Mark the 50% and 90% points and the completion time.
- A per-exit summary table with clear width (m and ft), estimated maximum flow (people/min), number evacuated, and average observed flow (people/min).
- Define average observed flow per exit as the number of people using that exit divided by the elapsed time between its first and last person exiting; show “—” if fewer than two people use the exit, since the interval would be zero or undefined.
- The idealized door-only lower-bound time, displayed separately and labelled as a capacity calculation rather than a prediction.
- Controls to pause, resume, restart with the same crowd placement, and create a new placement using the selected seed.
- Clear validation messages for invalid plans, such as a crowd with no reachable exit.

## 5. Features

- **Save and compare scenarios:** Save a named scenario on the local computer, including its floor plan, crowd settings, random seed, starting positions, and completed results. Let users load a saved scenario to restore its plan and settings, rename or delete saved scenarios, and select two completed scenarios to compare evacuation times, 50%/90% times, and exit usage side by side. Show each scenario's settings and clearly flag differences in crowd size, walking speed, or exit layout. No account or cloud sync is required; report storage errors without discarding the current unsaved work.
- **Export a run report:** Download a self-contained PDF report for a completed run with the floor-plan diagram, simulation settings, evacuation metrics, people-remaining plot, per-exit summary, and generation date. Include the capacity-benchmark caveat so exported results are not mistaken for a code-compliance assessment. If export fails, show an actionable error and preserve the run in the app.

## 6. Look and feel

Running `python app.py` from the project directory opens the app in a resizable desktop window. The initial view shows a sample rectangular venue plan with one exit, a small seat-block obstacle, and a 500-person crowd. A brief hint explains that users can edit the plan and press **Run evacuation**. If required optional packages or Tk support are unavailable, show a clear startup error with the documented setup instructions.

Use Tkinter `ttk` controls in a two-column layout: the large plan editor and animation on the left, and a control/results panel on the right. Draw and animate the plan on a Tkinter `Canvas`. Keep **Run**, **Pause**, and **Reset** visible. Provide visible **Save scenario**, **Compare**, and **Export PDF** actions; disable comparison until at least two completed scenarios are saved and report export until a run completes. The results panel changes from live counts to final metrics and the plot when the run completes. Resize the window gracefully, keep controls usable at smaller desktop sizes, and provide keyboard-accessible alternatives to canvas drawing actions.

Support canvas pan and zoom, and provide numeric fields for precise geometry edits. Do not rely on colour alone to distinguish people or plan elements.

## 7. Validation

### Door-capacity benchmark

**Exact inputs:** 500 people; one unobstructed 40 m × 25 m room; one exit centered on a room boundary with clear width 6 ft (1.8288 m); free walking speed 1.2 m/s; random placement across the walkable room using seed 42. The door-only hand calculation isolates the bottleneck and excludes walking time.

**Expected values:**

- Exit capacity: `24 × 6 = 144 people/minute`.
- Ideal door-only time: `500 / 144 = 3.4722 minutes`, or approximately **3 minutes 28 seconds**.
- The displayed door-only lower bound should be 3.4722 minutes (allowing display rounding to 3 decimal places). The simulated completion time must be greater than this bound because people begin away from the door and must walk to it. For this room and speed, the result should remain within 5 minutes total; the app's run report must show both the simulated time and the 3.4722-minute door-only reference so the added approach time is apparent. The per-exit flow must not exceed 144 people/minute while the queue is continuously served.

**Source:** The 24 people/minute/foot maximum door-flow figure is the commonly used value identified in the project brief as coming from the *SFPE Handbook of Fire Protection Engineering*. The arithmetic above is `people ÷ (people/minute)`. The app must label this as a rule-of-thumb benchmark, not a guaranteed flow rate or building-code determination.

### Capacity proportionality

For one exit, doubling clear width from 6 ft to 12 ft must double the theoretical capacity from 144 to 288 people/minute and halve the 500-person door-only time from 3.4722 to 1.7361 minutes. These expected values are hand calculations from the same SFPE rule above.

### Default-width display check

With the app's default 1.8 m exit and a 500-person crowd, the displayed capacity should be `24 × (1.8 / 0.3048) = 141.7323 people/minute`; the door-only time should be `500 / 141.7323 = 3.5278 minutes`. These values were calculated by hand. This case is also checked in the running app's results panel.

### Repeatability and basic behavior

With an unchanged plan, crowd size, and random seed, restarting the simulation must reproduce the same starting positions and evacuation metrics. Adding an obstacle must not create a route through that obstacle; widening an exit must not reduce its calculated maximum capacity. A person with no reachable exit must be reported before a run starts. These checks verify the stated routing, seed, validation, and capacity rules.

## Validation results

Record the app's actual result after running the checks; do not fill in expected values as if they were measured results.

| Case | Expected | Actual | Result |
|---|---|---|---|
| Default 1.8 m exit display (hand calculation; checked in the app results panel) | 141.7323 people/min; door-only 3.5278 min | 141.7 people/min; 3.528 min shown in the app | Pass (manual app check) |
| 6 ft door capacity (SFPE rule cited above) | 144.0 people/min | 144.0000 people/min | Pass (automated test) |
| 500 people through 6 ft door, door-only (hand calculation) | 3.4722 min (208.33 s) | 3.4722 min (208.33 s) | Pass (automated test) |
| Double width to 12 ft (proportionality property) | 288.0 people/min; 1.7361 min | Capacity doubled to 288.0 people/min and door-only time halved to 1.7361 min | Pass (automated test) |
| 500-person room simulation (seed 42) | Completion > 3.4722 min and <= 5 min; flow <= 144 people/min | Completion 3.5767 min (214.6 s); 50% 104.8 s; 90% 188.1 s; average flow 140.19 people/min; fastest service interval 0.416667 s (144 people/min) | Pass (automated test and measured run) |
| Fixed-seed repeatability and inaccessible-area guard | Same positions and times on repeat; reject a disconnected walkable area | Both runs had identical positions, histories, and completion time; disconnected area raised a validation error | Pass (automated tests) |

## 8. Out of scope

- Regulatory code compliance, engineering sign-off, or certification of a real evacuation plan.
- Predicting individual human behaviour, panic, smoke/toxic-gas effects, fire growth, visibility, mobility limitations, staff instructions, or counterflow.
- Multi-floor buildings, stairs, elevators, ramps with different speeds, doors that open/close during a run, and changing hazards.
- Calibrated predictions for a specific venue without measured geometry, population behaviour, and validated site-specific data.
- Importing building/CAD/BIM files, live occupancy feeds, or venue maps from external services.
- Cloud accounts, cross-device synchronization, or shared scenario libraries.
- A web or mobile interface; the first release is a local Tkinter desktop app.
- Optimizing exit placement automatically. Users may compare layouts manually; automated optimization may be considered later.