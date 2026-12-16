import pandas as pd

from src.evaluation import loan_compliance as loan
from src.kg import loan_reasoner as kg


def graph_for(rows):
    frame = pd.DataFrame(
        [
            [
                "app",
                offer,
                activity,
                pd.Timestamp("2016-01-01", tz="UTC") + pd.Timedelta(days=day),
                event,
                "complete",
            ]
            for event, offer, activity, day in rows
        ],
        columns=loan.COLUMNS,
    )
    (graph,) = loan.iter_evidence_graphs(frame, {}, {})
    return graph


def test_offer_projection_and_channel_ablation():
    graph = graph_for(
        [
            ("a", None, "O_Create Offer", 0),
            ("b", None, "O_Create Offer", 0),
            ("ac", "a", "O_Created", 1),
            ("bc", "b", "O_Created", 1),
            ("mail", "a", kg.OFFER_MAIL, 2),
            ("on", "b", kg.OFFER_ONLINE, 2),
            ("accepted", "b", "O_Accepted", 3),
        ]
    )
    result = kg.offer_workflow(graph, ["a", "b"])["offers"]
    checks = result["b"]
    assert checks["R04_offer"][0]["witnesses"][0]["event_id"] == "b"
    for prefix in ("R05", "R07"):
        assert checks[prefix + "_mail"][0]["state"] == "no_linked_witness"
        assert checks[prefix + "_either"][0]["witnesses"][0]["event_id"] == "on"
    assert result["a"]["R07_mail"] == []
    assert kg.offer_workflow({**graph, "offer_workflow_source": None}, ["b"]) is None


def test_unlinked_tied_and_intervening_events():
    graph = graph_for(
        [
            ("a", None, "O_Create Offer", 0),
            ("mid", "a", "O_Returned", 1),
            ("ac", "a", "O_Created", 2),
            ("mail", "a", kg.OFFER_MAIL, 2),
            ("b", None, "O_Create Offer", 0),
            ("midb", "b", "O_Returned", 1),
            ("bc", "b", "O_Created", 2),
            ("unknown", None, kg.OFFER_MAIL, 3),
        ]
    )
    result = kg.offer_workflow(graph, ["a", "b"])
    assert result["unlinked"][0]["event_id"] == "unknown"
    assert result["offers"]["a"]["R04_offer"][0]["state"] == "order_unresolved"
    assert result["offers"]["a"]["R05_mail"][0]["state"] == "order_unresolved"
    assert result["offers"]["b"]["R04_offer"][0]["state"] == "no_matching_predecessor"
    assert result["offers"]["b"]["R05_either"][0]["state"] == "no_linked_witness"
