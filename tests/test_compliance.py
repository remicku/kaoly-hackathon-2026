"""Contrôles d'étanchéité à faire et réclamations de garantie."""


def test_leak_checks_due(client):
    c = client.get("/api/controles").json()
    r = c["resume"]
    assert r["nb"] == r["jamais"] + r["en_retard"] > 0 and c["items"]
    assert all(x["statut"] in ("jamais", "en_retard") and x["teq_co2"] > 5 for x in c["items"])
    assert all(x["prix_controle_ht"] == 0 for x in c["items"] if x["sous_contrat"])
    assert r["facturable_eur"] == sum(x["prix_controle_ht"] for x in c["items"] if not x["sous_contrat"]) or r["nb"] > 300


def test_warranty_claims(client):
    g = client.get("/api/garanties").json()
    assert g["resume"]["nb"] == 84 and g["resume"]["en_attente"] == 22
    assert g["items"][0]["statut"] == "pending"
    assert {x["statut"] for x in g["items"]} == {"pending", "accepted", "refused", "refused_late"}
