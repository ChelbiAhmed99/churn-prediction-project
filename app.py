"""
============================================================
  Tunisie Telecom — Application Web Flask
  Dashboard interactif Churn Client
  Route principale + API REST pour les graphiques
============================================================
"""

from flask import Flask, render_template, jsonify, request
import pandas as pd
import numpy as np
import os
import json
from collections import defaultdict, Counter

app = Flask(__name__)
app.config["SECRET_KEY"] = "tt-churn-2025-secret"

# ─────────────────────────────────────────────
# CHARGEMENT DES DONNÉES EN MÉMOIRE
# ─────────────────────────────────────────────

DATA_PATH = "./data/"

def load_all():
    """Charge et met en cache toutes les tables."""
    def r(name):
        return pd.read_csv(DATA_PATH + name + ".csv", encoding="latin-1", low_memory=False)

    data = {
        "clients":     r("Clients"),
        "churn":       r("Churn"),
        "services":    r("Services"),
        "paiements":   r("Paiements"),
        "support":     r("Support"),
        "equipements": r("Equipements"),
        "campagnes":   r("Campagnes_Marketing"),
    }

    # Pré-calculs globaux
    churn_ids = set(data["churn"]["Client_ID"].astype(str))
    data["clients"]["est_churne"] = data["clients"]["Client_ID"].astype(str).isin(churn_ids)
    data["paiements"]["Montant_Paye"] = pd.to_numeric(data["paiements"]["Montant_Paye"], errors="coerce")
    data["support"]["Note_Satisfaction"] = pd.to_numeric(data["support"]["Note_Satisfaction"], errors="coerce")
    data["services"]["Facture_Mensuelle"] = pd.to_numeric(data["services"]["Facture_Mensuelle"], errors="coerce")

    return data

try:
    DATA = load_all()
    print("✓ Données chargées avec succès")
except Exception as e:
    print(f"✗ Erreur chargement données : {e}")
    DATA = {}


# ─────────────────────────────────────────────
# ROUTES PRINCIPALES
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("dashboard.html")

@app.route("/health")
def health():
    return jsonify({"status": "ok", "tables_loaded": len(DATA)})


# ─────────────────────────────────────────────
# API REST — ENDPOINTS
# ─────────────────────────────────────────────

@app.route("/api/kpis")
def api_kpis():
    """Retourne les KPIs globaux."""
    clients = DATA["clients"]
    paiements = DATA["paiements"]
    support = DATA["support"]

    total = len(clients)
    churnes = clients["est_churne"].sum()
    taux = round(churnes / total * 100, 2)
    revenu = round(paiements["Montant_Paye"].sum(), 0)
    satisfaction = round(support["Note_Satisfaction"].mean(), 2)
    interactions = len(support)

    return jsonify({
        "total_clients":     int(total),
        "total_churnes":     int(churnes),
        "taux_churn":        float(taux),
        "revenu_total":      float(revenu),
        "satisfaction_moy":  float(satisfaction),
        "nb_interactions":   int(interactions),
        "nb_services":       len(DATA["services"]),
        "nb_paiements":      len(paiements),
    })


@app.route("/api/churn/par-segment")
def api_churn_par_segment():
    """Taux de churn par segment."""
    clients = DATA["clients"]
    seg_total = clients.groupby("Segment_Client").size()
    seg_churn = clients[clients["est_churne"]].groupby("Segment_Client").size()
    result = []
    for seg in seg_total.index:
        total = int(seg_total[seg])
        ch    = int(seg_churn.get(seg, 0))
        result.append({
            "segment": seg,
            "total":   total,
            "churnes": ch,
            "taux":    round(ch / total * 100, 1)
        })
    result.sort(key=lambda x: -x["taux"])
    return jsonify(result)


@app.route("/api/churn/par-motif")
def api_churn_par_motif():
    """Distribution des motifs de churn."""
    churn = DATA["churn"]
    motifs = churn["Motif_Churn"].value_counts().reset_index()
    motifs.columns = ["motif", "count"]
    return jsonify(motifs.to_dict(orient="records"))


@app.route("/api/churn/par-annee")
def api_churn_par_annee():
    """Évolution annuelle du churn."""
    churn = DATA["churn"].copy()
    churn["annee"] = pd.to_datetime(churn["Date_Churn"], errors="coerce").dt.year
    by_year = churn.groupby("annee").size().reset_index(name="count")
    by_year = by_year.dropna()
    by_year["annee"] = by_year["annee"].astype(int)
    return jsonify(by_year.to_dict(orient="records"))


@app.route("/api/churn/impact")
def api_churn_impact():
    """Distribution des impacts du churn."""
    churn = DATA["churn"]
    impacts = churn["Impact_Churn"].value_counts().reset_index()
    impacts.columns = ["impact", "count"]
    return jsonify(impacts.to_dict(orient="records"))


@app.route("/api/services/types")
def api_services_types():
    """Répartition des types de services."""
    services = DATA["services"]
    types = services["Type_Service"].value_counts().reset_index()
    types.columns = ["type", "count"]
    return jsonify(types.to_dict(orient="records"))


@app.route("/api/paiements/modes")
def api_paiements_modes():
    """Modes de paiement."""
    paiements = DATA["paiements"]
    modes = paiements["Mode_Paiement"].value_counts().reset_index()
    modes.columns = ["mode", "count"]
    return jsonify(modes.to_dict(orient="records"))


