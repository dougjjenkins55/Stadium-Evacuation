# Stadium Evacuation: Crowd Flow Simulator — Product Specification

## 1. Purpose

The app is a browser-based planning and teaching tool for estimating how a crowd might evacuate a single floor of a stadium or other large venue. Venue planners, safety educators, students, and event staff can draw a simplified floor plan, place a crowd, run an animated evacuation, and compare evacuation times and exit use.

The simulator is for exploring layouts and assumptions, not for certifying a real building's life safety or predicting an actual emergency.

The implementation agent may choose and add any packages needed to deliver this specification, following the project's existing setup where practical.

## 2. Inputs

All distances are entered in metres by default; a units switch changes displayed and entered distances to feet. The simulation converts values to SI units internally.

| Input | Units and range | Default | Control |
|---|---|---|---|
| Floor width and height | m; each 5–200 m | 40 m × 25 m | Number fields; changing either resizes the editable plan |
| Plan elements | Position and dimensions in m; within the floor boundary | Sample plan with one exit and one seat-block obstacle | Canvas editor: draw wall segments, place/remove exits, and draw rectangular obstacles (including seat blocks/rows); select, drag, and resize elements |
| Exit clear width | m; 0.6–6 m per exit | 1.8 m | Select an exit and edit its width in a number field |
| Crowd size | people; integer 100–2,000 | 500 | Number field or slider |
| Crowd placement | Random across walkable space, or user-drawn region(s) | Random across walkable space | Radio buttons; “Draw region” canvas tool for region placement |
| Random seed | Integer 0–2,147,483,647 | 42 | Number field; a fixed seed makes crowd placement repeatable |
| Free walking speed | m/s; 0.3–2.0 m/s | 1.2 m/s | Number field |
| Simulation time step | s; fixed at 0.1 s | 0.1 s | Display-only advanced setting in the first release |
| Display units | m or ft | m | Units toggle |

Walls and obstacles are impassable; exits are openings in the room boundary or in a wall. Crowd placement excludes walls, obstacles, and exit openings. If a placement region contains insufficient walkable area for the selected crowd, the app explains the problem and asks the user to enlarge the region or reduce the crowd.

## 3. Calculations

### Space, routing, and movement

- Represent the floor as a walkability grid with 0.25 m cells. Mark walls, obstacles, and cells outside the floor as blocked; mark exit openings as exit cells.
- For each person, calculate a shortest walkable route to each exit using grid pathfinding. Assign the person to the exit with the shortest route. Break equal-distance ties by choosing the exit with the shorter current queue, then by exit identifier. Recalculate an assignment if its route becomes blocked or its exit is unavailable.
- Move people along their routes in 0.1 s simulation steps. Let `v0` be the entered free walking speed in m/s and `rho` be the number of people per square metre within 1 m of a person. The target speed is `v = v0 × max(0.1, 1 - rho/5)`, in m/s. People cannot pass through blocked cells or one another; when there is no space to advance, they wait and form a queue.
- A person is evacuated when they cross an exit. People waiting for the same exit are served first-in, first-out.

### Exit capacity

- Use the SFPE Handbook of Fire Protection Engineering rule of thumb of 24 people per minute per foot of clear door width as the maximum flow capacity. This is a maximum, not a guaranteed real-world rate.
- For exit `i`, let `wi` be its clear width in metres. Convert width to feet with `wi_ft = wi / 0.3048`. Its capacity is `Ci = 24 × wi_ft` people/minute, or `Ci = (24 × wi_ft)/60` people/second.
- Maintain a fractional service credit per exit. Add `Ci × dt` credit each simulation step, where `dt = 0.1 s`; when credit is at least one, allow the next queued person to exit and subtract one credit. Credit is capped at one person so an empty exit does not build up advance service. Door capacity therefore limits the flow even when the approach is crowded with people.

### Evacuation metrics

- Record simulation time `t` in seconds from the start. Let `N` be the initial crowd and `E(t)` the cumulative number evacuated by time `t`.
- Evacuation time is the first time at which `E(t) = N`.
- The 50% and 90% times are the first times at which `E(t) >= ceil(0.50 × N)` and `E(t) >= ceil(0.90 × N)`, respectively.
- Also calculate an idealized door-only lower bound for each exit: `N / sum(Ci)`, in minutes, for the current total clear exit capacity. This bound assumes all exits can be used simultaneously and no time is spent walking to them; the simulation time should not be less than the applicable door-capacity bound.

