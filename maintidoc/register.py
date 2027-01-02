"""Inventaire des manuels déclarés par un administrateur."""
from . import access


def manual_record(source, family, version, confirmed):
    if "admin" not in access.roles():
        raise PermissionError
    if (confirmed is not True or not source.strip() or not version.strip()
            or family.strip().casefold() in ("","autre")):
        raise ValueError("Précisez la provenance, la famille et la version, puis confirmez les droits.")
    return {"manual_source":source.strip(), "declared_by":access.actor.get()}


def inventory(docs):
    if "admin" not in access.roles():
        raise PermissionError
    items = {}
    for doc in docs:
        m = doc["metadata"]
        if (m.get("manual_source") and m.get("declared_by") and not m.get("synthetic")
                and not m.get("reference_only") and doc["n_chunks"]):
            items[doc["doc_id"]] = {"Document":doc["filename"],"Famille":m["family"],
                "Version":m["version"],"Provenance":m["manual_source"],"Accès":m["group"]}
    return list(items.values())


def render(st,docs):
    rows = inventory(docs)
    families = {r["Famille"].strip().casefold() for r in rows}
    st.subheader("Manuels métier")
    st.write(f"{len(rows)} manuels déclarés sur 30 minimum · {len(families)} familles sur 2 minimum")
    st.caption("Seuls les manuels déclarés à l’import avec des passages indexés sont comptés. "
               "Les déclarations de droits restent sous la responsabilité de l’administrateur.")
    if rows:
        st.dataframe(rows,hide_index=True)
