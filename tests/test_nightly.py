"""Tests for scripts/nightly's holds. Run: python -m unittest discover -s tests"""
import importlib.machinery
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "nightly"
_loader = importlib.machinery.SourceFileLoader("nightly", str(SCRIPT))
_spec = importlib.util.spec_from_loader("nightly", _loader)
nightly = importlib.util.module_from_spec(_spec)
_loader.exec_module(nightly)

SHA, NEW = "a" * 40, "b" * 40


class Holds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(nightly, "HELD", Path(self.tmp.name) / "held")
        patcher.start()
        self.addCleanup(patcher.stop)

    def read(self, guest):
        p = nightly.HELD / guest
        return json.loads(p.read_text()) if p.exists() else None

    def test_manual_hold_waits_for_release(self):
        nightly.hold("immich", "postgres upgrade by hand")
        info = nightly.held()["immich"]
        self.assertFalse(nightly.rechecks(info))
        self.assertEqual(nightly.hold_label(info), "until release")

    def test_recheck_needs_a_commit(self):
        self.assertFalse(nightly.rechecks({"recheck": True, "sha": ""}))
        self.assertTrue(nightly.rechecks({"recheck": True, "sha": SHA}))

    def test_verify_failure_after_deploy_rechecks(self):
        r = {"guest": "code", "result": "failed", "note": "verify after the deploy: x", "recheck": True}
        self.assertEqual(nightly.settle("code", r, SHA)["result"], "failed")
        info = self.read("code")
        self.assertTrue(nightly.rechecks(info))
        self.assertEqual(info["sha"], SHA)

    def test_apply_failure_waits_for_release(self):
        r = {"guest": "code", "result": "failed", "note": "apply failed: x"}
        nightly.settle("code", r, SHA)
        self.assertFalse(nightly.rechecks(self.read("code")))

    def test_recheck_that_deploys_clears_the_hold(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        was = nightly.held()["code"]
        r = nightly.settle("code", {"guest": "code", "result": "deployed"}, NEW, was)
        self.assertEqual(r["result"], "deployed")
        self.assertIsNone(self.read("code"))

    def test_recheck_still_failing_stays_held(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        was = nightly.held()["code"]
        for result in ("already failing", "skipped", "deferred"):
            r = nightly.settle("code", {"guest": "code", "result": result, "note": "n"}, NEW, was)
            self.assertEqual(r["result"], "held")
            self.assertEqual(self.read("code"), was)

    def test_recheck_that_fails_again_keeps_its_date(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True, since="2026-12-01T04:40:00+01:00")
        was = nightly.held()["code"]
        nightly.settle("code", {"guest": "code", "result": "failed", "note": "apply failed: y"}, NEW, was)
        info = self.read("code")
        self.assertEqual(info["since"], "2026-12-01T04:40:00+01:00")
        self.assertEqual(info["sha"], NEW)
        self.assertFalse(nightly.rechecks(info))

    def test_a_deploy_without_a_hold_leaves_holds_alone(self):
        nightly.hold("immich", "by hand")
        nightly.settle("code", {"guest": "code", "result": "deployed"}, NEW)
        self.assertIsNotNone(self.read("immich"))

    def test_a_hold_made_during_the_deploy_is_kept(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        was = nightly.held()["code"]
        for started_with in (None, was):
            for r in ({"guest": "code", "result": "deployed"},
                      {"guest": "code", "result": "failed", "note": "verify after the deploy: y", "recheck": True}):
                nightly.hold("code", "by hand")
                mine = self.read("code")
                out = nightly.settle("code", r, NEW, started_with)
                self.assertEqual(out["result"], r["result"])
                self.assertIn("by hand", out["note"])
                self.assertEqual(self.read("code"), mine)

    def test_a_hold_waits_for_settle(self):
        done = threading.Event()

        def run_hold():
            nightly.main(["nightly", "hold", "code", "by", "hand"])
            done.set()

        t = threading.Thread(target=run_hold)
        # is_dir: the guest is looked up in /opt/ansible, which only exists on the controller.
        with mock.patch.object(nightly.Path, "is_dir", return_value=True):
            with nightly.holds_lock():
                t.start()
                self.assertFalse(done.wait(0.2))
                self.assertIsNone(self.read("code"))
            t.join(5)
        self.assertEqual(self.read("code")["reason"], "by hand")

    def test_release_of_a_guest_no_longer_in_the_inventory(self):
        nightly.hold("retired", "by hand")
        with mock.patch.object(nightly, "STATE", Path(self.tmp.name) / "state.json"):
            self.assertEqual(nightly.main(["nightly", "release", "retired"]), 0)
            self.assertIsNone(self.read("retired"))
            self.assertEqual(nightly.main(["nightly", "release", "unknown"]), 64)

    def test_release_clears_an_interrupted_deploy(self):
        state = Path(self.tmp.name) / "state.json"
        for free in (True, False):
            for guest in ("code", "immich"):
                nightly.hold("code", "by hand")
                before = {"guests": {}, "attempt": {"guest": guest, "sha": SHA, "at": "x"}}
                state.write_text(json.dumps(before))
                with mock.patch.multiple(nightly, STATE=state, lock=lambda w, free=free: free):
                    rc = nightly.release("code")
                after = json.loads(state.read_text())
                if guest == "immich":  # another guest's record stays, and needs no lock
                    self.assertEqual((rc, after), (0, before))
                    self.assertIsNone(self.read("code"))
                elif free:
                    self.assertEqual((rc, after), (0, {"guests": {}}))
                    self.assertIsNone(self.read("code"))
                else:
                    self.assertEqual((rc, after), (75, before))
                    self.assertIsNotNone(self.read("code"))


class Deploy(unittest.TestCase):
    """deploy() marks a failure for recheck only when the apply passed and verify didn't."""

    def run_deploy(self, apply_rc, apply_out="", verify_rc=0):
        calls = []

        def playbook(tree, args, timeout):
            calls.append(args[0])
            if args[0] == "playbooks/site.yml":
                return apply_rc, apply_out
            # The baseline verify passes; only the verify after the deploy uses verify_poll.
            return (verify_rc, "fatal: [code]: FAILED!") if "verify_poll=true" in args else (0, "")

        inv = {"_meta": {"hostvars": {"code": {"vmid": 218}}}, "docker": {"hosts": []}}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.multiple(nightly, STATE=Path(d) / "state.json", playbook=playbook,
                                    on_guest=lambda *a, **k: (0, "inactive\ninactive\n"),
                                    connection=lambda *a, **k: ("192.0.2.1", "key"),
                                    rebuilt=lambda *a: False, save=lambda *a: None,
                                    evidence=lambda *a: None):
            t = Path(d)
            return nightly.deploy(t, t, "code", NEW, inv, {"guests": {}}, t, {218}, {218: "code"})

    def test_verify_failure_rechecks(self):
        r = self.run_deploy(0, verify_rc=2)
        self.assertEqual(r["result"], "failed")
        self.assertTrue(r.get("recheck"))

    def test_apply_failure_does_not(self):
        r = self.run_deploy(2, "fatal: boom")
        self.assertEqual(r["result"], "failed")
        self.assertFalse(r.get("recheck"))

    def test_manual_apply_needed_does_not(self):
        r = self.run_deploy(2, "this needs a manual apply")
        self.assertFalse(r.get("recheck"))

    def test_success(self):
        self.assertEqual(self.run_deploy(0)["result"], "deployed")



class Night(unittest.TestCase):
    """The night loop with everything outside the holds stubbed: one guest, code."""

    def night(self, outcome):
        """outcome: what deploy() returns for code tonight. Returns (code's record, deploy's base tree)."""
        d = Path(self.tmp.name)
        seen = {}

        def deploy(t, base, guest, sha, *a):
            seen["base"] = base
            return {"guest": guest, **outcome}

        inv = {"managed": {"hosts": ["code"]}, "_meta": {"hostvars": {"code": {"vmid": 218}}}}
        conf = {"start": "04:30", "deadline": "06:00", "last": []}
        with mock.patch.multiple(
                nightly, N=d, RUNS=d / "runs", TREES=d / "trees", LOGS=d / "logs", STATE=d / "state.json",
                conf=lambda: conf, lock=lambda w: True, push=lambda *a: True, report=lambda *a: None,
                git=lambda *a, **k: NEW, ci_passed=lambda *a: None, sh=lambda *a, **k: (0, "", ""),
                tree=lambda sha: Path("/trees") / sha, inventory=lambda t: inv, PVE=lambda c: None,
                shared_problems=lambda *a: [], backups=lambda *a: ({218}, None),
                proxmox_names=lambda pve: {218: "code"}, prune=lambda *a: None, deploy=deploy):
            nightly.night(True)
            rec = json.loads(next((d / "runs").glob("*.json")).read_text())
        return rec["attempts"][-1]["guests"][0], seen.get("base")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(nightly, "HELD", Path(self.tmp.name) / "held")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_manual_hold_is_skipped(self):
        nightly.hold("code", "by hand")
        r, base = self.night({"result": "deployed"})
        self.assertEqual(r["result"], "held")
        self.assertIsNone(base)
        self.assertIn("code", nightly.held())

    def test_recheck_passes_deploys_and_releases(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        r, base = self.night({"result": "deployed"})
        self.assertEqual(r["result"], "deployed")
        self.assertEqual(base, Path("/trees") / SHA)  # verified against the commit it runs
        self.assertNotIn("code", nightly.held())

    def test_recheck_still_failing_stays_held(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        before = nightly.held()["code"]
        r, _ = self.night({"result": "already failing", "note": "before the deploy: x"})
        self.assertEqual(r["result"], "held")
        self.assertEqual(nightly.held()["code"], before)

    def test_a_deferred_recheck_counts_toward_going_first(self):
        nightly.hold("code", "verify after the deploy: x", SHA, recheck=True)
        state = Path(self.tmp.name) / "state.json"
        for n in (1, 2):
            r, _ = self.night({"result": "deferred", "note": "unattended-upgrades still running"})
            self.assertEqual(r["result"], "held")
            self.assertEqual(json.loads(state.read_text())["guests"]["code"]["deferred"], n)
        self.night({"result": "already failing", "note": "x"})
        self.assertEqual(json.loads(state.read_text())["guests"]["code"]["deferred"], 0)

    def test_verify_failure_holds_for_recheck(self):
        r, _ = self.night({"result": "failed", "note": "verify after the deploy: x", "recheck": True})
        self.assertEqual(r["result"], "failed")
        self.assertTrue(nightly.rechecks(nightly.held()["code"]))
        self.assertEqual(nightly.held()["code"]["sha"], NEW)


if __name__ == "__main__":
    unittest.main()
