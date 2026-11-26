from lab.designs import BY_ID
from lab.run import metrics, run
from world.estate import Estate


def test_same_seed_same_estate():
    a, b = Estate(7), Estate(7)
    assert [(c.id, c.target, sorted(c.blockers)) for c in a.customers] == [(c.id, c.target, sorted(c.blockers)) for c in b.customers]
    assert a.incidents(a.customers[0]) == b.incidents(b.customers[0])
    assert [(c.id, sorted(c.blockers)) for c in Estate(8).customers] != [(c.id, sorted(c.blockers)) for c in a.customers]


def test_every_design_sees_the_same_incidents():
    base, plat = run(11, BY_ID["checklist"]), run(11, BY_ID["platform"])
    for cid in base["engagements"]:
        e1, e2 = base["engagements"][cid], plat["engagements"][cid]
        assert e1.blockers == e2.blockers


def test_the_platform_beats_the_status_quo_on_one_seed():
    b, p = metrics(run(13, BY_ID["checklist"])), metrics(run(13, BY_ID["platform"]))
    assert p["daysToLiveMedian"] < b["daysToLiveMedian"]
    assert p["failedInstallsPerEngagement"] < b["failedInstallsPerEngagement"]
    assert p["falseAlarms"] == 0


def test_checks_cut_wrong_causes():
    u, c = metrics(run(17, BY_ID["rca_unchecked"])), metrics(run(17, BY_ID["platform"]))
    assert c["wrongCauseActedPer100"] < u["wrongCauseActedPer100"]
