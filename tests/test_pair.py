from maintidoc.pair import match


def test_private_pair():
    msg = {"from":{"id":12}, "chat":{"type":"private","id":12}, "text":"/start abc"}
    updates = [{"message":msg}]
    assert match(updates,"/start abc") == "12"
    assert match(updates,"/start other") is None
    msg["chat"]["type"] = "group"
    assert match(updates,"/start abc") is None
