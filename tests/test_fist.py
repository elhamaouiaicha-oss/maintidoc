from ranking.fist import catalog, descriptors, source
import pytest


def test_manifest():
    rows = catalog()
    assert 30<=len(rows)<=50 and len({r["family"] for r in rows})>=2
    assert all(r["url"].startswith("https://www.usbr.gov/power/data/fist/") for r in rows)
    assert all(r["pages"]>0 and len(r["sha256"])==64 for r in rows)


def test_bad_source():
    with pytest.raises(ValueError):
        source(dict(url="https://example.org/file.pdf",sha256="0"*64))


def test_descriptors():
    pages = [(1,"Motor winding insulation"),(2,"Temperature measurement")]
    first,second = descriptors("Maintenance",pages)
    assert "insulation" in first and "temperature" in second


def test_page_lookup(monkeypatch):
    from maintidoc import manual_search as ms
    from types import SimpleNamespace
    class Conn:
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def execute(self,sql,params):
            assert params==("test %","doc",["public"],"test %")
            assert "ANY(%s)" in sql and "test %" not in sql
            return SimpleNamespace(fetchall=lambda:[])
    monkeypatch.setattr(ms.db,"connect",Conn)
    monkeypatch.setattr(ms.access,"roles",lambda:["public"])
    assert ms.lookup("doc"," test   % ")==[]
    assert ms.lookup(None,"test")==[]
