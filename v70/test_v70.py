"""Local invariants and negative tests. Never send requests or modify a journal."""
from copy import deepcopy
import json
import unittest

from v69_live.run import inputs, records
from v69_live.transport import encode
from v69_live.graph import LABELS
from . import OLD
from .audit import fact_from_input
from .core import decisions, observed, project, response_type
from .receipts import map_calls
from .run import prepare

NO="NO_OUTPUT"


class Constraints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups=prepare(verify=True)
        cls.ctx=[project(t) for t in inputs()]

    def test_same_inputs_and_rows(self):
        old={x["row"]:json.loads(x["payload"]["messages"][1]["content"])
             for x in records(OLD.parent/"requests.jsonl")}
        seen=[]
        for g in self.groups:
            cases=json.loads(g["payload"]["messages"][1]["content"])
            for slot,n in g["slots"].items():
                seen.append(n)
                self.assertEqual(cases[slot] if slot else cases,old[n])
        self.assertEqual(sorted(seen),list(range(1,301)))
        prev=[c["rows"] for c in records(OLD/"api_calls.jsonl") if c["method"]=="POST" and c["status"]==200]
        self.assertEqual([g["rows"] for g in self.groups],prev)

    def test_schema_is_not_selecting_an_answer(self):
        sets={}
        for ctx in self.ctx:
            f=response_type(ctx)["properties"]
            control=ctx["case_control"]
            relation=control.get("relation","clause")
            self.assertEqual(set(f["verdict"]["enum"]),set(LABELS))
            self.assertGreaterEqual(len(f["fact"]["enum"]),2)
            self.assertEqual(sets.setdefault(relation,f["fact"]),f["fact"])
            self.assertEqual(f["concept"]["enum"],ctx["policy_graph"]["mentions"])
            self.assertIn(observed(control),f["fact"]["enum"])
            self.assertEqual(observed(control),fact_from_input(control))

    def test_no_oracle_fields(self):
        for g in self.groups:
            content=encode(g["payload"])
            for term in ("ground_truth","trace_origin","dataset_split","rule_id","benchmark_id",
                         "case:concept:name","time:timestamp","Application_","Offer_","v69_raw","offline"):
                self.assertNotIn(term,content)

    def test_missing_source_and_unreadable_values(self):
        controls=[c["case_control"] for c in self.ctx]
        guards=[c for c in controls if c.get("condition_on_A") and not c["A_observations"]
                and c["relation"]=="Response"]
        self.assertTrue(guards)
        self.assertTrue(all(observed(c)=="MISSING_SOURCE" for c in guards))
        unreadable=[c for c in controls if c.get("relation")=="Existence" and
                    {v for _,v in c["A_observations"]}=={"OPEN"}]
        self.assertTrue(unreadable)
        self.assertTrue(all(observed(c)=="UNKNOWN_VALUE" for c in unreadable))

    def test_do_not_backfill(self):
        ctx=self.ctx[0]
        graph=ctx["policy_graph"]
        obj=dict(root=graph["root"],concept=graph["mentions"][0],
                 fact=observed(ctx["case_control"]),verdict=LABELS[0],reason="unit test")
        self.assertEqual(decisions(ctx,obj,LABELS[0])["grounded"],LABELS[0])
        self.assertEqual(decisions(ctx,obj,LABELS[1])["grounded"],NO)
        for bad in (None,{},dict(obj,root="invalid"),dict(obj,concept="Precedence"),dict(obj,reason=""),
                    dict(obj,verdict="bad"),dict(obj,extra=True)):
            self.assertEqual(decisions(ctx,bad,LABELS[0])["checked"],NO)
        wrong=decisions(ctx,dict(obj,fact="wrong"),LABELS[0])
        self.assertEqual(wrong["checked"],LABELS[0])
        self.assertEqual(wrong["grounded"],NO)

    def test_no_repeat_or_mismatched_payload(self):
        # Exercise transaction guards on historical in-memory copies only.
        g=records(OLD.parent/"batch_requests.jsonl")[0]
        pair=records(OLD.parent/"batch_calls.jsonl")[:2]
        answers,_=map_calls([g],pair)
        self.assertEqual(set(answers),set(g["rows"]))
        broken=deepcopy(g)
        broken["payload"]["temperature"]=1
        with self.assertRaises(ValueError):
            map_calls([broken],pair)
        with self.assertRaises(ValueError):
            map_calls([g],pair[:1])
        with self.assertRaises(ValueError):
            map_calls([g],pair+pair)
        truncated=deepcopy(pair)
        truncated[-1]["finish_reason"]="length"
        self.assertTrue(all(ans[-1] is None for ans in map_calls([g],truncated)[0].values()))


if __name__=="__main__":
    unittest.main()
