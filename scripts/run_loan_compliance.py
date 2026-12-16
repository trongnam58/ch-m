from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager, nullcontext
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.evaluation import loan_compliance as loan
from src.kg import loan_knowledge, loan_observations, loan_reasoner

ARCHIVE = Path.home() / "nsai_archive_bpic2017"
DEFAULT_MAP = ROOT / "configs/loan_evidence.json"
DEFAULT_CONTROLS = ROOT / "configs/loan_observations.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextmanager
def atomic_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf8",
        newline="",
        dir=path.parent,
        prefix=".loan-",
        delete=False,
    ) as f:
        name = Path(f.name)
    try:
        with name.open("w", encoding="utf8", newline="") as stream:
            yield stream
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def write(path, obj):
    with atomic_file(path) as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)


def prepare(args):
    annexes = {}
    if args.chunks:
        chunks = read(args.chunks)
    else:
        from src.preprocessing.parse_directive import parse_eu_directive

        with tempfile.TemporaryDirectory() as d:
            chunks = parse_eu_directive(
                args.pdf, Path(d) / "chunks.json", require_full=True, annexes=annexes
            )
    if len({c["article_id"] for c in chunks}) != len(chunks) or any(
        not c["text"].strip() for c in chunks
    ):
        raise ValueError("Duplicate or empty legal source unit")
    graph = loan.policy_graph(chunks, annexes)
    vocab = [*read(args.schema)["valid_activities"], *args.extra_activity]
    if (
        not vocab
        or any(not isinstance(a, str) or not a.strip() for a in vocab)
        or len(vocab) != len(set(vocab))
    ):
        raise ValueError("Invalid process schema")
    catalog = loan.rule_catalog(graph, read(args.catalog) if args.catalog else None)
    write(
        args.out,
        {
            "directive": "2008/48/EC",
            "policy": graph,
            "rule_catalog": catalog,
            "annexes": {number: f"Annex{number}" for number in annexes},
            "activities": vocab,
            **(
                {"supplemental_activities": args.extra_activity}
                if args.extra_activity
                else {}
            ),
            "source_sha256": digest(args.chunks or args.pdf),
            "schema_sha256": digest(args.schema),
        },
    )


def rules_command(args):
    kg = read(args.kg)
    catalog = loan.rule_catalog(kg["policy"], kg.get("rule_catalog"), args.clauses)
    if not catalog:
        raise ValueError(
            "No executable components in selected KG; inspect the inventory"
        )
    if args.mode == "expert":
        mappings = loan.load_mapping(read(args.mapping))
        rules = loan.expert_rules(kg["policy"], mappings, kg["activities"], catalog)
    else:
        from dotenv import load_dotenv

        from src.evaluation.real_llm_client import RealLLMClient

        load_dotenv(ROOT / ".env")
        client = RealLLMClient(
            base_url=args.base_url,
            model_name=args.model,
            key_var=args.key_var,
            cache_file=args.cache,
        )
        rules = loan.propose(
            kg["policy"],
            kg["activities"],
            client.chat_json,
            args.mode == "graph",
            catalog,
        )
    for rule in rules:
        selected = loan.context(kg["policy"], rule["clause"], args.mode == "graph")
        start = selected["text"].index(rule["quote"])
        rule.setdefault("source_span", [start, start + len(rule["quote"])])
        rule["retrieved_clause_ids"] = list(selected["references"])
    write(
        args.out,
        {
            "mode": args.mode,
            "model": None if args.mode == "expert" else args.model,
            "kg_sha256": digest(args.kg),
            "rules": rules,
            "rule_graph": loan_reasoner.rule_graph(rules),
            "selected_clauses": list(catalog),
        },
    )


def export_inventory(args):
    from src.evaluation.loan_inventory import inventory

    kg = read(args.kg)
    report = inventory(
        kg,
        loan.load_mapping(read(args.mapping)),
        read(args.component_reviews) if args.component_reviews else None,
    )
    report["kg_sha256"] = digest(args.kg)
    report["mapping_sha256"] = digest(args.mapping)
    report["component_review_sha256"] = (
        digest(args.component_reviews) if args.component_reviews else None
    )
    write(args.out, report)


def load_scope(path, catalog):
    if not path:
        return {}
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            clause = r.get("clause", "*")
            key = (r["case_id"], r["offer_id"], clause)
            if (
                not all(key)
                or clause not in (*catalog, "*")
                or key in result
                or r["applicable"] not in ("yes", "no")
                or not r["basis"].strip()
            ):
                raise ValueError(f"Invalid or duplicate scope review: {key}")
            result[key] = {"applicable": r["applicable"] == "yes", "basis": r["basis"]}
    return result


def load_event_links(path):
    links = {}
    if path:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                key = (row["case_id"], row["event_id"])
                if (
                    key in links
                    or not all(key)
                    or not row["offer_id"]
                    or not row["basis"].strip()
                ):
                    raise ValueError(f"Invalid reviewed event link: {key}")
                links[key] = {"offer": row["offer_id"], "basis": row["basis"]}
    return links


def read_log(path, *, all_attributes=False):
    optional = ["CreditScore", "case:ApplicationType"]
    if path.name.lower().endswith((".xes", ".xes.gz")):
        import pm4py

        frame = pm4py.read_xes(str(path), return_legacy_log_object=False)
        absent = set(loan.COLUMNS) - set(frame.columns)
        if absent:
            raise ValueError(f"Missing BPIC2017 columns: {sorted(absent)}")
        return (
            frame
            if all_attributes
            else frame[loan.COLUMNS + [c for c in optional if c in frame]]
        )
    if all_attributes:
        return pd.read_parquet(path)
    import pyarrow.parquet as pq

    columns = pq.read_schema(path).names
    return pd.read_parquet(
        path,
        columns=loan.COLUMNS + [c for c in optional if c in columns],
    )


def load_events(args, supplemental_activities=None, *, all_attributes=False):
    frame = read_log(args.events, all_attributes=all_attributes)
    sources = {}
    if not args.supplement:
        return frame, sources
    records = []
    with args.supplement.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = {
            "case_id",
            "offer_id",
            "event_id",
            "activity",
            "lifecycle",
            "time",
            "basis",
        }
        if not fields.issubset(reader.fieldnames or ()):
            raise ValueError(f"Supplement requires columns {sorted(fields)}")
        for row in reader:
            if any(not (row[k] or "").strip() for k in fields):
                raise ValueError(
                    f"Missing supplemental evidence at CSV line {reader.line_num}"
                )
            identity = row["case_id"], row["event_id"]
            ts = pd.Timestamp(row["time"])
            if identity in sources or pd.isna(ts) or ts.tz is None:
                raise ValueError(
                    f"Duplicate supplemental event or invalid timestamp: {identity}"
                )
            sources[identity] = row["basis"]
            records.append(
                [
                    row["case_id"],
                    row["offer_id"],
                    row["activity"],
                    ts.tz_convert("UTC"),
                    row["event_id"],
                    row["lifecycle"],
                ]
            )
    if not records:
        raise ValueError("Supplement contains no evidence rows")
    extra = pd.DataFrame(records, columns=loan.COLUMNS)
    channels = set(extra[loan.ACT])
    if supplemental_activities is not None and not channels.issubset(
        supplemental_activities
    ):
        raise ValueError(
            "Declare each supplemental channel using prepare --extra-activity"
        )
    existing = frame.loc[frame[loan.CASE].astype(str).isin(extra[loan.CASE])]
    known_offers = set(
        existing[[loan.CASE, loan.OFFER]]
        .dropna()
        .astype(str)
        .itertuples(index=False, name=None)
    )
    for key in extra[[loan.CASE, loan.OFFER]].itertuples(index=False, name=None):
        if key not in known_offers:
            raise ValueError(f"Supplement refers to unknown case or offer: {key}")
    for case, eid in existing[[loan.CASE, loan.ID]].itertuples(index=False, name=None):
        if (str(case), str(eid)) in sources:
            raise ValueError(
                f"Supplement reuses an event ID from the source log: {(case, eid)}"
            )
    if channels.intersection(frame[loan.ACT].unique()):
        raise ValueError(
            "Use distinct activity names for supplemental evidence channels"
        )
    return pd.concat([frame, extra], ignore_index=True), sources


