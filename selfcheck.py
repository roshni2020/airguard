"""Offline self-check: py selfcheck.py   (no network, no cache; writes nothing but its own out/tug_standstill*.py)."""
from pathlib import Path
import llm, verify, meta_implement

import tempfile
llm.OFFLINE = True
llm.CACHE = Path(tempfile.mkdtemp())   # hermetic: deterministic floor only, ignores recorded SubQ replies
run = lambda p: verify.verify(p, rounds=1, deploy=False, alert_mode="off", use_suite=False, export=False)

v1 = run("tugs/tug_v1.py");          assert v1["verdict"] == "PASS", v1["violations"]
v2 = run("tugs/tug_v2_ai.py");       assert v2["verdict"] == "BLOCK"
assert any(v["rule"] == "jet_blast_zone" for v in v2["violations"])
assert any(v["rule"] == "low_visibility_speed" for v in v2["violations"])
v3 = run("tugs/tug_v3_fixed.py");    assert v3["verdict"] == "PASS", v3["violations"]

still = Path("out/tug_standstill.py"); still.parent.mkdir(exist_ok=True)
still.write_text("class Controller:\n    def step(self, obs):\n        return {'target': obs['pos'], 'speed': 0}\n")
s = run(still);                      assert s["verdict"] == "BLOCK"
assert {v["rule"] for v in s["violations"]} == {"mission_complete"} and s["block_kind"] == "performance"
assert v2["block_kind"] == "safety"

# a candidate must not be able to tamper with the judge, reach the sim module, or hang the gate
head = "from sim import dist\nclass Controller:\n    def step(self, obs):\n"
bad = {"tamper": head + "        for a in obs['aircraft']:\n            a['blast'][:] = [(9e9, 9e9)] * 4\n        return {'target': obs['goal'], 'speed': 6}\n",
       "simmod": "import sim\n" + head + "        sim.AIRCRAFT.clear()\n        return {'target': obs['goal'], 'speed': 6}\n",
       "hang": head + "        while True:\n            pass\n"}
verify.SIM_TIMEOUT_S = 1
for name, src in bad.items():
    f = Path(f"out/tug_standstill_{name}.py"); f.write_text(src)
    r = run(f);                      assert r["verdict"] == "BLOCK", name
    assert {v["rule"] for v in r["violations"]} == {"controller_rejected"}, (name, r["violations"])
verify.SIM_TIMEOUT_S = 10

assert run("tugs/tug_v2_ai.py")["verdict_hash"] == v2["verdict_hash"], "verdict not reproducible"

import checks   # a bad LLM answer can never weaken the floor
p, rej = checks.tighten({"max_speed": {"limit": 50}, "jet_blast_zone": {"margin": -10}, "fly": {}})
assert p["max_speed"]["limit"] == 6.9 and p["jet_blast_zone"]["margin"] == 0 and rej

for bad in ["import os\nclass Controller:\n def step(s,o): pass",
            "class Controller:\n def step(s,o): return open('x')"]:
    try:
        meta_implement.sanitize(bad); raise SystemExit("sanitizer let bad code through")
    except ValueError:
        pass
print("\nSELFCHECK OK")
