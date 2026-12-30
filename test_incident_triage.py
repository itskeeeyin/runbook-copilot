import json
import subprocess
import sys
import unittest
from incident_triage import IncidentValidationError, plural, triage, validate_incident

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

    def test_io_matches_io_but_not_ios(self):
        matched = {**BASE, "evidence": [{"id": "log-1", "source": "app.log", "observation": "high io wait"}]}
        result = triage(matched)
        self.assertEqual(result["hypotheses"][0]["title"], "Processing resource saturation")
        self.assertEqual(result["hypotheses"][0]["supporting_evidence_ids"], ["log-1"])

        for word in ("iOS", "ios", "IOS"):
            with self.subTest(word=word):
                data = {**BASE, "evidence": [{"id": "log-1", "source": "app.log", "observation": f"{word} device failed"}]}
                result = triage(data)
                self.assertTrue(all(not h["supporting_evidence_ids"] for h in result["hypotheses"]))
        self.assertEqual(plural("io"), "io")

    def test_partial_words_do_not_match(self):
        for word in ("work", "ready", "readers", "coworkers", "crashers", "votes"):
            with self.subTest(word=word):
                data = {**BASE, "evidence": [{"id": "log-1", "source": "app.log", "observation": word}]}
                result = triage(data)
                self.assertTrue(all(not h["supporting_evidence_ids"] for h in result["hypotheses"]))

    def test_duplicate_evidence_is_a_named_failure(self):
        data = {**BASE, "evidence": [{"id": "a", "source": "log", "observation": "cpu"}, {"id": "a", "source": "log", "observation": "io"}]}
        with self.assertRaises(IncidentValidationError) as caught:
            validate_incident(data)
        self.assertEqual(caught.exception.name, "INCIDENT_INVALID")
        self.assertIn("duplicate evidence id", str(caught.exception))
        self.assertIn("unique id", str(caught.exception))
        self.assertNotIn("INCIDENT_INVALID:", str(caught.exception))

    def test_invalid_incident_is_a_named_failure(self):
        with self.assertRaises(IncidentValidationError) as caught:
            triage({"incident_id": "x", "symptom": "", "impact": "blocked"})
        self.assertEqual(caught.exception.name, "INCIDENT_INVALID")
        self.assertIn("symptom must be a nonempty string", str(caught.exception))
        self.assertIn("Set symptom", str(caught.exception))
        self.assertNotIn("INCIDENT_INVALID:", str(caught.exception))

    def test_validation_errors_keep_the_old_message_and_add_a_fix_hint(self):
        cases = (
            (None, "incident must be an object", "JSON object"),
            ({"incident_id": "", "symptom": "s", "impact": "i"}, "incident_id must be a nonempty string", "incident_id"),
            ({**BASE, "timeline": "now"}, "timeline must be a list of strings", "array of text"),
            ({**BASE, "evidence": "cpu"}, "evidence must be a list", "array of evidence"),
            ({**BASE, "evidence": [{"id": "a", "source": "log", "observation": ""}]}, "evidence requires nonempty id, source and observation", "observation"),
            ({**BASE, "evidence": [{"id": "a", "source": "log", "observation": "cpu", "timestamp": 1}]}, "timestamp must be a string", "omit it"),
        )
        for data, old, hint in cases:
            with self.subTest(old=old):
                with self.assertRaises(IncidentValidationError) as caught:
                    validate_incident(data)
                message = str(caught.exception)
                self.assertEqual(caught.exception.name, "INCIDENT_INVALID")
                self.assertTrue(message.startswith(old))
                self.assertIn(hint, message)
                self.assertNotIn("INCIDENT_INVALID:", message)

    def test_cli_prints_named_failure_without_traceback(self):
        proc = subprocess.run(
            [sys.executable, "incident_triage.py"],
            input=json.dumps({"incident_id": "x", "symptom": "", "impact": "blocked"}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertTrue(proc.stderr.startswith("INCIDENT_INVALID: "))
        self.assertIn("symptom must be a nonempty string", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(proc.stderr.count("INCIDENT_INVALID"), 1)

    def test_no_action_execution(self):
        self.assertNotIn("execute_action", triage(BASE))
        self.assertIn("not confirmed", triage(BASE)["customer_update"].lower())

if __name__ == "__main__":
    unittest.main()