def export_context(args):
    mappings = loan.load_mapping(read(args.mapping))
    frame, sources = load_events(args)
    with atomic_file(args.out) as f:
        for graph in loan.iter_evidence_graphs(
            frame, mappings, load_event_links(args.event_links), sources
        ):
            f.write(json.dumps(graph, ensure_ascii=False) + "\n")
    write(
        args.out.with_suffix(args.out.suffix + ".manifest.json"),
        {**context_metadata(args, frame, sources), "output_sha256": digest(args.out)},
    )


def context_metadata(args, frame, sources):
    latest = pd.to_datetime(frame[loan.TIME], utc=True).max()
    inputs = {
        "events": digest(args.events),
        "mapping": digest(args.mapping),
        "event_links": digest(args.event_links) if args.event_links else None,
    }
    if args.supplement:
        inputs["supplement"] = digest(args.supplement)
    return {
        "format": "loan-evidence-kg-v1",
        "inputs_sha256": inputs,
        "last_event": latest.isoformat() if pd.notna(latest) else None,
        "supplemental_activities": sorted(set(frame.iloc[-len(sources) :][loan.ACT]))
        if sources
        else [],
    }


def read_context_graphs(path):
    with path.open(encoding="utf8") as stream:
        for line in stream:
            yield json.loads(line)


def knowledge_inputs(args, catalog):
    return {
        "kg": digest(args.kg),
        "mapping": digest(args.mapping),
        "domain": digest(loan_knowledge.DOMAIN),
        "clauses": sorted(catalog),
    }


def read_knowledge(args, catalog):
    if verified_manifest(args.knowledge).get("format") != "loan-knowledge-v1":
        raise ValueError("Invalid knowledge format")
    graph = read(args.knowledge)
    if graph["inputs"] != knowledge_inputs(args, catalog):
        raise ValueError("Knowledge inputs differ. Rebuild the knowledge graph")
    return graph


def compile_knowledge(args):
    kg = read(args.kg)
    catalog = loan.rule_catalog(kg["policy"], kg.get("rule_catalog"), args.clauses)
    if not catalog:
        raise ValueError("No reference components")
    mappings = loan.load_mapping(read(args.mapping))
    knowledge = loan_knowledge.build_knowledge(kg, catalog, mappings, args.encoder)
    knowledge["inputs"] = knowledge_inputs(args, catalog)
    write(args.out, knowledge)
    write(
        args.out.with_suffix(args.out.suffix + ".manifest.json"),
        {"format": "loan-knowledge-v1", "output_sha256": digest(args.out)},
    )


