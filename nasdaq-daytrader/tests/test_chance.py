from datetime import datetime
from types import SimpleNamespace
import pytest
from daytrader import academy, execution, entry, radar, cloud, chance, cloud_db, research_audit
from daytrader.feeds import ET
from daytrader.models import Bar

DAY = '2026-12-18'
ZERO = [0.,0.,0.]
WIN = [.03,.02,.01]


@pytest.mark.parametrize('bad',[0., -1., float("nan"), float("inf"), None, True, "4"])
@pytest.mark.parametrize('minute',[35,40,45])
def test_invalid_interval(bad,minute):
    bars={i:SimpleNamespace(open=100.) for i in range(390)}
    bars[minute].open=bad
    for rev in ["public-v1",execution.REVISION]:
        assert execution.settle(DAY,{"AMD":bars},{"t":30,"revision":rev},"AMD") is None
    assert entry.label({"AMD":bars},30,5,"AMD") is None
    assert academy.returns({"AMD":bars},DAY,"AMD") is None


def test_bad_duplicate_either_order():
    now=datetime(2026,12,18,10,0,tzinfo=ET)
    bar=Bar("AMD",now.replace(hour=9,minute=30),100.,102.,99.,101.,1.)
    bad=Bar("AMD",bar.ts,100.,102.,99.,None,1.)
    for pair in ([bar,bad],[bad,bar],[bar,bar]):
        assert radar.pack({"AMD":pair},1,now)[DAY]["AMD"][0] is None


def test_chance_requires_complete_fixed_horizon_and_stress():
    def score(rows,n=65):return chance.screen(rows,[ZERO]*len(rows),n,63)
    assert score([WIN]*62)["status"]=="waiting"
    assert score([WIN]*63)["status"]=="review"
    assert score([WIN]*63+[None])==score([WIN]*63)
    assert score([None]+[WIN]*62)["status"]=="incomplete"
    assert score([[.02,.01,-.01]]*63)["status"]=="unconfirmed"
    assert score([ZERO]*63)["status"]=="unconfirmed"
    mixed=[WIN]*48+[ZERO]*15
    assert score(mixed,1)["status"]=="review"
    assert score(mixed,65)["status"]=="review"
    assert score(mixed,65)["sign_p"]>.05/65
    small=[-.0005,-.001,-.0015]
    uneven=[WIN]*36+[small]*27
    assert score(uneven,1)["status"]=="review" and score(uneven,1)["sign_p"]>.3
    assert score(uneven,65)["status"]=="unconfirmed"
    assert score([[.9,.8,.7]]*3+[small]*60,1)["status"]=="unconfirmed"
    assert chance.signed_rank([1,2,3])==1/8 and chance.signed_rank([1,-2,3])==3/8
    assert chance.signed_rank([0,0])==1 and chance.signed_rank([-1,-1])==1
    assert chance.TEAM*.04==pytest.approx(.05) and .05/chance.members(64)*64==pytest.approx(.01)
    assert chance.compare_book([[{"status":"done","r":WIN}]],1,1)["status"]=="missing_benchmark"


def test_exposure_matching_and_missing_data():
    plans={str(i):{"calls":{"x":{"action":"AMD"},"y":{"action":"CASH"}}} for i in range(252)}
    results={d:{"market":WIN,"experts":{"x":{"r":WIN},"y":{"r":ZERO}}} for d in plans}
    assert chance.matched(plans,results,["x","y"],65,[])["excess_bp"]==0
    assert chance.matched(plans,results,["x","y"],65,["10"])["status"]=="incomplete"


def test_calendar_and_audit():
    assert cloud.route("auto",datetime(2026,12,25,10,tzinfo=ET))=="training"
    assert cloud.route("auto",datetime(2026,12,24,14,tzinfo=ET))=="training"
    db=cloud_db.connect(":memory:")
    assert research_audit.panel(db)=={}
    cloud_db.put(db,DAY,"b",{"status":"pending","symbol":"AMD","t":30,"run":"older"})
    cloud.settle(db,{},datetime(2026,12,18,11,tzinfo=ET))
    row=cloud_db.logs(db,"b")[DAY][0]
    assert row["rejection"]=="gap_or_duplicate" and row["source"]=="yahoo_1m"


def test_underlying_panel_never_imputes():
    bars={f"2026-11-{i:02}":{"A":{j:SimpleNamespace(open=(100.+i if j==385 else 100.))
          for j in range(5,390,5)}} for i in range(1,21)}
    assert len(research_audit.price_panel(bars)["A"])==20
    del bars["2026-11-01"]["A"][15]
    assert research_audit.price_panel(bars)=={}


def test_vendor_duplicate_including_invalid_is_dropped(monkeypatch):
    from daytrader import data
    import requests
    t=int(datetime(2026,12,18,10,tzinfo=ET).timestamp())
    quote={name:[100,None,101] for name in ("open","high","low","close","volume")}
    result={"timestamp":[t,t,t+60],"indicators":{"quote":[quote]}}
    response=SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"chart":{"result":[result]}})
    monkeypatch.setattr(requests,"get",lambda *a,**kw:response)
    assert [b.open for b in data.fetch_yahoo("AMD")]==[101.]


def test_lucky_look_cannot_be_repeated_until_pass():
    logs=[[{"status":"done","r":WIN,"benchmark":{"r":ZERO}}] for _ in range(63)]
    assert chance.compare_book(logs,100,1)["status"]=="review"
    assert chance.compare_book(logs,100,500)["status"]=="unconfirmed"
    assert chance.compare_book(logs,100,1)["adjusted"]>chance.compare_book(logs,1,1)["adjusted"]
