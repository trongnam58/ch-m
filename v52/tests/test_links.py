import pytest

from v5.experiments.ranking import prefix
from v5.graph import CREATE, CREATED, DEV_SHA, Graph, key
from v5.tests.test_loop import event
from v52.links import benchmark, propose


def test_separate_masks_and_horizons():
    rows = [
        event(CREATE, "o1", 1),
        event(CREATE, "o2", 2),
        event(CREATED, "c", 3, "o1"),
        event(CREATED, "b", 4, "o2"),
    ]
    g = Graph.build(rows, DEV_SHA)
    report = benchmark([g], DEV_SHA)
    assert len(report["levels"]) == 7
    single = report["levels"]["single"]
    assert single["prefix"]["all"]["queries"] == 2
    assert single["retrospective"]["all"]["one"] == 2
    assert single["prefix"]["all"]["multiple"] == 1
    assert single["prefix"]["all"]["methods"]["recent"]["top1"] == 1
    assert single["prefix"]["extra"]["no_gate_recent"]["queries"] == 2
    assert single["retrospective"]["extra"]["symbolic_only"]["top1"] == 2
    assert report["levels"]["5"]["prefix"]["all"]["queries"] == 0
    with pytest.raises(ValueError):
        benchmark([g], key("other"))


def test_no_future_at_query_and_no_truth_argument():
    rows = [event(CREATE, "o1", 1), event(CREATE, "o2", 2), event(CREATED, "c", 3)]
    g = Graph.build(rows, DEV_SHA)
    h = Graph.build(rows + [event(CREATED, "d", 4, "o1")], DEV_SHA)
    assert propose(g, g.one("c")) == propose(prefix(h, h.one("c")), h.one("c"))
    assert propose(h, h.one("c"))[0].feasible == ("o2",)
    assert not propose(g, g.one("c"))[1]["symbolic_only"]


def test_empty_link_population_reported():
    g = Graph.build([event(CREATE, "o1", 1)], DEV_SHA)
    results = benchmark([g], DEV_SHA)
    assert (
        results["eligible"] == 0
        and results["levels"]["50"]["masks"][0]["fraction"] is None
    )
