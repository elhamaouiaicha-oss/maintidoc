from types import SimpleNamespace as N
from ranking.chain import supported


def test_supported_reference():
    text = "PAN-05 DEMO-104"
    c = N(document="PAN-05.pdf",page=1,extrait=text)
    a = N(text="DEMO-104 [S1]",citations=[c])
    assert supported(a,c.document,text)
    assert not supported(a,"CV-20.pdf",text)
    a.citations.append(c)
    assert not supported(a,c.document,text)
    a.citations=[c]
    c.page=2
    assert not supported(a,c.document,text)
