import sys, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])
from plateaubreaker import engine
from plateaubreaker.demo_data import demo_workouts


def sessions(weights, reps=5, step_days=7):
    start = datetime(2026, 10, 1, tzinfo=timezone.utc)
    return [(start + timedelta(days=i * step_days),
             [{"type": "normal", "weight_kg": w, "reps": reps}])
            for i, w in enumerate(weights)]


class TestEngine(unittest.TestCase):
    def test_e1rm_epley_and_cap(self):
        self.assertAlmostEqual(engine.e1rm(100, 5), 116.67, places=1)
        self.assertEqual(engine.e1rm(100, 20), engine.e1rm(100, 12))

    def test_plateau_detected(self):
        r = engine.analyse_lift("Bench Press", sessions([80, 82.5, 85, 85, 85, 82.5, 85, 85]))
        self.assertEqual(r.status, "plateau")
        self.assertEqual(r.prescription["action"], "break_plateau")

    def test_progressing_detected(self):
        r = engine.analyse_lift("Squat", sessions([100, 102.5, 105, 107.5, 110, 112.5]))
        self.assertEqual(r.status, "progressing")
        self.assertEqual(r.prescription["next_weight_kg"], 115.0)

    def test_regressing_deloads(self):
        r = engine.analyse_lift("Deadlift", sessions([160, 157.5, 155, 152.5, 150, 147.5]))
        self.assertEqual(r.status, "regressing")
        self.assertLess(r.prescription["next_weight_kg"], 147.5)

    def test_insufficient_data_is_honest(self):
        r = engine.analyse_lift("Bench Press", sessions([80, 82.5]))
        self.assertEqual(r.status, "insufficient")

    def test_warmups_ignored(self):
        s = sessions([80] * 6)
        s[0][1].append({"type": "warmup", "weight_kg": 140, "reps": 1})
        r = engine.analyse_lift("Bench Press", s)
        self.assertLess(r.best_e1rm, 100)

    def test_demo_report_shape(self):
        report = engine.analyse(demo_workouts())
        statuses = {l["exercise"]: l["status"] for l in report["lifts"]}
        self.assertEqual(statuses["Bench Press"], "plateau")
        self.assertEqual(statuses["Squat"], "progressing")
        self.assertGreater(report["workouts_analysed"], 40)
        self.assertTrue(report["volume"])

    def test_routine_payload_only_after_plan(self):
        payload = engine.routine_payload(engine.analyse(demo_workouts()))
        self.assertIn("routine", payload)
        self.assertTrue(payload["routine"]["exercises"])
        for ex in payload["routine"]["exercises"]:
            self.assertTrue(all(s["weight_kg"] for s in ex["sets"]))


if __name__ == "__main__":
    unittest.main()

class TestEdgeCases(unittest.TestCase):
    def test_empty_history_is_honest(self):
        report = engine.analyse([])
        self.assertEqual(report["workouts_analysed"], 0)
        self.assertEqual(report["lifts"], [])
        self.assertIn("No plateaus", report["headline"])

    def test_routine_payload_shape(self):
        report = engine.analyse(demo_workouts())
        payload = engine.routine_payload(report)
        self.assertIn("routine", payload)
        self.assertTrue(payload["routine"]["exercises"])
        for ex in payload["routine"]["exercises"]:
            self.assertEqual(len(ex["sets"]), 3)