def check(args):
    kg, bundle = read(args.kg), read(args.rules)
    if bundle["kg_sha256"] != digest(args.kg):
        raise ValueError("The rule bundle was built from a different KG")
    if bundle["mode"] not in ("expert", "text", "graph"):
        raise ValueError("Unknown rule generation mode")
    available = loan.rule_catalog(kg["policy"], kg.get("rule_catalog"))
    selection = bundle.get("selected_clauses")
    if selection is None and "rule_catalog" not in kg:
        selection = ["Art8(1)", "Art14(1)"]  # Historical two-clause bundles.
    catalog = loan.rule_catalog(kg["policy"], available, selection)
    for candidate in bundle["rules"]:
        if (
            candidate.get("clause") not in catalog
            or candidate.get("source_span") is None
        ):
            raise ValueError("Rule bundle requires a target clause and a source span")
        ctx = loan.context(kg["policy"], candidate["clause"], bundle["mode"] == "graph")
        if candidate.get("retrieved_clause_ids") != list(ctx["references"]):
            raise ValueError(
                "Rule retrieval provenance differs from policy KG and generation mode"
            )
    rules = [
        loan.validate_rule(r, loan.context(kg["policy"], r["clause"]), kg["activities"])
        for r in bundle["rules"]
    ]
    if not catalog or Counter(r["clause"] for r in rules) != Counter(catalog.keys()):
        raise ValueError("Missing or duplicate clauses")
    overlay = loan_reasoner.rule_graph(rules)
    if "rule_graph" in bundle and bundle["rule_graph"] != overlay:
        raise ValueError("Executable rule graph differs from the grounded rules")
    rules = list(loan_reasoner.executable_rules(bundle.get("rule_graph", overlay)))
    mappings = loan.load_mapping(read(args.mapping))
    expected = {
        r["clause"]: r
        for r in loan.expert_rules(kg["policy"], mappings, kg["activities"], catalog)
    }
    if args.knowledge:
        knowledge = read_knowledge(args, catalog)
    else:
        knowledge = loan_knowledge.build_knowledge(kg, catalog, mappings, args.encoder)
    role_index, selectors = loan_knowledge.candidate_index(knowledge)
    controls = loan_observations.controls(read(args.controls))
    observation_counts = {c.id: Counter() for c in controls}
    blocker_counts = Counter()
    dossiers = getattr(args, "dossiers", None)

    def semantics(r):
        roles = r["roles"]
        return r["kind"], roles if r["kind"] == "precedence" else sorted(roles)

    disputed_clauses = {
        r["clause"]
        for r in rules
        if r["kind"] != "unobservable"
        and semantics(r) != semantics(expected[r["clause"]])
    }
    scope = {
        k: v
        for k, v in load_scope(args.scope, available).items()
        if k[2] == "*" or k[2] in catalog
    }
    unused_scope = set(scope)
    profiles = loan.mapping_profiles(rules, mappings)
    measurement = {
        clause: loan.measurement_policy(spec, mappings)
        for clause, spec in catalog.items()
    }
    routes = {clause: Counter() for clause in catalog}
    review_reasons = {clause: Counter() for clause in catalog}
    screen_patterns = Counter()
    workflow_counts = {rule: Counter() for rule in loan_reasoner.OFFER_WORKFLOW_RULES}
    workflow_unlinked = workflow_legacy = 0
    screened_offers = offers_with_acceptance = legacy_screen_units = 0
    counts = Counter()
    mapping_sensitivity = Counter()
    precedence_coverage = {
        r["clause"]: {
            "in_scope_or_unresolved_units": 0,
            "units_with_trigger": 0,
            "configured_trigger_events": 0,
            "units_without_trigger": 0,
        }
        for r in rules
        if r["kind"] == "precedence"
    }
    if args.context_graph:
        if args.event_links or args.supplement:
            raise ValueError(
                "Apply supplemental evidence and event links when building the context graph"
            )
        metadata = verified_manifest(args.context_graph)
        if metadata.get("format") != "loan-evidence-kg-v1" or metadata["inputs_sha256"][
            "mapping"
        ] != digest(args.mapping):
            raise ValueError(
                "Context graph format or mapping differs; rebuild the context"
            )
        if set(metadata["supplemental_activities"]) - set(
            kg.get("supplemental_activities", [])
        ):
            raise ValueError(
                "Context graph contains undeclared supplemental activities"
            )
        graphs = read_context_graphs(args.context_graph)
    else:
        frame, sources = load_events(args, kg.get("supplemental_activities", []))
        metadata = context_metadata(args, frame, sources)
        graphs = loan.iter_evidence_graphs(
            frame, mappings, load_event_links(args.event_links), sources
        )
    observed_until = pd.Timestamp(args.observed_until) if args.observed_until else None
    if observed_until is not None:
        if pd.isna(observed_until) or observed_until.tz is None:
            raise ValueError("--observed-until requires a timestamp with a UTC offset")
        if (
            metadata["last_event"]
            and pd.Timestamp(metadata["last_event"]) > observed_until
        ):
            raise ValueError(
                "The log contains events after the declared extraction cutoff"
            )
    inputs = {
        **metadata["inputs_sha256"],
        "domain": digest(loan_knowledge.DOMAIN),
        "controls": digest(args.controls),
        "encoder": knowledge["encoder"],
        "knowledge": digest(args.knowledge) if args.knowledge else None,
        "rules": digest(args.rules),
        "kg": bundle["kg_sha256"],
        "scope": digest(args.scope) if args.scope else None,
        "observed_until": args.observed_until,
    }
    prepared = {r["clause"]: r for r in bundle["rules"]}
    with (
        atomic_file(args.out) as f,
        atomic_file(dossiers) if dossiers else nullcontext() as report,
    ):
        for graph in graphs:
            case, offers, contexts = loan_reasoner.query_context(graph, profiles)
            issues = loan.quality_issues(graph, offers)
            loan_knowledge.verify_projection(graph, mappings)
            hints = loan_knowledge.candidates(graph, offers, selectors)
            observations = loan_observations.screen(graph, offers, controls)
            dossier = {"case_id": case, "offers": []}
            if "Art5(1)" in catalog:
                workflow = loan_reasoner.offer_workflow(graph, offers)
                if workflow is None:
                    workflow_legacy += 1
                else:
                    workflow_unlinked += len(workflow["unlinked"])
            if "Art8(1)" in catalog:
                screening = loan_reasoner.credit_screening(graph, offers)
            for offer in offers or [None]:
                offer_summary = {
                    "offer_id": offer,
                    "components": [],
                    "observations": observations.get(offer, {}),
                }
                for identifier, observation in offer_summary["observations"].items():
                    observation_counts[identifier][observation["state"]] += 1
                for rule in rules:
                    specific = (case, offer, rule["clause"])
                    general = (case, offer, "*")
                    spec = catalog[rule["clause"]]
                    applicable = scope.get(specific)
                    if applicable is None and not spec["clause_specific_scope"]:
                        applicable = scope.get(general)
                    unused_scope.difference_update((specific, general))
                    policy = measurement[rule["clause"]]
                    # A documented withdrawal window can still help the reviewer.
                    window_supported = spec["kind"] == rule["kind"] == "right" and all(
                        mappings[r].approved
                        and rule["mappings"].get(r) == mappings[r].activity
                        for r in ("agreement_concluded", "terms_received")
                    )
                    if policy["eligible"] or window_supported:
                        row = loan_reasoner.assess_offer(
                            dict(
                                rule, single_trigger=spec.get("single_trigger", False)
                            ),
                            offer,
                            profiles,
                            contexts,
                            applicable,
                            observed_until,
                        )
                    else:
                        # Keep the recorded evidence, without testing an unsupported legal predicate.
                        raw = contexts["configured"]
                        row = loan_reasoner.evidence_result(
                            {
                                "kind": "unobservable",
                                "clause": rule["clause"],
                                "roles": spec["roles"],
                            },
                            raw.get(offer, []) if offer else [],
                            raw.get(None, []),
                            mappings,
                            applicable,
                        )
                        if row["status"] == "REVIEW":
                            row["reason"] = policy["reason"]
                        if spec["kind"] == "right":
                            row.update(
                                nominal_window_end=None,
                                window_censored=None,
                                dispatch_timing=None,
                            )
                    applicable_activities = {
                        p[r].activity for p in profiles.values() for r in spec["roles"]
                    }
                    unclear = [
                        i
                        for i in issues
                        if i["activity"] in applicable_activities
                        and (not i["owners"] or offer in i["owners"])
                    ]
                    if unclear and row["status"] != "OUT_OF_SCOPE":
                        row.update(
                            status="REVIEW",
                            reason=unclear[0]["kind"],
                            rule_state=None,
                            order_witness=None,
                            quality_issues=unclear,
                        )
                    row["reference_component"] = spec["component"]
                    row["checked_component"] = (
                        spec["component"]
                        if (
                            policy["eligible"]
                            and rule["kind"] != "unobservable"
                            and rule["clause"] not in disputed_clauses
                            and row["status"] in ("ORDER_ALERT", "ORDER_SATISFIED")
                        )
                        else None
                    )
                    row["scope_requirements"] = spec["scope"]
                    comparison = row.get("mapping_comparison")
                    if comparison:
                        flipped = comparison["order_flipped"]
                        category = {
                            None: "undetermined",
                            True: "flipped",
                            False: "same_order",
                        }[flipped]
                        mapping_sensitivity[category] += 1
                    if (
                        policy["eligible"]
                        and row["status"] != "OUT_OF_SCOPE"
                        and rule["clause"] in disputed_clauses
                    ):
                        row.update(
                            observation_reason=row["reason"],
                            status="REVIEW",
                            reason="candidate_differs_from_reference_semantics",
                        )
                    row.update(
                        engine=loan_reasoner.ENGINE,
                        rule_grounding=[
                            "rule:" + rule["clause"],
                            "GROUNDED_IN",
                            rule["clause"],
                        ],
                        case_id=case,
                        offer_id=offer,
                        mode=bundle["mode"],
                        source_quote=rule["quote"],
                        source_span=prepared[rule["clause"]]["source_span"],
                    )
                    row["review_tasks"] = loan.review_tasks(row, rule, mappings)
                    if row.get("quality_issues"):
                        row["review_tasks"].append(
                            {
                                "action": "resolve_source_conflict_or_lifecycle",
                                "events": unclear,
                            }
                        )
                    route = {
                        "ORDER_ALERT": "automated_order_check",
                        "ORDER_SATISFIED": "automated_order_check",
                        "REVIEW": "notify_reviewer",
                        "OUT_OF_SCOPE": "out_of_scope",
                    }[row["status"]]
                    row["review_route"] = route
                    row["measurement_eligible_component"] = policy["eligible"]
                    routes[rule["clause"]][route] += 1
                    if route == "notify_reviewer":
                        row["review_notice"] = loan.EVIDENCE_REQUESTS.get(
                            rule["clause"], spec["scope"]
                        )
                        review_reasons[rule["clause"]][row["reason"]] += 1
                    if rule["kind"] == "precedence" and row["status"] != "OUT_OF_SCOPE":
                        count = sum(
                            f["role"] == rule["roles"][1] for f in row["evidence"]
                        )
                        coverage = precedence_coverage[rule["clause"]]
                        coverage["in_scope_or_unresolved_units"] += 1
                        coverage["configured_trigger_events"] += count
                        coverage[
                            "units_with_trigger" if count else "units_without_trigger"
                        ] += 1
                    if rule["clause"] == "Art5(1)":
                        checks = (
                            workflow["offers"].get(offer, {})
                            if workflow is not None
                            else {}
                        )
                        row["offer_workflow"] = {
                            "available": workflow is not None,
                            "checks": checks,
                            "unlinked_in_application": workflow["unlinked"]
                            if workflow is not None
                            else [],
                        }
                        for name, hits in checks.items():
                            workflow_counts[name].update(hit["state"] for hit in hits)
                            if not hits:
                                workflow_counts[name]["offers_without_trigger"] += 1
                    if rule["clause"] == "Art8(1)":
                        row["credit_screening"] = {
                            "application_pending": screening["application_pending"],
                            "unlinked_acceptances_in_application": screening[
                                "unlinked_acceptances"
                            ],
                            "accepted_offer": screening["accepted_offers"].get(
                                offer, []
                            ),
                            "available": screening["available"],
                        }
                        if offer is not None:
                            if screening["available"]:
                                hits = row["credit_screening"]["accepted_offer"]
                                screened_offers += 1
                                offers_with_acceptance += bool(hits)
                                screen_patterns.update(
                                    hit["offer_screen"]["pattern"] for hit in hits
                                )
                            else:
                                legacy_screen_units += 1
                        if row["status"] == "REVIEW":
                            for hit in row["credit_screening"]["accepted_offer"]:
                                row["review_tasks"].append(
                                    {
                                        "action": "verify_dated_assessment_for_accepted_offer",
                                        "event_node": hit["trigger"]["event_node"],
                                        "source_pattern": hit["offer_screen"][
                                            "pattern"
                                        ],
                                        "question": hit["review_question"],
                                    }
                                )
                    row["retrieved_clause_ids"] = prepared[rule["clause"]][
                        "retrieved_clause_ids"
                    ]
                    row["diagnostics"] = loan_knowledge.diagnose(
                        row, role_index[rule["clause"]], hints, mappings
                    )
                    if row["status"] == "REVIEW":
                        row["automatic_evaluation"] = False
                        row["missing_evidence"] = [
                            {
                                "role": r,
                                "request": knowledge["nodes"]["role:" + r]["request"],
                                "gaps": sorted(
                                    {
                                        g["kind"]
                                        for g in row["diagnostics"]["blockers"]
                                        if g.get("role") == r
                                    }
                                ),
                            }
                            for r in spec["roles"]
                            if any(
                                g.get("role") == r
                                for g in row["diagnostics"]["blockers"]
                            )
                        ]
                        if spec["kind"] == "right":
                            row["missing_evidence"].append(
                                {
                                    "request": row["review_notice"],
                                    "observation_window_end": args.observed_until,
                                    "nominal_window_end": row.get("nominal_window_end"),
                                    "window_censored": row.get("window_censored"),
                                }
                            )
                    if rule["clause"] == "Art8(2)" and row["status"] == "REVIEW":
                        types = graph["nodes"]["case"].get("application_types", [])
                        row["diagnostics"]["application_types"] = types
                        if len(types) > 1:
                            row["diagnostics"]["blockers"].append(
                                {"kind": "conflicting_application_types"}
                            )
                        elif types == ["Limit raise"]:
                            row["review_tasks"].append(
                                {
                                    "action": "verify_significant_increase_on_existing_agreement"
                                }
                            )
                    if row["status"] == "REVIEW":
                        blocker_counts.update(
                            sorted({g["kind"] for g in row["diagnostics"]["blockers"]})
                        )
                    if report:
                        offer_summary["components"].append(loan_knowledge.summary(row))
                    f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                    counts[row["status"]] += 1
                if report:
                    dossier["offers"].append(offer_summary)
            if report:
                report.write(
                    json.dumps(dossier, ensure_ascii=False, allow_nan=False) + "\n"
                )
        if unused_scope:
            raise ValueError(
                f"Scope review refers to an unknown case or offer: {min(unused_scope)}"
            )
    write(
        args.out.with_suffix(args.out.suffix + ".manifest.json"),
        {
            "inputs_sha256": inputs,
            "engine": loan_reasoner.ENGINE,
            "context_graph_sha256": metadata.get("output_sha256"),
            "counts": dict(counts),
            "knowledge": knowledge,
            "observation_rules": [c.model_dump() for c in controls],
            "observation_counts": observation_counts,
            "review_blockers_by_unit": blocker_counts,
            "dossiers_sha256": digest(dossiers) if dossiers else None,
            "measurement_policy": measurement,
            "routing_by_clause": routes,
            "reviewer_notifications": [
                {
                    "clause": c,
                    "units": reasons.total(),
                    "reasons": dict(reasons),
                    "notice": loan.EVIDENCE_REQUESTS.get(c, catalog[c]["scope"]),
                }
                for c, reasons in review_reasons.items()
                if reasons
            ],
            "observable_credit_screening": {
                "offers_examined": screened_offers,
                "offers_with_linked_acceptance": offers_with_acceptance,
                "linked_acceptance_events": screen_patterns.total(),
                "events_by_pattern": dict(screen_patterns),
                "offers_without_screening_fields_in_kg": legacy_screen_units,
            }
            if "Art8(1)" in catalog
            else None,
            "mapping_sensitivity_counts": dict(mapping_sensitivity),
            "configured_precedence_trigger_coverage": precedence_coverage,
            "observable_offer_workflow": {
                "by_rule": workflow_counts,
                "unlinked_offer_events": workflow_unlinked,
                "applications_with_legacy_graph": workflow_legacy,
            }
            if "Art5(1)" in catalog
            else None,
            "output_sha256": digest(args.out),
            "semantics": "Temporal component only. A screening alert requires human review.",
        },
    )


