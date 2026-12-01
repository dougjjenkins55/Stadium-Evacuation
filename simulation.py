"""Grid-based, seeded crowd evacuation model for the Tkinter application."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import heapq
import math
import random
from typing import Any


CELL_M = 0.25
DT_S = 0.1
FLOW_PER_FOOT_PER_MIN = 24.0
M_PER_FOOT = 0.3048
SQRT_2 = math.sqrt(2.0)


@dataclass
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    def normalized(self) -> "Rect":
        return Rect(min(self.x0, self.x1), min(self.y0, self.y1),
                    max(self.x0, self.x1), max(self.y0, self.y1))


@dataclass
class Wall:
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class Exit:
    identifier: str
    side: str
    position_m: float
    width_m: float


@dataclass
class FloorPlan:
    width_m: float = 40.0
    height_m: float = 25.0
    obstacles: list[Rect] = field(default_factory=list)
    walls: list[Wall] = field(default_factory=list)
    exits: list[Exit] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "width_m": self.width_m,
            "height_m": self.height_m,
            "obstacles": [asdict(item) for item in self.obstacles],
            "walls": [asdict(item) for item in self.walls],
            "exits": [asdict(item) for item in self.exits],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FloorPlan":
        return cls(
            width_m=float(data["width_m"]),
            height_m=float(data["height_m"]),
            obstacles=[Rect(**item) for item in data.get("obstacles", [])],
            walls=[Wall(**item) for item in data.get("walls", [])],
            exits=[Exit(**item) for item in data.get("exits", [])],
        )


@dataclass
class Person:
    identifier: int
    cell: int
    exit_index: int
    progress_m: float = 0.0
    queued_at_s: float | None = None


def exit_capacity_people_per_min(width_m: float) -> float:
    """SFPE rule-of-thumb flow for one clear exit width."""
    if not math.isfinite(width_m) or width_m <= 0:
        raise ValueError("Exit width must be a positive finite distance.")
    return FLOW_PER_FOOT_PER_MIN * (width_m / M_PER_FOOT)


def door_only_time_minutes(people: int, exits: list[Exit]) -> float:
    """Idealized flow-only time; assumes every person can use every exit."""
    if people <= 0:
        raise ValueError("Crowd size must be a positive integer.")
    if not exits:
        raise ValueError("Add at least one exit before calculating evacuation time.")
    total_capacity = sum(exit_capacity_people_per_min(item.width_m) for item in exits)
    return people / total_capacity


class Simulation:
    """One deterministic run on a 0.25 m grid."""

    def __init__(
        self,
        plan: FloorPlan,
        people_count: int,
        seed: int,
        walking_speed_m_s: float,
        region: Rect | None = None,
    ) -> None:
        if not 100 <= people_count <= 2000:
            raise ValueError("Crowd size must be between 100 and 2,000 people.")
        if not math.isfinite(walking_speed_m_s) or not 0.3 <= walking_speed_m_s <= 2.0:
            raise ValueError("Walking speed must be between 0.3 and 2.0 m/s.")
        if not 5 <= plan.width_m <= 200 or not 5 <= plan.height_m <= 200:
            raise ValueError("Floor width and height must each be between 5 and 200 m.")
        if not plan.exits:
            raise ValueError("Add at least one reachable exit before starting.")

        self.plan = plan
        self.people_count = people_count
        self.seed = seed
        self.walking_speed_m_s = walking_speed_m_s
        self.columns = max(1, round(plan.width_m / CELL_M))
        self.rows = max(1, round(plan.height_m / CELL_M))
        self.cell_count = self.columns * self.rows
        self.time_s = 0.0
        self.completed = False
        self.people_out = 0
        self.people: list[Person] = []
        self.history: list[tuple[float, int]] = [(0.0, people_count)]
        self.exit_counts = [0 for _ in plan.exits]
        self.exit_first_time: list[float | None] = [None for _ in plan.exits]
        self.exit_last_time: list[float | None] = [None for _ in plan.exits]
        self.exit_ready_at: list[float | None] = [None for _ in plan.exits]
        self.exit_times: list[list[float]] = [[] for _ in plan.exits]

        self.blocked = self._build_blocked_cells()
        self.exit_cells = [self._door_cells(item) for item in plan.exits]
        for index, cells in enumerate(self.exit_cells):
            if not cells:
                raise ValueError(f"Exit {plan.exits[index].identifier} has no walkable opening.")
            if any(cell in self.blocked for cell in cells):
                raise ValueError(
                    f"Exit {plan.exits[index].identifier} is blocked by a wall or obstacle."
                )
        self.distances = [self._distance_field(cells) for cells in self.exit_cells]
        unreachable = [
            cell for cell in range(self.cell_count)
            if cell not in self.blocked
            and not any(math.isfinite(field[cell]) for field in self.distances)
        ]
        if unreachable:
            raise ValueError(
                "Some walkable floor area has no route to an exit. Adjust the walls or obstacles."
            )
        self._place_people(region)

    def _index(self, x: int, y: int) -> int:
        return y * self.columns + x

    def _xy(self, cell: int) -> tuple[int, int]:
        return cell % self.columns, cell // self.columns

    def _center(self, cell: int) -> tuple[float, float]:
        x, y = self._xy(cell)
        return (x + 0.5) * CELL_M, (y + 0.5) * CELL_M

    def _build_blocked_cells(self) -> set[int]:
        blocked: set[int] = set()
        for obstacle in self.plan.obstacles:
            rect = obstacle.normalized()
            x0 = max(0, math.floor(rect.x0 / CELL_M))
            y0 = max(0, math.floor(rect.y0 / CELL_M))
            x1 = min(self.columns, math.ceil(rect.x1 / CELL_M))
            y1 = min(self.rows, math.ceil(rect.y1 / CELL_M))
            for y in range(y0, y1):
                for x in range(x0, x1):
                    blocked.add(self._index(x, y))

        for wall in self.plan.walls:
            dx = wall.x1 - wall.x0
            dy = wall.y1 - wall.y0
            length_sq = dx * dx + dy * dy
            for y in range(self.rows):
                cy = (y + 0.5) * CELL_M
                for x in range(self.columns):
                    cx = (x + 0.5) * CELL_M
                    if length_sq == 0:
                        distance_sq = (cx - wall.x0) ** 2 + (cy - wall.y0) ** 2
                    else:
                        along = max(
                            0.0,
                            min(1.0, ((cx - wall.x0) * dx + (cy - wall.y0) * dy) / length_sq),
                        )
                        px = wall.x0 + along * dx
                        py = wall.y0 + along * dy
                        distance_sq = (cx - px) ** 2 + (cy - py) ** 2
                    if distance_sq <= (CELL_M * 0.55) ** 2:
                        blocked.add(self._index(x, y))
        return blocked

    def _door_cells(self, exit_item: Exit) -> list[int]:
        side = exit_item.side.lower()
        length = self.plan.width_m if side in ("north", "south") else self.plan.height_m
        if side not in ("north", "south", "east", "west"):
            raise ValueError(f"Exit side must be north, south, east, or west: {exit_item.side}")
        if exit_item.width_m <= 0 or exit_item.width_m > length:
            raise ValueError(f"Exit {exit_item.identifier} has an invalid clear width.")
        count = max(1, round(exit_item.width_m / CELL_M))
        center = min(max(exit_item.position_m, 0.0), length)
        center_cell = min(int(center / CELL_M), (self.columns if side in ("north", "south") else self.rows) - 1)
        start = center_cell - count // 2
        max_index = (self.columns if side in ("north", "south") else self.rows) - count
        start = min(max(start, 0), max(0, max_index))
        cells: list[int] = []
        for offset in range(count):
            tangential = start + offset
            if side == "north":
                cells.append(self._index(tangential, 0))
            elif side == "south":
                cells.append(self._index(tangential, self.rows - 1))
            elif side == "west":
                cells.append(self._index(0, tangential))
            else:
                cells.append(self._index(self.columns - 1, tangential))
        return cells

    def _neighbors(self, cell: int):
        x, y = self._xy(cell)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if not (0 <= nx < self.columns and 0 <= ny < self.rows):
                    continue
                neighbor = self._index(nx, ny)
                if neighbor in self.blocked:
                    continue
                if dx and dy:
                    if self._index(x + dx, y) in self.blocked or self._index(x, y + dy) in self.blocked:
                        continue
                    cost = CELL_M * SQRT_2
                else:
                    cost = CELL_M
                yield neighbor, cost

    def _distance_field(self, sources: list[int]) -> list[float]:
        distances = [math.inf] * self.cell_count
        heap: list[tuple[float, int]] = []
        for cell in sources:
            distances[cell] = 0.0
            heapq.heappush(heap, (0.0, cell))
        while heap:
            distance, cell = heapq.heappop(heap)
            if distance != distances[cell]:
                continue
            for neighbor, cost in self._neighbors(cell):
                new_distance = distance + cost
                if new_distance < distances[neighbor]:
                    distances[neighbor] = new_distance
                    heapq.heappush(heap, (new_distance, neighbor))
        return distances

    def _place_people(self, region: Rect | None) -> None:
        if region is None:
            allowed = [
                cell
                for cell in range(self.cell_count)
                if cell not in self.blocked
            ]
        else:
            rect = region.normalized()
            allowed = []
            for cell in range(self.cell_count):
                if cell in self.blocked:
                    continue
                x, y = self._center(cell)
                if rect.x0 <= x <= rect.x1 and rect.y0 <= y <= rect.y1:
                    allowed.append(cell)
        if len(allowed) < self.people_count:
            raise ValueError(
                f"The selected walkable area fits {len(allowed)} people, but "
                f"{self.people_count} were requested. Enlarge the region or reduce the crowd."
            )

        rng = random.Random(self.seed)
        starts = rng.sample(allowed, self.people_count)
        assigned_counts = [0] * len(self.plan.exits)
        for person_id, cell in enumerate(starts):
            reachable = [
                (self.distances[index][cell], assigned_counts[index], index)
                for index in range(len(self.plan.exits))
                if math.isfinite(self.distances[index][cell])
            ]
            if not reachable:
                raise ValueError(
                    f"Person {person_id + 1} has no reachable exit. Adjust the walls or obstacles."
                )
            _, _, exit_index = min(reachable)
            assigned_counts[exit_index] += 1
            self.people.append(Person(person_id, cell, exit_index))

    def exit_capacity(self, exit_index: int) -> float:
        return exit_capacity_people_per_min(self.plan.exits[exit_index].width_m)

    @property
    def door_only_time_minutes(self) -> float:
        return door_only_time_minutes(self.people_count, self.plan.exits)

    def _local_density(self, cell: int, bins: dict[tuple[int, int], list[int]]) -> float:
        x, y = self._xy(cell)
        bx, by = x // 4, y // 4
        nearby = 0
        for bin_y in range(max(0, by - 1), min((self.rows + 3) // 4, by + 2)):
            for bin_x in range(max(0, bx - 1), min((self.columns + 3) // 4, bx + 2)):
                for other in bins.get((bin_x, bin_y), ()):
                    if other == cell:
                        continue
                    ox, oy = self._xy(other)
                    if (ox - x) ** 2 + (oy - y) ** 2 <= 16:
                        nearby += 1
        return nearby / math.pi

    def _service_doors(self) -> None:
        queues: list[list[Person]] = [[] for _ in self.plan.exits]
        for person in self.people:
            if person.queued_at_s is None and self.distances[person.exit_index][person.cell] == 0.0:
                person.queued_at_s = self.time_s
            if person.queued_at_s is not None:
                queues[person.exit_index].append(person)

        removed: set[int] = set()
        for exit_index, queue in enumerate(queues):
            if not queue:
                self.exit_ready_at[exit_index] = None
                continue
            queue.sort(key=lambda person: (person.queued_at_s or 0.0, person.identifier))
            rate = self.exit_capacity(exit_index) / 60.0
            interval = 1.0 / rate
            if self.exit_ready_at[exit_index] is None:
                self.exit_ready_at[exit_index] = queue[0].queued_at_s + interval
            while queue and self.time_s + 1e-9 >= self.exit_ready_at[exit_index]:
                person = queue.pop(0)
                removed.add(person.identifier)
                self.exit_counts[exit_index] += 1
                service_time = self.exit_ready_at[exit_index]
                self.exit_times[exit_index].append(service_time)
                if self.exit_first_time[exit_index] is None:
                    self.exit_first_time[exit_index] = service_time
                self.exit_last_time[exit_index] = service_time
                self.exit_ready_at[exit_index] += interval
            if not queue:
                self.exit_ready_at[exit_index] = None

        if removed:
            self.people = [person for person in self.people if person.identifier not in removed]
            self.people_out += len(removed)

    def step(self) -> bool:
        """Advance one 0.1-second interval; return True when evacuation is complete."""
        if self.completed:
            return True
        self.time_s = round(self.time_s + DT_S, 10)

        occupied = {person.cell for person in self.people}
        bins: dict[tuple[int, int], list[int]] = {}
        for cell in occupied:
            x, y = self._xy(cell)
            bins.setdefault((x // 4, y // 4), []).append(cell)

        ordered = sorted(
            self.people,
            key=lambda person: (
                self.distances[person.exit_index][person.cell],
                person.identifier,
            ),
        )
        for person in ordered:
            distance = self.distances[person.exit_index][person.cell]
            if distance == 0.0 or person.queued_at_s is not None:
                continue
            person.progress_m += self.walking_speed_m_s * DT_S * max(
                0.1, 1.0 - self._local_density(person.cell, bins) / 5.0
            )
            choices = [
                (self.distances[person.exit_index][neighbor], cost, neighbor)
                for neighbor, cost in self._neighbors(person.cell)
                if self.distances[person.exit_index][neighbor] < distance
            ]
            if not choices:
                continue
            next_distance, step_length, target = min(choices)
            if person.progress_m + 1e-9 < step_length or target in occupied:
                continue
            occupied.remove(person.cell)
            occupied.add(target)
            person.cell = target
            person.progress_m = max(0.0, person.progress_m - step_length)

        self._service_doors()
        remaining = self.people_count - self.people_out
        if len(self.history) == 0 or self.history[-1] != (self.time_s, remaining):
            self.history.append((self.time_s, remaining))
        if self.people_out == self.people_count:
            self.completed = True
        return self.completed

    def run_to_completion(self, max_time_s: float = 300.0) -> bool:
        """Run synchronously for tests; return False if the safety limit is reached."""
        while not self.completed and self.time_s < max_time_s:
            self.step()
        return self.completed

    def percentile_time_s(self, fraction: float) -> float | None:
        target = math.ceil(fraction * self.people_count)
        for time_s, remaining in self.history:
            if self.people_count - remaining >= target:
                return time_s
        return None

    def remaining_over_time(self) -> list[tuple[float, int]]:
        return list(self.history)

    def exit_summaries(self) -> list[dict[str, float | int | None | str]]:
        rows: list[dict[str, float | int | None | str]] = []
        for index, exit_item in enumerate(self.plan.exits):
            first = self.exit_first_time[index]
            last = self.exit_last_time[index]
            count = self.exit_counts[index]
            observed = count * 60.0 / (last - first) if count >= 2 and last is not None and first is not None and last > first else None
            rows.append(
                {
                    "id": exit_item.identifier,
                    "width_m": exit_item.width_m,
                    "capacity_people_min": self.exit_capacity(index),
                    "people_out": count,
                    "average_people_min": observed,
                }
            )
        return rows

    def snapshot(self) -> dict[str, Any]:
        return {
            "time_s": self.time_s,
            "people_count": self.people_count,
            "people_out": self.people_out,
            "door_only_time_minutes": self.door_only_time_minutes,
            "time_50_s": self.percentile_time_s(0.50),
            "time_90_s": self.percentile_time_s(0.90),
            "exit_summaries": self.exit_summaries(),
            "history": self.remaining_over_time(),
            "plan": self.plan.to_dict(),
            "seed": self.seed,
            "walking_speed_m_s": self.walking_speed_m_s,
        }
