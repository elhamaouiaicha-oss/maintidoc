import json
from types import SimpleNamespace
import pytest
from maintidoc import review, access


def test_review(tmp_path,monkeypatch):
    monkeypatch.setattr(review,"settings",SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(access,"roles",lambda:["atelier"])
    rows=[json.loads(line) for line in review.SOURCE.read_text(encoding="utf8").splitlines()]
    assert len(set(map(access.digest,rows)))==len(rows)
    assert all(len(set(c["code"] for c in r["candidates"]))==len(r["candidates"]) for r in rows)
    row=rows[0]
    code=row["candidates"][-1]["code"]
    assert not review.decisions()
    review.save(row,[code],"test",None)
    rec=review.decisions()
    with pytest.raises(ValueError):
        review.save(row,[],"",None)
    items=list(review.export(rows,rec))
    assert len(items)==1
    item=json.loads(items[0])
    assert item["source"]=="synthetic" and item["candidates"][-1]["label"]==1
    assert not list(review.export([{**row,"query":"modification"}],rec))
    review.save(row,[],"aucun",item["review"]["revision"])
    assert not any(c["label"] for c in json.loads(next(review.export(rows,review.decisions())))["candidates"])
    monkeypatch.setattr(access,"roles",lambda:["public"])
    with pytest.raises(PermissionError):
        review.decisions()
    with pytest.raises(PermissionError):
        review.save(row,[],"",None)
    with pytest.raises(PermissionError):
        list(review.export(rows,rec))


def test_progress_ignores_outdated_reviews():
    row = dict(split="train",query="a",candidates=[{},{}])
    val = dict(row,split="val")
    records = {access.digest(row):{}}
    assert review.progress([row,val],records)=={"train":(2,2,0),"val":(0,2,1)}
    assert review.progress([dict(row,query="b"),val],records)["train"]==(0,2,1)
