"""Recherche littérale des extraits FIST, en conservant le numéro de page PDF."""
from . import db,access


def lookup(doc_id,term):
    term = " ".join(term.split())
    if not doc_id or not 3 <= len(term) <= 80:
        return []
    with db.connect() as conn:
        return conn.execute("""
            SELECT c.page, substr(c.content,greatest(1,strpos(lower(c.content),lower(%s))-100),350) AS excerpt
            FROM chunks c JOIN documents d ON d.doc_id=c.doc_id
            WHERE d.doc_id=%s AND d.metadata->>'collection'='FIST'
            AND d.metadata->>'group'=ANY(%s) AND strpos(lower(c.content),lower(%s))>0
            ORDER BY c.page LIMIT 10""",(term,doc_id,access.roles(),term)).fetchall()


def render(st,doc_id,meta):
    with st.expander("Retrouver une expression dans ce manuel"):
        st.caption("Recherche dans le texte anglais extrait du PDF, sans génération. Les dix premières pages correspondantes sont affichées.")
        term = st.text_input("Expression en anglais",placeholder="Ex. bearing, insulation, inspection",
                             max_chars=80,key="manual-search-"+doc_id)
        if len(term.strip())>=3:
            rows = lookup(doc_id,term)
            if not rows:
                st.info("Aucun résultat dans les pages indexées.")
            for row in rows:
                st.link_button(f"Page PDF {row['page']}",meta["url"]+f"#page={row['page']}")
                st.text(row["excerpt"])