@app.route("/api/paiements/mensuels")
def api_paiements_mensuels():
    """Revenus mensuels agrégés."""
    paiements = DATA["paiements"].copy()
    paiements["mois"] = pd.to_datetime(paiements["Date_Paiement"], errors="coerce").dt.to_period("M")
    monthly = paiements.groupby("mois")["Montant_Paye"].sum().reset_index()
    monthly["mois"] = monthly["mois"].astype(str)
    monthly["montant"] = monthly["Montant_Paye"].round(0)
    return jsonify(monthly[["mois","montant"]].to_dict(orient="records"))


@app.route("/api/support/satisfaction")
def api_support_satisfaction():
    """Distribution des notes de satisfaction."""
    support = DATA["support"]
    notes = support["Note_Satisfaction"].value_counts().sort_index().reset_index()
    notes.columns = ["note", "count"]
    notes["note"] = notes["note"].astype(int)
    return jsonify(notes.to_dict(orient="records"))


@app.route("/api/support/canaux")
def api_support_canaux():
    """Répartition des canaux de support."""
    support = DATA["support"]
    canaux = support["Type_Support"].value_counts().reset_index()
    canaux.columns = ["canal", "count"]
    return jsonify(canaux.to_dict(orient="records"))


@app.route("/api/support/problemes")
def api_support_problemes():
    """Problèmes les plus signalés."""
    support = DATA["support"]
    probs = support["Problemes_Signales"].value_counts().reset_index()
    probs.columns = ["probleme", "count"]
    return jsonify(probs.head(10).to_dict(orient="records"))


@app.route("/api/marketing/reponses")
def api_marketing_reponses():
    """Taux de réponse aux campagnes."""
    campagnes = DATA["campagnes"]
    reps = campagnes["Reponse_Campagne"].value_counts().reset_index()
    reps.columns = ["reponse", "count"]
    return jsonify(reps.to_dict(orient="records"))


@app.route("/api/marketing/offres")
def api_marketing_offres():
    """Types d'offres promotionnelles."""
    campagnes = DATA["campagnes"]
    offres = campagnes["Offre_Promotionnelle"].value_counts().reset_index()
    offres.columns = ["offre", "count"]
    return jsonify(offres.to_dict(orient="records"))


@app.route("/api/clients/villes")
def api_clients_villes():
    """Répartition par ville (top 10)."""
    clients = DATA["clients"]
    villes = clients["Ville_Client"].value_counts().head(10).reset_index()
    villes.columns = ["ville", "count"]
    # Ajout churn par ville
    churn_v = clients[clients["est_churne"]].groupby("Ville_Client").size()
    villes["churnes"] = villes["ville"].map(churn_v).fillna(0).astype(int)
    villes["taux_churn"] = (villes["churnes"] / villes["count"] * 100).round(1)
    return jsonify(villes.to_dict(orient="records"))


@app.route("/api/clients/statuts")
def api_clients_statuts():
    """Statuts des clients."""
    clients = DATA["clients"]
    statuts = clients["Statut_Actuel"].value_counts().reset_index()
    statuts.columns = ["statut", "count"]
    return jsonify(statuts.to_dict(orient="records"))


@app.route("/api/clients/risque")
def api_clients_risque():
    """Top clients à risque (non churned, score calculé)."""
    clients = DATA["clients"].copy()
    paiements = DATA["paiements"]
    support = DATA["support"]
    services = DATA["services"]

    retained = clients[~clients["est_churne"]].copy()

    # Revenu moyen par client
    rev = paiements.groupby("Client_ID")["Montant_Paye"].sum()
    retained["revenu"] = retained["Client_ID"].map(rev).fillna(0)

    # Satisfaction moyenne
    sat = support.groupby("Client_ID")["Note_Satisfaction"].mean()
    retained["satisfaction"] = retained["Client_ID"].map(sat).fillna(3)

    # Services interrompus
    svc_int = services[services["Service_Interrompu"] == "TRUE"].groupby("Client_ID").size()
    retained["svc_interrompus"] = retained["Client_ID"].map(svc_int).fillna(0)

    # Score de risque simplifié
    retained["score_risque"] = (
        (retained["satisfaction"] < 2.5).astype(int) * 3 +
        (retained["svc_interrompus"] > 0).astype(int) * 2 +
        (retained["Segment_Client"].isin(["VIP","Prépayé"])).astype(int) * 1
    )

    top = retained.nlargest(20, "score_risque")[[
        "Client_ID", "Segment_Client", "Ville_Client",
        "revenu", "satisfaction", "svc_interrompus", "score_risque"
    ]]
    top["revenu"] = top["revenu"].round(2)
    top["satisfaction"] = top["satisfaction"].round(2)
    return jsonify(top.to_dict(orient="records"))


@app.route("/api/equipements/etats")
def api_equipements_etats():
    """États des équipements."""
    eq = DATA["equipements"]
    etats = eq["Etat_Equipement"].value_counts().reset_index()
    etats.columns = ["etat", "count"]
    return jsonify(etats.to_dict(orient="records"))


# ─────────────────────────────────────────────
# LANCEMENT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
