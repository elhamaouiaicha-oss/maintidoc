import json
import pytest
from maintidoc import access, mcp_server as server


def test_cross_equipment(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(access, "STORE", tmp_path / "keys.json")
    access.initialize()
    path = tmp_path / "interventions.json"
    data = {"equipements":{"CONVOYEUR-02":"Convoyeur"},
            "interventions":[{"id":"INT-0117","equipement":"PANNEAU-CMD-03"},
                             {"id":"INT-0131","equipement":"CONVOYEUR-02"}]}
    path.write_text(json.dumps(data))
    for source in ["INT-0117","[int-0117]","INT-9999","INT-0131, INT-0117"]:
        with pytest.raises(ValueError, match="Référence"):
            server.prepare_ticket("CONVOYEUR-02","Test","Test",sources=[source])
    assert not server._tickets()
    draft = server.prepare_ticket("CONVOYEUR-02","Test","Test",sources=["INT-0131"])
    item = server.get_ticket(draft["id"])
    data["interventions"].pop()
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Référence"):
        server.create_ticket(item["id"], access.issue("approve",access.digest(item)))
    cancelled = server.cancel_ticket(item["id"], access.issue("cancel",access.digest(item)))
    assert cancelled["statut"] == "annulé"
    assert server.get_ticket(item["id"])["sources_invalides"] == ["INT-0131"]
