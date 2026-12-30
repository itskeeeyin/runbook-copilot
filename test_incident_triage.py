import unittest
from incident_triage import triage, validate_incident

BASE = {"incident_id": "INC-1", "symptom": "Scan reconstruction unavailable", "impact": "One customer blocked", "timeline": ["10:00 acquisition complete"], "evidence": []}

class IncidentTriageTests(unittest.TestCase):
    def test_three_unverified_hypotheses_without_evidence(self):
        result = triage(BASE)
        self.assertEqual(len(result["hypotheses"]), 3)
        self.assertTrue(all(h["status"] == "unverified" and not h["supporting_evidence_ids"] for h in result["hypotheses"]))
        self.assertIsNone(result["confirmed_root_cause"])
        self.assertEqual(result["action_mode"], "simulation_only")

    def test_evidence_linked_by_id(self):
        data = {**BASE, "evidence": [{"id": "log-1", "source": "worker.log", "observation": "worker exception"}]}
        result = triage(data)
        self.assertEqual(result["hypotheses"][0]["title"], "Reconstruction worker failure")
        self.assertEqual(result["hypotheses"][0]["supporting_evidence_ids"], ["log-1"])

    def test_plural_keywords_match(self):
        cases = (
            ("workers", "Reconstruction worker failure"),
            ("crashes", "Reconstruction worker failure"),
            ("Images", "Storage or image-read failure"),
            ("latencies", "Processing resource saturation"),
        )
        for word, title in cases:
            with self.subTest(word=word):
                data = {**BASE, "evidence": [{"id": "log-1", "source": "app.log", "observation": f"several {word} seen"}]}
                result = triage(data)
                self.assertEqual(result["hypotheses"][0]["title"], title)
                self.assertEqual(result["hypotheses"][0]["supporting_evidence_ids"], ["log-1"])
                self.assertIsNone(result["confirmed_root_cause"])
                self.assertEqual(result["action_mode"], "simulation_only")

    def test_partial_words_do_not_match(self):
        for word in ("work", "ready", "readers", "coworkers", "crashers", "ratios"):
            with self.subTest(word=word):
                data = {**BASE, "evidence": [{"id": "log-1", "source": "app.log", "observation": word}]}
                result = triage(data)
                self.assertTrue(all(not h["supporting_evidence_ids"] for h in result["hypotheses"]))

    def test_duplicate_evidence_rejected(self):
        data = {**BASE, "evidence": [{"id": "a", "source": "log", "observation": "cpu"}, {"id": "a", "source": "log", "observation": "io"}]}
        with self.assertRaises(ValueError):
            validate_incident(data)

    def test_invalid_incident_rejected(self):
        with self.assertRaises(ValueError):
            triage({"incident_id": "x", "symptom": "", "impact": "blocked"})

    def test_no_action_execution(self):
        self.assertNotIn("execute_action", triage(BASE))
        self.assertIn("not confirmed", triage(BASE)["customer_update"].lower())

if __name__ == "__main__":
    unittest.main()
