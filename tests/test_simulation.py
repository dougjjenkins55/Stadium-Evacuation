import unittest

from simulation import (
    Exit,
    FloorPlan,
    Rect,
    Simulation,
    door_only_time_minutes,
    exit_capacity_people_per_min,
)


class DoorCapacityTests(unittest.TestCase):
    def test_six_foot_door_capacity_matches_reference(self):
        self.assertAlmostEqual(exit_capacity_people_per_min(6 * 0.3048), 144.0, places=10)

    def test_500_person_door_only_time_matches_hand_calculation(self):
        exits = [Exit("E1", "south", 20.0, 6 * 0.3048)]
        self.assertAlmostEqual(door_only_time_minutes(500, exits), 500 / 144, places=10)

    def test_doubling_door_width_doubles_flow_and_halves_time(self):
        six_foot = Exit("E1", "south", 20.0, 6 * 0.3048)
        twelve_foot = Exit("E1", "south", 20.0, 12 * 0.3048)
        capacity_6 = exit_capacity_people_per_min(six_foot.width_m)
        capacity_12 = exit_capacity_people_per_min(twelve_foot.width_m)
        time_6 = door_only_time_minutes(500, [six_foot])
        time_12 = door_only_time_minutes(500, [twelve_foot])
        self.assertAlmostEqual(capacity_12 / capacity_6, 2.0, places=10)
        self.assertAlmostEqual(time_6 / time_12, 2.0, places=10)


class EvacuationTests(unittest.TestCase):
    def test_500_person_benchmark_finishes_above_capacity_bound(self):
        plan = FloorPlan(exits=[Exit("E1", "south", 20.0, 6 * 0.3048)])
        run = Simulation(plan, 500, 42, 1.2)
        self.assertTrue(run.run_to_completion(300))
        self.assertGreater(run.time_s / 60, run.door_only_time_minutes)
        self.assertLessEqual(run.time_s / 60, 5.0)
        self.assertEqual(run.people_out, 500)
        self.assertIsNotNone(run.percentile_time_s(0.5))
        self.assertIsNotNone(run.percentile_time_s(0.9))
        self.assertLessEqual(run.exit_summaries()[0]["average_people_min"], 144.0)
        departures = run.exit_times[0]
        fastest_interval = min(b - a for a, b in zip(departures, departures[1:]))
        self.assertGreaterEqual(fastest_interval + 1e-9, 60 / 144.0)

    def test_fixed_seed_repeats_positions_and_metrics(self):
        plan = FloorPlan(exits=[Exit("E1", "south", 20.0, 1.8)])
        first = Simulation(plan, 100, 19, 1.2)
        second = Simulation(plan, 100, 19, 1.2)
        self.assertEqual(
            [(person.cell, person.exit_index) for person in first.people],
            [(person.cell, person.exit_index) for person in second.people],
        )
        self.assertTrue(first.run_to_completion(300))
        self.assertTrue(second.run_to_completion(300))
        self.assertEqual(first.time_s, second.time_s)
        self.assertEqual(first.remaining_over_time(), second.remaining_over_time())

    def test_blocked_area_without_an_exit_is_rejected(self):
        plan = FloorPlan(
            width_m=5,
            height_m=5,
            walls=[],
            obstacles=[Rect(0, 2.25, 5, 2.75)],
            exits=[Exit("E1", "north", 2.5, 1.0)],
        )
        with self.assertRaisesRegex(ValueError, "no route to an exit"):
            Simulation(plan, 100, 1, 1.2)


if __name__ == "__main__":
    unittest.main()