## 4. Outputs

- An animated floor plan showing walls, exits, obstacles, people, each person's assigned exit, and queues. Use distinct colours or shapes for moving people and people waiting at exits; show a legend.
- Live elapsed time and number/percentage of people remaining and evacuated.
- At completion, total evacuation time in minutes and seconds, 50% evacuation time, and 90% evacuation time.
- A plot of people remaining versus elapsed time, with time in seconds or minutes on the horizontal axis and people in the crowd on the vertical axis. Mark the 50% and 90% points and the completion time.
- A per-exit summary table with clear width (m and ft), estimated maximum flow (people/min), number evacuated, and average observed flow (people/min).
- Define average observed flow per exit as the number of people using that exit divided by the elapsed time between its first and last person exiting; show “—” if no one uses the exit.
- The idealized door-only lower-bound time, displayed separately and labelled as a capacity calculation rather than a prediction.
- Controls to pause, resume, restart with the same crowd placement, and create a new placement using the selected seed.
- Clear validation messages for invalid plans, such as a crowd with no reachable exit.

## 5. Features

- **Save and compare scenarios:** Save a named scenario in the browser, including its floor plan, crowd settings, random seed, and completed results. Allow users to select two saved scenarios and compare their evacuation times, 50%/90% times, and exit usage side by side. Clearly indicate when compared runs use different crowd sizes or movement settings.
- **Export a run report:** Download a self-contained PDF report with the floor-plan diagram, simulation settings, evacuation metrics, people-remaining plot, and per-exit summary. Include the capacity-benchmark caveat so exported results are not mistaken for a code-compliance assessment.

## 6. Look and feel

The initial view opens to a sample rectangular venue plan with one exit, a small seat-block obstacle, and a 500-person crowd. A brief hint explains that users can edit the plan and press **Run evacuation**.

On desktop, use a two-column layout: the large plan editor and animation on the left, and a control/results panel on the right. Keep **Run**, **Pause**, and **Reset** visible. The results panel changes from live counts to final metrics and the plot when the run completes.

On phones, stack controls and results below the plan, allow the plan to pan and zoom, and make drawing tools selectable from a compact toolbar. Use touch-friendly controls and provide numeric fields as an alternative to precise touch drawing. Keep the plot horizontally scrollable if needed, and do not rely on colour alone to distinguish states.

## 7. Validation

### Door-capacity benchmark

**Exact inputs:** 500 people; one exit; clear door width 6 ft (1.8288 m); use the handbook maximum flow of 24 people/minute/ft. The benchmark calculation isolates the door bottleneck and does not include walking time.

**Expected values:**

- Exit capacity: `24 × 6 = 144 people/minute`.
- Ideal door-only time: `500 / 144 = 3.4722 minutes`, or approximately **3 minutes 28 seconds**.
- The displayed door-only lower bound should be 3.4722 minutes (allowing display rounding to 3 decimal places). A complete simulated evacuation with people placed away from the door must take longer than this lower bound because the simulation includes approach travel and queuing. The animated result should be reasonably close for a simple, unobstructed room; it is not expected to equal the capacity-only calculation.

**Source:** The 24 people/minute/foot maximum door-flow figure is the commonly used value identified in the project brief as coming from the *SFPE Handbook of Fire Protection Engineering*. The arithmetic above is `people ÷ (people/minute)`. The app must label this as a rule-of-thumb benchmark, not a guaranteed flow rate or building-code determination.

### Repeatability and basic behavior

With an unchanged plan, crowd size, and random seed, restarting the simulation must reproduce the same starting positions and evacuation metrics. Adding an obstacle must not create a route through that obstacle; widening an exit must not reduce its calculated maximum capacity. These checks verify the stated routing, seed, and capacity rules.

## 8. Out of scope

- Regulatory code compliance, engineering sign-off, or certification of a real evacuation plan.
- Predicting individual human behaviour, panic, smoke/toxic-gas effects, fire growth, visibility, mobility limitations, staff instructions, or counterflow.
- Multi-floor buildings, stairs, elevators, ramps with different speeds, doors that open/close during a run, and changing hazards.
- Calibrated predictions for a specific venue without measured geometry, population behaviour, and validated site-specific data.
- Importing building/CAD/BIM files, live occupancy feeds, or venue maps from external services.
- Optimizing exit placement automatically. Users may compare layouts manually; automated optimization may be considered later.