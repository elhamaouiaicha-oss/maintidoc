import pytest
from maintidoc import register, access


def test_inventory(monkeypatch):
    monkeypatch.setattr(access,"roles",lambda:["admin"])
    with pytest.raises(ValueError):
        register.manual_record("éditeur","panneau","1",False)
    m = register.manual_record("éditeur","panneau","1",True)
    m.update(family="panneau",version="1",group="atelier")
    d = dict(doc_id="1",filename="a.pdf",metadata=m,n_chunks=1)
    assert len(register.inventory([d,d]))==1
    for flag in ["synthetic","reference_only"]:
        assert not register.inventory([dict(d,metadata={**m,flag:True})])
    monkeypatch.setattr(access,"roles",lambda:["atelier"])
    with pytest.raises(PermissionError):
        register.inventory([d])