def verified_manifest(path):
    manifest = read(path.with_suffix(path.suffix + ".manifest.json"))
    if manifest["output_sha256"] != digest(path):
        raise ValueError("Result file differs from manifest")
    return manifest


def export_review(args):
    verified_manifest(args.candidate)
    fields = [
        "case_id",
        "offer_id",
        "clause",
        "engine",
        "rule_grounding",
        "status",
        "reason",
        "rule_state",
        "order_witness",
        "source_quote",
        "source_span",
        "checked_component",
        "reference_component",
        "scope_requirements",
        "scope",
        "review_tasks",
        "review_route",
        "review_notice",
        "quality_issues",
        "missing_evidence",
        "automatic_evaluation",
        "diagnostics",
        "measurement_eligible_component",
        "credit_screening",
        "offer_workflow",
        "evidence",
        "unassigned_evidence",
        "mapping_comparison",
        "nominal_window_end",
        "window_censored",
        "dispatch_timing",
    ]
    with (
        args.candidate.open(encoding="utf8") as source,
        atomic_file(args.out) as target,
    ):
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        found_clause = not args.clause
        for line in source:
            row = json.loads(line)
            if row["clause"] == args.clause:
                found_clause = True
            if row["status"] not in ("REVIEW", "ORDER_ALERT") or (
                args.clause and args.clause != row["clause"]
            ):
                continue
            writer.writerow(
                {
                    k: json.dumps(row[k], ensure_ascii=False)
                    if isinstance(row.get(k), (list, dict))
                    else row.get(k)
                    for k in fields
                }
            )
        if not found_clause:
            raise ValueError(f"Clause absent from candidate result: {args.clause}")


