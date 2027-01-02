import pytest
from maintidoc import access, approval, mcp_server as server


def test_resume_after_restart(tmp_path,monkeypatch):
    monkeypatch.setattr(access,"STORE",tmp_path/"auth.json")
    access.initialize()
    import copy
    store = {}
    monkeypatch.setattr(server,"_tickets",lambda:copy.deepcopy(store))
    monkeypatch.setattr(server,"_ecrire_tickets",lambda items:store.update(items))
    eq = "CONVOYEUR-02"
    assert server.get_equipment_history(equipment_id=eq)["equipement"]==eq
    item = server.prepare_ticket(eq,"Essai","Arrêt")
    ticket = store[item["id"]]
    digest = access.digest(ticket)
    graph,cfg = approval.pending(ticket["id"],digest)
    assert graph.get_state(cfg).next == ("review",)
    token = access.issue("approve",digest)
    approval.pending.cache_clear()
    with pytest.raises(PermissionError):
        server.create_ticket(equipment_id=eq,title="Autre",description="Arrêt",approval_token=token)
    args = dict(equipment_id=eq,title="Essai",description="Arrêt",approval_token=token)
    assert server.create_ticket(**args)["numero"] == server.create_ticket(**args)["numero"]
