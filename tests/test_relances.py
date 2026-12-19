"""Relances de paiement automatiques : modèles, lots, file humaine réduite aux mises en demeure. Sans réseau."""
import asyncio
from datetime import datetime, timedelta

import pytest

from backend import config, outbox
from backend.api import cockpit, relances


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setattr(relances, "_ETAT", {"dernier_lot": None, "derniere_erreur": None})
    monkeypatch.setattr(relances, "_ACTIVITE", {"derniere": None})
    monkeypatch.delenv("EMAIL_MAX_JOUR", raising=False)
    monkeypatch.delenv("RELANCE_AUTO", raising=False)


@pytest.fixture
def smtp_ok(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://demo:pw@smtp.example.org:587")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _par_palier(palier):
    return next(a for a in relances.en_attente() if cockpit._palier(a) == palier)


@pytest.mark.parametrize("palier", ["courtois", "rappel", "appel"])
def test_message_uses_engine_figures_only(palier):
    a = _par_palier(palier)
    objet, corps = relances.message(a)
    assert a.sources["facture"] in objet and a.sources["facture"] in corps
    assert cockpit._eur(a.montant_eur) in corps and cockpit._date(a.echeance) in corps
    assert "L441-10" not in corps and "recovery fee" not in corps  # mentions réservées à la mise en demeure
    assert corps.startswith("Hello,") and corps.endswith("Brévane")


def test_formal_notice_is_automatic_with_legal_mentions():
    a = _par_palier("mise_en_demeure")
    objet, corps = relances.message(a)
    assert objet.startswith("Formal notice") and "8 days" in corps
    assert "€40.00" in corps and "L441-10" in corps and cockpit._eur(a.montant_eur) in corps


def test_human_queue_is_empty_when_automatic(client):
    assert client.get("/api/actions?file=recouvrement&limit=500").json() == []
    q = next(x for x in client.get("/api/queues").json() if x["file"] == "recouvrement")
    assert q["nb"] == 0 and q["auto"] > 0


def test_switch_off_brings_reminders_back_to_the_queue(client, monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "0")
    acts = client.get("/api/actions?file=recouvrement&limit=500").json()
    assert any("formal notice" not in a["raison"] for a in acts)
    assert next(x for x in client.get("/api/queues").json() if x["file"] == "recouvrement")["auto"] == 0


def test_batch_sends_and_marks_actions(smtp_ok):
    avant = len(relances.en_attente())
    envoyes = asyncio.run(relances.lancer_lot(3))
    assert len(envoyes) == 3 and all(m.livre and m.auto for m in envoyes) and len(smtp_ok) == 3
    assert len(relances.en_attente()) == avant - 3
    assert all(cockpit._STATE[m.action_id]["statut"] == "envoye" for m in envoyes)


def test_failed_send_stops_batch_and_keeps_action(monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "")
    premier = relances.en_attente()[0]
    envoyes = asyncio.run(relances.lancer_lot(5))
    assert len(envoyes) == 1 and not envoyes[0].livre
    assert relances._ETAT["derniere_erreur"] and premier.id not in cockpit._STATE
    assert relances.en_attente()[0].id == premier.id


def test_status_endpoint(client, smtp_ok):
    asyncio.run(relances.lancer_lot(2))
    e = client.get("/api/relances/auto").json()
    assert e["actif"] is True and e["envoyees"] == 2 and e["en_attente"] > 0 and e["derniere_erreur"] is None


def test_no_batch_while_nobody_uses_the_app():
    assert relances.prochain_lot() is None
    relances.signaler_activite()
    assert relances.prochain_lot() is not None
    relances._ACTIVITE["derniere"] -= relances.EN_USAGE + timedelta(minutes=1)
    assert relances.prochain_lot() is None


def test_next_batch_waits_for_the_interval_after_the_last_one():
    relances.signaler_activite()
    relances._ETAT["dernier_lot"] = datetime.now()
    assert relances.prochain_lot() - relances._ETAT["dernier_lot"] == relances._intervalle()


def test_only_the_app_page_counts_as_activity(client):
    client.get("/api/relances/auto")  # robot, webhook, health check, lien ouvert à la main
    assert relances._ACTIVITE["derniere"] is None
    client.get("/api/relances/auto", headers={"Sec-Fetch-Site": "same-origin"})  # fetch de la page de l'app
    assert relances._ACTIVITE["derniere"] is not None


def _tourner(boucle_s: float = 0.05):
    async def run():
        t = asyncio.create_task(relances.boucle(premier_lot_s=0, tic_s=0.01))
        await asyncio.sleep(boucle_s)
        t.cancel()
    asyncio.run(run())


def test_loop_sends_nothing_when_the_app_is_closed(smtp_ok):
    _tourner()
    assert smtp_ok == [] and relances._ETAT["dernier_lot"] is None


def test_loop_sends_one_batch_while_the_app_is_open(smtp_ok, monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO_LOT", "3")
    relances.signaler_activite()
    _tourner()
    assert len(smtp_ok) == 3  # un seul lot : le suivant attend l'intervalle


def test_daily_cap_stops_the_batch_without_calling_the_api(smtp_ok, monkeypatch):
    monkeypatch.setenv("EMAIL_MAX_JOUR", "2")
    assert len(asyncio.run(relances.lancer_lot(5))) == 2 and len(smtp_ok) == 2
    assert asyncio.run(relances.lancer_lot(5)) == [] and len(smtp_ok) == 2
    assert "cap" in relances._ETAT["derniere_erreur"]


# ------------------------------------------------------------------ renouvellements et relances de devis

def test_renewal_message_uses_contract_figures():
    a = relances.en_attente("renouvellements")[0]
    objet, corps = relances.message(a)
    assert a.sources["contrat"] in objet and a.sources["formule"] in objet
    assert cockpit._eur(a.montant_eur) + " excl. VAT" in corps and cockpit._date(a.echeance) in corps
    assert "L441-10" not in corps and corps.endswith("Brévane")


def test_renewal_recommends_confort_without_inventing_a_price():
    a = next(x for x in relances.en_attente("renouvellements") if x.sources.get("formule_recommandee"))
    _, corps = relances.message(a)
    assert "Confort plan" in corps
    assert corps.count("€") == 1  # un seul montant : le prix du contrat actuel


def test_renewals_wait_for_their_send_date():
    for a in relances.en_attente("renouvellements"):
        assert relances.envoi_le(a) <= config.TODAY
    plan = relances.planifies("renouvellements")
    assert plan and all(relances.envoi_le(a) > config.TODAY for a in plan)


def test_quote_followups_come_from_pending_quotes():
    acts = relances.en_attente("relances")
    assert acts and all(a.id.startswith("rel-") for a in acts)
    a = next(x for x in acts if x.sources["valable_jusqu_au"] >= config.TODAY.isoformat())
    objet, corps = relances.message(a)
    assert a.sources["devis"] in objet and "valid until" in corps and cockpit._eur(a.montant_eur) in corps
    expire = next(x for x in acts if x.sources["valable_jusqu_au"] < config.TODAY.isoformat())
    assert "updated quote" in relances.message(expire)[1]
    assert relances.planifies("relances")  # envoyés il y a moins de 7 jours : relancés plus tard


def test_batch_takes_turns_between_queues(smtp_ok):
    envoyes = asyncio.run(relances.lancer_lot(4))
    assert {m.action_id.split("-")[0] for m in envoyes} == {"dev", "rec", "ren", "rel"}


def test_auto_queues_hidden_from_human_queue_but_listed_with_status(client, smtp_ok):
    for f in ("renouvellements", "relances"):
        assert client.get(f"/api/actions?file={f}&limit=500").json() == []
    envoye = next(m for m in asyncio.run(relances.lancer_lot(4)) if m.action_id.startswith("ren-"))
    tout = client.get("/api/actions?file=renouvellements&statut=tout&limit=500").json()
    assert tout[0]["id"] == envoye.action_id and tout[0]["statut"] == "envoye"
    q = next(x for x in client.get("/api/queues").json() if x["file"] == "renouvellements")
    assert q["automatique"] and q["nb"] == 0 and q["total"] == len(tout)


def test_rules_preview_the_exact_message(client):
    a = relances.en_attente("relances")[0]
    r = client.get(f"/api/actions/{a.id}/rules").json()
    objet, corps = relances.message(a)
    assert r["automatique"] and r["auto"]["objet"] == objet and r["auto"]["corps"] == corps
    assert r["validation_requise"] is None


def test_status_endpoint_by_queue(client, smtp_ok):
    asyncio.run(relances.lancer_lot(4))
    f = client.get("/api/relances/auto").json()["files"]
    assert all(f[x]["envoyees"] == 1 for x in ("devis", "recouvrement", "renouvellements", "relances"))
    assert f["renouvellements"]["planifiees"] > 0 and f["renouvellements"]["prochaine_date"]


# ------------------------------------------------------------------ devis : ADV automatique, IA après validation

def _devis_ia(data):
    from backend.engine import quotes
    q = quotes.price_quote(data, "CLI-10008", "reparation", config.TODAY, "EQ-100045", ["CONDO-UNI-142"], 1.0)
    return quotes.save_quote(q)


@pytest.fixture
def quotes_store(monkeypatch):
    from backend.engine import quotes
    monkeypatch.setattr(quotes, "QUOTES", {})
    monkeypatch.setattr(config, "PUBLIC_URL", "https://brevane.example")


def test_adv_quotes_go_out_on_their_own(smtp_ok):
    a = relances.en_attente("devis")[0]
    objet, corps = relances.message(a)
    assert a.sources["devis"] in objet and cockpit._eur(a.montant_eur) + " excl. VAT" in corps
    assert "valid for 30 days" in corps


def test_ai_quote_is_not_automatic_and_needs_a_name(client, smtp_ok, data, quotes_store):
    q = _devis_ia(data)
    aid = f"dev-{q.id}"
    assert aid not in [a.id for a in relances.en_attente("devis")]
    humain = client.get("/api/actions?file=devis&limit=500").json()
    assert [a["id"] for a in humain] == [aid] and humain[0]["auto"] is False
    r = client.get(f"/api/actions/{aid}/rules").json()
    assert r["validation_requise"] == "quote prepared by the AI" and q.id in r["modele"]
    assert cockpit._eur(q.total_ht) in r["modele"]
    assert client.post(f"/api/actions/{aid}/send", json={}).status_code == 409
    assert not smtp_ok


def test_validating_an_ai_quote_sends_it_with_the_acceptance_link(client, smtp_ok, data, quotes_store):
    from backend.engine import quotes
    q = _devis_ia(data)
    m = client.post(f"/api/actions/dev-{q.id}/send", json={"valide_par": "Mme Martin"}).json()
    assert m["livre"] is True and f"https://brevane.example/devis/{q.id}" in m["corps"]
    assert cockpit._eur(q.total_ht) in m["corps"] and quotes.get_quote(q.id).statut == "envoye"