def annotation_packet(args):
    """Sample applications without predictions and give annotators their full recorded evidence."""
    kg = read(args.kg)
    catalog = loan.rule_catalog(kg["policy"], kg.get("rule_catalog"), args.clauses)
    if not catalog or args.size <= 0 or args.out.exists():
        raise ValueError(
            "Annotation requires executable components, positive sample size and a new directory"
        )
    frame, documents = load_events(
        args, kg.get("supplemental_activities", []), all_attributes=True
    )
    if set(loan.COLUMNS) - set(frame.columns) or frame[loan.CASE].isna().any():
        raise ValueError("Missing event columns or application ID")
    ids = frame[loan.CASE].astype(str)
    population = set(ids.unique())
    if not population:
        raise ValueError("Empty sampling population")

    def priority(case):
        value = json.dumps([args.seed, case], ensure_ascii=False).encode("utf8")
        return hashlib.sha256(value).digest(), case

    excluded = set()
    exclusion = {}
    if args.exclude_protocol:
        previous = read(args.exclude_protocol)
        if (
            previous.get("sampling_unit") != "application"
            or previous.get("events_sha256") != digest(args.events)
            or not isinstance(previous.get("selected_case_ids"), list)
        ):
            raise ValueError(
                "Pilot exclusion requires an application protocol for the same event log"
            )
        excluded = set(previous["selected_case_ids"])
        packet_keys(args.exclude_protocol, previous, None, legacy=True)
        if (
            not excluded
            or len(excluded) != previous.get("sampled")
            or not excluded <= population
        ):
            raise ValueError("Pilot protocol contains invalid application IDs")
        exclusion = {
            "excluded_protocol_sha256": digest(args.exclude_protocol),
            "excluded_applications": len(excluded),
            "eligible_applications": len(population - excluded),
        }
        if args.size > exclusion["eligible_applications"]:
            raise ValueError("Insufficient eligible applications for requested holdout")
    selected = sorted(population - excluded, key=priority)[: args.size]
    links = load_event_links(args.event_links)
    sample = frame.loc[ids.isin(selected)]
    selected_set = set(selected)
    sample_links = {k: v for k, v in links.items() if k[0] in selected_set}
    # Validate externally reviewed links without mapping any activity to a legal role.
    offers = {
        case: group for case, group, _ in loan.iter_contexts(sample, {}, sample_links)
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        packet = Path(temp) / "packet"
        packet.mkdir()
        with (
            (packet / "evidence.jsonl").open("w", encoding="utf8") as evidence,
            (packet / "labels.csv").open("w", encoding="utf8", newline="") as labels,
        ):
            writer = csv.writer(labels)
            writer.writerow(["case_id", "offer_id", "clause", "verdict", "basis"])
            for case, events in sample.groupby(loan.CASE, sort=False):
                case = str(case)
                case_links, case_docs = {}, {}
                for eid in events[loan.ID].dropna().astype(str).unique():
                    identity = (case, eid)
                    if identity in sample_links:
                        case_links[eid] = sample_links[identity]
                    if identity in documents:
                        case_docs[eid] = documents[identity]
                evidence.write(
                    json.dumps(
                        {
                            "case_id": case,
                            "offers": offers[case],
                            "events": json.loads(
                                events.to_json(
                                    orient="records",
                                    date_format="iso",
                                    date_unit="ns",
                                    double_precision=15,
                                )
                            ),
                            "reviewed_event_links": case_links,
                            "document_sources": case_docs,
                        },
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                    + "\n"
                )
                for offer in offers[case] or [""]:
                    writer.writerows(
                        [case, offer, clause, "", ""] for clause in catalog
                    )
        write(
            packet / "protocol.json",
            {
                "format": "loan-annotation-v2",
                "sampling_unit": "application",
                "seed": args.seed,
                "population": len(population),
                **exclusion,
                "requested": args.size,
                "sampled": len(selected),
                "selected_case_ids": selected,
                "kg_sha256": digest(args.kg),
                "events_sha256": digest(args.events),
                "supplement_sha256": digest(args.supplement)
                if args.supplement
                else None,
                "event_links_sha256": digest(args.event_links)
                if args.event_links
                else None,
                "evidence_sha256": digest(packet / "evidence.jsonl"),
                "clauses": {
                    c: {
                        "text": loan.context(kg["policy"], c, False)["text"],
                        "component": spec["component"],
                        "scope_requirements": spec["scope"],
                    }
                    for c, spec in catalog.items()
                },
                "verdicts": [
                    "ORDER_ALERT",
                    "ORDER_SATISFIED",
                    "REVIEW",
                    "OUT_OF_SCOPE",
                ],
            },
        )
        write(
            packet / "integrity.json",
            {"protocol_sha256": digest(packet / "protocol.json")},
        )
        packet.rename(args.out)


def result_index(path):
    m = verified_manifest(path)
    records = {}
    with path.open(encoding="utf8") as f:
        for line in f:
            r = json.loads(line)
            key = (r["case_id"], r["offer_id"], r["clause"])
            if key in records:
                raise ValueError(f"Duplicate result in {path}: {key}")
            records[key] = (r["status"], r["rule_state"], r["reason"])
    return records, {k: v for k, v in m["inputs_sha256"].items() if k != "rules"}


def compare(args):
    a, ma = result_index(args.reference)
    b, mb = result_index(args.candidate)
    if ma != mb or a.keys() != b.keys():
        raise ValueError("Inputs or case/offer/clause keys differ")
    pairs = Counter((a[k][0], b[k][0]) for k in a)
    write(
        args.out,
        {
            "evaluated_units": len(a),
            "identical_status": sum(a[k][0] == b[k][0] for k in a),
            "both_without_rule_state": sum(
                a[k][1] is None and b[k][1] is None for k in a
            ),
            "jointly_evaluated_rule_states": sum(
                a[k][1] is not None and b[k][1] is not None for k in a
            ),
            "identical_evaluated_rule_states": sum(
                a[k][1] is not None and a[k][1] == b[k][1] for k in a
            ),
            "status_pairs": [
                {"reference": x, "candidate": y, "n": n}
                for (x, y), n in sorted(pairs.items())
            ],
            "disagreements": [
                {
                    "case_id": k[0],
                    "offer_id": k[1],
                    "clause": k[2],
                    "reference": a[k],
                    "candidate": b[k],
                }
                for k in a
                if a[k] != b[k]
            ],
        },
    )


def packet_keys(path, metadata, records, *, legacy=False):
    if (
        not isinstance(metadata, dict)
        or metadata.get("sampling_unit") != "application"
        or not isinstance(metadata.get("selected_case_ids"), list)
        or not isinstance(metadata.get("clauses"), dict)
        or not metadata["clauses"]
    ):
        raise ValueError("Invalid annotation protocol")
    integrity = path.parent / "integrity.json"
    if metadata.get("format") not in (None, "loan-annotation-v2"):
        raise ValueError("Unknown annotation protocol")
    if (not legacy or metadata.get("format") or integrity.exists()) and (
        not integrity.is_file()
        or read(integrity).get("protocol_sha256") != digest(path)
    ):
        raise ValueError(
            "Annotation packet and prediction inputs differ: protocol changed"
        )
    ids = metadata["selected_case_ids"]
    if (
        not ids
        or not all(isinstance(k, str) and k.strip() for k in ids)
        or len(set(ids)) != len(ids)
        or len(ids) != metadata.get("sampled")
        or len(ids)
        != min(
            metadata["requested"],
            metadata.get("eligible_applications", metadata["population"]),
        )
    ):
        raise ValueError("Invalid annotation selection")
    evidence = path.parent / "evidence.jsonl"
    if not evidence.is_file() or digest(evidence) != metadata.get("evidence_sha256"):
        raise ValueError("Annotation evidence changed")
    cases = set()
    keys = set()
    for row in read_context_graphs(evidence):
        case = row["case_id"]
        if (
            case in cases
            or not row["events"]
            or any(str(e[loan.CASE]) != case for e in row["events"])
        ):
            raise ValueError("Invalid annotation evidence")
        cases.add(case)
        keys.update(
            (case, offer, clause)
            for offer in row["offers"] or [None]
            for clause in metadata["clauses"]
        )
    if cases != set(ids) or (records is not None and not keys <= records.keys()):
        raise ValueError("Annotation units and candidate differ")
    return keys


def score(args):
    records, inputs = result_index(args.candidate)
    policies = read(
        args.candidate.with_suffix(args.candidate.suffix + ".manifest.json")
    ).get("measurement_policy", {})
    packet_protocol = args.labels.parent / "protocol.json"
    protocol = None
    if not packet_protocol.exists() and any(
        (args.labels.parent / f).exists() for f in ("integrity.json", "evidence.jsonl")
    ):
        raise ValueError("Annotation protocol is missing")
    if packet_protocol.is_file():
        metadata = read(packet_protocol)
        expected_keys = packet_keys(packet_protocol, metadata, records)
        if (
            metadata.get("sampling_unit") == "application"
            and "selected_case_ids" in metadata
        ):
            protocol = metadata
            if any(
                protocol[field + "_sha256"] != inputs.get(field)
                for field in ("kg", "events", "event_links", "supplement")
            ):
                raise ValueError("Annotation packet and prediction inputs differ")
    sampled_cases = set(protocol["selected_case_ids"]) if protocol else None
    if protocol:
        records = {
            k: v
            for k, v in records.items()
            if k[0] in sampled_cases and k[2] in protocol["clauses"]
        }
    totals = Counter(clause for _, _, clause in records)
    groups = {clause: Counter() for clause in totals}
    routed = {clause: Counter() for clause in totals}
    for (_, _, clause), (status, _, _) in records.items():
        routed[clause][status] += 1
    encountered = set()
    with args.labels.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or ())
        if not {
            "case_id",
            "offer_id",
            "clause",
            "verdict",
        } <= fields or fields.intersection(
            {"workflow_label", "ground_truth_label", "benchmark_id"}
        ):
            raise ValueError(
                "Expected independent component gold CSV, not workflow benchmark labels"
            )
        for row in reader:
            key = (row["case_id"], row["offer_id"] or None, row["clause"])
            label = row["verdict"]
            if (
                key in encountered
                or key not in records
                or label
                not in ("", "ORDER_ALERT", "ORDER_SATISFIED", "REVIEW", "OUT_OF_SCOPE")
            ):
                raise ValueError(
                    f"Unknown, duplicate or invalid reference label: {key}, {label}"
                )
            encountered.add(key)
            if not label:
                continue
            if protocol and not (row.get("basis") or "").strip():
                raise ValueError(
                    f"A reviewed packet label requires its evidence basis: {key}"
                )
            groups[key[2]][label, records[key][0]] += 1
    if not encountered:
        raise ValueError("Label file contains no matching units")
    if protocol and (encountered != expected_keys or records.keys() != expected_keys):
        raise ValueError(
            "Expected exactly one label row per sampled unit, including unlabelled units"
        )

    def report(clauses):
        counts, included, statuses = Counter(), Counter(), Counter()
        eligible_total = unknown_policy = total = 0
        for c in clauses:
            total += totals[c]
            counts.update(groups[c])
            statuses.update(routed[c])
            if c not in policies:
                unknown_policy += totals[c]
            elif policies[c]["eligible"]:
                eligible_total += totals[c]
                included.update(groups[c])
        summary = score_counts(included, eligible_total)
        summary.update(
            total_units=total,
            labelled=counts.total(),
            unlabelled=total - counts.total(),
            eligible_component_units=eligible_total,
            excluded_component_units=total - eligible_total - unknown_policy,
            units_without_recorded_policy=unknown_policy,
            referred_to_reviewer=statuses["REVIEW"],
            outside_scope=statuses["OUT_OF_SCOPE"],
            automated_order_decisions=statuses["ORDER_ALERT"]
            + statuses["ORDER_SATISFIED"],
            independently_unresolved_in_eligible_components=sum(
                n for (g, _), n in included.items() if g == "REVIEW"
            ),
            independently_out_of_scope_in_eligible_components=sum(
                n for (g, _), n in included.items() if g == "OUT_OF_SCOPE"
            ),
        )
        return summary

    summary = report(totals)
    summary["gold_domain"] = "reviewed_offer_clause_component"
    summary["labels_sha256"] = digest(args.labels)
    summary["annotation_protocol_sha256"] = (
        digest(packet_protocol) if protocol else None
    )
    summary["by_clause"] = {
        c: {**report([c]), "measurement_policy": policies.get(c)} for c in groups
    }
    write(args.out, summary)


def score_counts(counts, total):
    tp = counts["ORDER_ALERT", "ORDER_ALERT"]
    known = ("ORDER_ALERT", "ORDER_SATISFIED")
    decided = sum(n for (g, p), n in counts.items() if g in known and p in known)
    evaluable = sum(n for (g, _), n in counts.items() if g in known)
    alerts = sum(n for (g, p), n in counts.items() if g in known and p == "ORDER_ALERT")
    gold_alerts = sum(n for (g, _), n in counts.items() if g == "ORDER_ALERT")
    automated = sum(n for (_, p), n in counts.items() if p in known)
    unsupported = sum(n for (g, p), n in counts.items() if p in known and g == "REVIEW")
    return {
        "automated_on_labelled": automated,
        "automated_on_reference_review": unsupported,
        "unsupported_verdict_rate": unsupported / automated if automated else None,
        "labelled": counts.total(),
        "unlabelled": total - counts.total(),
        "decidable_reference": evaluable,
        "decided_with_decidable_reference": decided,
        "accuracy_on_decisions": (tp + counts["ORDER_SATISFIED", "ORDER_SATISFIED"])
        / decided
        if decided
        else None,
        "correct_fraction_on_decidable_reference": (
            tp + counts["ORDER_SATISFIED", "ORDER_SATISFIED"]
        )
        / evaluable
        if evaluable
        else None,
        "coverage_on_decidable": decided / evaluable if evaluable else None,
        "alert_precision_on_decidable": tp / alerts if alerts else None,
        "alert_recall_including_abstentions": tp / gold_alerts if gold_alerts else None,
        "confusion": [
            {"gold": g, "prediction": p, "n": n}
            for (g, p), n in sorted(counts.items())
            if g in known
        ],
    }


def score_evidence(args):
    from src.evaluation.loan_retrieval import reviewed_evidence

    manifest = verified_manifest(args.candidate)
    context = (
        getattr(args, "context_graph", None) or args.candidate.parent / "context.jsonl"
    )
    if not context.is_file() or verified_manifest(context)[
        "output_sha256"
    ] != manifest.get("context_graph_sha256"):
        raise ValueError("Evidence scoring needs the original verified context graph")
    references = list(read_context_graphs(args.evidence_labels))
    requested = {}
    for reference in references:
        requested.setdefault(reference["case_id"], set()).update(
            reference["event_nodes"]
        )
    for graph in read_context_graphs(context):
        if graph["case_id"] in requested:
            for node in requested.pop(graph["case_id"]):
                if graph["nodes"].get(node, {}).get("label") != "Event":
                    raise ValueError("Unknown event in evidence reference")
    if requested:
        raise ValueError("Unknown application in evidence reference")
    results = reviewed_evidence(
        read_context_graphs(args.candidate),
        references,
        manifest["knowledge"],
    )
    write(
        args.out,
        {
            "reference_sha256": digest(args.evidence_labels),
            "candidate_sha256": manifest["output_sha256"],
            "metrics": results,
        },
    )


def case_report(args):
    from src.evaluation.loan_report import report

    manifest = verified_manifest(args.candidate)
    cases = args.cases or args.candidate.with_suffix(".cases.jsonl")
    if cases.resolve() == args.out.resolve() or digest(cases) != manifest.get(
        "dossiers_sha256"
    ):
        raise ValueError("Use the matching case dossiers and a separate output file")
    dossier = next(
        (d for d in read_context_graphs(cases) if d["case_id"] == args.case_id), None
    )
    if not dossier:
        raise ValueError("Unknown application ID")
    rows = []
    for row in read_context_graphs(args.candidate):
        if row["case_id"] == args.case_id:
            rows.append(row)
        elif rows:
            break
    with atomic_file(args.out) as f:
        f.write(report(dossier, rows, manifest))


def retrieval_study(args):
    from src.evaluation.loan_retrieval import study

    manifest = verified_manifest(args.context_graph)
    if manifest.get("format") != "loan-evidence-kg-v1":
        raise ValueError("Expected an application KG")
    ranking = None
    source = None
    if getattr(args, "knowledge", None):
        from src.kg import loan_encoder

        source = verified_manifest(args.knowledge)
        graph = read(args.knowledge)
        inputs = graph.get("inputs", {})
        if (
            source.get("format") != "loan-knowledge-v1"
            or not isinstance(inputs, dict)
            or inputs.get("kg") != digest(args.kg)
            or not inputs.get("mapping")
            or inputs.get("mapping") != manifest.get("inputs_sha256", {}).get("mapping")
            or inputs.get("domain") != digest(loan_knowledge.DOMAIN)
            or not isinstance(inputs.get("clauses"), list)
            or not inputs["clauses"]
        ):
            raise ValueError("Evidence and knowledge provenance differ")
        ranking = graph.get("creation_ranking")
        if ranking or graph.get("encoder"):
            expected = {
                "model": loan_encoder.MODEL,
                "revision": loan_encoder.REVISION,
                "sha256": loan_encoder.FILES,
            }
            activities = set(read(args.kg)["activities"])
            if (
                not isinstance(ranking, list)
                or not ranking
                or graph.get("encoder") != expected
                or len(ranking) != len(activities)
                or any(
                    not isinstance(r, dict)
                    or not isinstance(r.get("activity"), str)
                    or type(r.get("cosine")) not in (float, int)
                    or not math.isfinite(r["cosine"])
                    or abs(r["cosine"]) > 1.000001
                    for r in ranking
                )
                or {r["activity"] for r in ranking} != activities
            ):
                raise ValueError(
                    "Missing or invalid MiniLM provenance. Rebuild the knowledge graph."
                )
    result = study(
        read_context_graphs(args.context_graph),
        args.seed,
        args.stress,
        ranking,
        timing=True,
    )
    result["context_sha256"] = manifest["output_sha256"]
    result["knowledge_sha256"] = source["output_sha256"] if source else None
    result["encoder"] = graph["encoder"] if ranking else None
    write(args.out, result)


def experiment(args):
    """Run the selected methods using identical inputs and write an index on success."""
    from itertools import combinations

    if len(set(args.modes)) != len(args.modes):
        raise ValueError("Duplicate experiment mode")
    directory = args.out
    if directory.exists():
        raise ValueError("Use a new experiment output directory")
    for path in (
        args.kg,
        args.events,
        args.mapping,
        args.scope,
        args.event_links,
        args.supplement,
        args.labels,
        args.component_reviews,
        args.controls,
        args.evidence_labels,
        args.knowledge,
    ):
        if path and not path.is_file():
            raise FileNotFoundError(path)
    loan_observations.controls(read(args.controls))
    if args.knowledge:
        kg = read(args.kg)
        read_knowledge(
            args, loan.rule_catalog(kg["policy"], kg.get("rule_catalog"), args.clauses)
        )
    uses_llm = any(mode != "expert" for mode in args.modes)
    if uses_llm and args.cache.resolve().is_relative_to(directory.resolve()):
        raise ValueError(
            "Keep the shared LLM cache outside the experiment output directory"
        )
    directory.mkdir(parents=True, exist_ok=False)

    def options(**updates):
        return argparse.Namespace(**{**vars(args), **updates})

    export_inventory(options(out=directory / "inventory.json"))
    compiled = args.knowledge or directory / "knowledge.json"
    if not args.knowledge:
        compile_knowledge(options(out=compiled))
    export_context(options(out=directory / "context.jsonl"))
    retrieval_study(
        options(
            context_graph=directory / "context.jsonl",
            out=directory / "retrieval.json",
            knowledge=compiled,
        )
    )
    for mode in args.modes:
        bundle = directory / f"{mode}.rules.json"
        result = directory / f"{mode}.jsonl"
        rules_command(options(mode=mode, out=bundle))
        check(
            options(
                rules=bundle,
                context_graph=directory / "context.jsonl",
                knowledge=compiled,
                encoder=None,
                dossiers=directory / f"{mode}.cases.jsonl",
                supplement=None,
                event_links=None,
                out=result,
            )
        )
        export_review(
            options(candidate=result, clause=None, out=directory / f"{mode}.review.csv")
        )
        if args.labels:
            score(options(candidate=result, out=directory / f"{mode}.score.json"))
        if args.evidence_labels:
            score_evidence(
                options(candidate=result, out=directory / f"{mode}.evidence-score.json")
            )
    for first, second in combinations(args.modes, 2):
        compare(
            options(
                reference=directory / f"{first}.jsonl",
                candidate=directory / f"{second}.jsonl",
                out=directory / f"{first}_vs_{second}.json",
            )
        )
    write(
        directory / "experiment.json",
        {
            "modes": args.modes,
            "model": args.model if uses_llm else None,
            "labels_sha256": digest(args.labels) if args.labels else None,
            "outputs_sha256": {
                p.name: digest(p) for p in sorted(directory.iterdir()) if p.is_file()
            },
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="BPIC2017 / Directive 2008/48/EC evidence-aware conformance"
    )
    cmds = parser.add_subparsers(dest="command", required=True)
    from scripts import loan_benchmark

    loan_benchmark.register(cmds)
    from scripts import loan_preflight

    loan_preflight.register(cmds)
    p = cmds.add_parser("prepare")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--chunks", type=Path)
    source.add_argument(
        "--pdf", type=Path, default=ARCHIVE / "datasets/directive_2008_48_EC.pdf"
    )
    p.add_argument(
        "--schema", type=Path, default=ARCHIVE / "data/processed/process_schema.json"
    )
    p.add_argument(
        "--extra-activity",
        action="append",
        default=[],
        help="Documentary evidence channel to add to the KG activity vocabulary (repeatable)",
    )
    p.add_argument(
        "--catalog",
        type=Path,
        help="Reference components to bind to source clauses in this KG",
    )
    p.set_defaults(handler=prepare)
    g = cmds.add_parser("rules")
    g.add_argument(
        "--mode",
        choices=["expert", "graph", "text"],
        default="expert",
        help="Default: local catalog rules (expert). Select text or graph for LLM proposals.",
    )
    run = cmds.add_parser(
        "experiment", help="Run conformance, review, comparisons and optional scoring"
    )
    run.add_argument(
        "--modes",
        nargs="+",
        choices=["expert", "text", "graph"],
        default=["expert"],
        help="Default: expert only, fully local. Include text or graph to compare LLM proposals.",
    )
    run.add_argument("--labels", type=Path)
    run.add_argument("--evidence-labels", type=Path)
    evidence = cmds.add_parser(
        "score-evidence",
        help="Score retrieval against independently reviewed event IDs",
    )
    evidence.add_argument("--candidate", type=Path, required=True)
    evidence.add_argument("--context-graph", type=Path)
    evidence.add_argument("--evidence-labels", type=Path, required=True)
    evidence.set_defaults(handler=score_evidence)
    run.add_argument(
        "--kg", type=Path, default=ROOT / "data/processed/loan_policy_2008_48.json"
    )
    run.set_defaults(handler=experiment)
    study = cmds.add_parser(
        "retrieval", help="Compare case, SQL and graph retrieval on recorded offer IDs"
    )
    study.add_argument("--context-graph", type=Path, required=True)
    study.add_argument("--knowledge", type=Path)
    study.add_argument(
        "--kg", type=Path, default=ROOT / "data/processed/loan_policy_2008_48.json"
    )
    study.set_defaults(handler=retrieval_study)
    case = cmds.add_parser(
        "case", help="Render one application as an offline review report"
    )
    case.add_argument("--case-id", required=True)
    case.add_argument("--candidate", type=Path, required=True)
    case.add_argument("--cases", type=Path)
    case.set_defaults(handler=case_report)
    for sub in (study, run):
        sub.add_argument(
            "--stress",
            action="store_true",
            help="Include E1-E11 perturbations on copies",
        )
        sub.add_argument("--seed", default="loan-evidence-v1")
    for sub in (g, run):
        sub.add_argument(
            "--clauses",
            nargs="+",
            help="Restrict to named executable clauses in this KG",
        )
        sub.add_argument("--model", default="openai/gpt-oss-120b")
        sub.add_argument("--base-url", default="https://api.groq.com/openai/v1")
        sub.add_argument("--key-var", default="GROQ_API_KEY")
        sub.add_argument(
            "--cache", type=Path, default=ROOT / "results/loan/llm_cache.json"
        )
    g.set_defaults(handler=rules_command)
    knowledge = cmds.add_parser(
        "knowledge",
        help="Build the offline legal/domain graph and optional semantic ranking",
    )
    knowledge.add_argument(
        "--kg", type=Path, default=ROOT / "data/processed/loan_policy_2008_48.json"
    )
    knowledge.add_argument("--clauses", nargs="+")
    knowledge.add_argument("--encoder", type=Path)
    knowledge.set_defaults(handler=compile_knowledge)
    c = cmds.add_parser("check")
    c.add_argument("--rules", type=Path, required=True)
    c.add_argument(
        "--dossiers",
        type=Path,
        help="Write one reviewer dossier per application (JSONL)",
    )
    for sub in (c, run):
        sub.add_argument("--controls", type=Path, default=DEFAULT_CONTROLS)
        retrieval = sub.add_mutually_exclusive_group()
        retrieval.add_argument(
            "--encoder",
            type=Path,
            help="Directory with pinned local MiniLM files for ranking hints",
        )
        retrieval.add_argument(
            "--knowledge", type=Path, help="Verified offline knowledge JSON"
        )
        sub.add_argument("--scope", type=Path)
        sub.add_argument(
            "--observed-until",
            help="Documented extraction cutoff, ISO timestamp with offset",
        )
    c.set_defaults(handler=check)
    ctx = cmds.add_parser("context")
    ctx.set_defaults(handler=export_context)
    inv = cmds.add_parser(
        "inventory",
        help="Audit source coverage, evidence requirements and executable components",
    )
    inv.set_defaults(handler=export_inventory)
    annotation = cmds.add_parser(
        "annotation", help="Sample complete applications for prediction-blind labelling"
    )
    annotation.add_argument(
        "--size", type=int, required=True, help="Number of applications"
    )
    annotation.add_argument("--seed", default="0")
    annotation.add_argument(
        "--exclude-protocol",
        type=Path,
        help="Exclude every application in a previous blind packet",
    )
    annotation.add_argument("--clauses", nargs="+")
    annotation.set_defaults(handler=annotation_packet)
    for sub in (inv, run):
        sub.add_argument(
            "--component-reviews",
            type=Path,
            help="Source-bound clause annotations and review provenance",
        )
    for sub in (c, ctx, run, annotation):
        sub.add_argument(
            "--supplement",
            type=Path,
            help="CSV of additional offer-specific documentary events",
        )
        sub.add_argument(
            "--event-links",
            type=Path,
            help="Reviewed case_id,event_id,offer_id,basis CSV",
        )
        log_input = sub.add_mutually_exclusive_group() if sub is c else sub
        if sub is c:
            log_input.add_argument(
                "--context-graph",
                type=Path,
                help="Previously built application KG (JSONL with manifest)",
            )
        log_input.add_argument(
            "--events",
            type=Path,
            default=ARCHIVE / "data/interim/bpic2017_events.parquet",
        )
    for sub in (g, c, inv, annotation):
        sub.add_argument("--kg", type=Path, required=True)
    for sub in (g, c, ctx, run, inv, knowledge):
        sub.add_argument("--mapping", type=Path, default=DEFAULT_MAP)
    e = cmds.add_parser("compare")
    e.add_argument("--reference", type=Path, required=True)
    e.add_argument("--candidate", type=Path, required=True)
    e.set_defaults(handler=compare)
    s = cmds.add_parser("score")
    s.add_argument("--labels", type=Path, required=True)
    s.add_argument("--candidate", type=Path, required=True)
    s.set_defaults(handler=score)
    review = cmds.add_parser("review", help="Export evidence for human review")
    review.add_argument("--candidate", type=Path, required=True)
    review.add_argument("--clause")
    review.set_defaults(handler=export_review)
    for sub in (
        p,
        g,
        c,
        e,
        ctx,
        s,
        review,
        run,
        inv,
        annotation,
        study,
        case,
        evidence,
        knowledge,
    ):
        sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "preflight":
        return loan_preflight.run(args)
    if args.command == "benchmark":
        return loan_benchmark.run(args)
    input_paths = [
        v.resolve()
        for k, v in vars(args).items()
        if isinstance(v, Path) and k not in ("out", "dossiers")
    ]
    output_paths = {args.out.resolve()}
    if args.command in ("check", "context", "knowledge"):
        output_paths.add(
            args.out.with_suffix(args.out.suffix + ".manifest.json").resolve()
        )
    for name in ("candidate", "reference", "context_graph", "knowledge"):
        if path := getattr(args, name, None):
            input_paths.append(
                path.with_suffix(path.suffix + ".manifest.json").resolve()
            )
    if dossier_path := getattr(args, "dossiers", None):
        if dossier_path.resolve() in output_paths:
            parser.error("--dossiers must differ from the output and manifest")
        output_paths.add(dossier_path.resolve())
    if output_paths.intersection(input_paths):
        parser.error("--out and --dossiers must differ from the input files and cache")
    args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
