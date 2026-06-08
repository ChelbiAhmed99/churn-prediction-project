"""
============================================================
  Tunisie Telecom — Modèle de Prédiction du Churn Client
  Projet de Fin d'Études | Approche Agile SCRUM
============================================================
  Algorithmes : Random Forest, XGBoost, Régression Logistique
  Dataset     : 1 000 clients, 7 tables relationnelles
  Auteur      : Sabrine
============================================================
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns
import warnings
import os

from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.metrics import (
    accuracy_score, classification_report, confusion_matrix,
    roc_auc_score, roc_curve, precision_recall_curve, f1_score
)
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer

warnings.filterwarnings("ignore")
np.random.seed(42)

# ─────────────────────────────────────────────
# 1. CHARGEMENT ET FUSION DES DONNÉES
# ─────────────────────────────────────────────

DATA_PATH = "./data/"

def load_data():
    """Charge et fusionne toutes les tables du dataset Tunisie Telecom."""
    print("=" * 60)
    print("  CHARGEMENT DES DONNÉES — TUNISIE TELECOM")
    print("=" * 60)

    clients    = pd.read_csv(DATA_PATH + "Clients.csv",           encoding="latin-1")
    churn_df   = pd.read_csv(DATA_PATH + "Churn.csv",             encoding="latin-1")
    services   = pd.read_csv(DATA_PATH + "Services.csv",          encoding="latin-1")
    paiements  = pd.read_csv(DATA_PATH + "Paiements.csv",         encoding="latin-1")
    support    = pd.read_csv(DATA_PATH + "Support.csv",           encoding="latin-1")
    equipements= pd.read_csv(DATA_PATH + "Equipements.csv",       encoding="latin-1")
    campagnes  = pd.read_csv(DATA_PATH + "Campagnes_Marketing.csv", encoding="latin-1")

    print(f"  Clients       : {len(clients):,} lignes")
    print(f"  Churn         : {len(churn_df):,} lignes")
    print(f"  Services      : {len(services):,} lignes")
    print(f"  Paiements     : {len(paiements):,} lignes")
    print(f"  Support       : {len(support):,} lignes")
    print(f"  Équipements   : {len(equipements):,} lignes")
    print(f"  Campagnes     : {len(campagnes):,} lignes")
    print()

    return clients, churn_df, services, paiements, support, equipements, campagnes


# ─────────────────────────────────────────────
# 2. FEATURE ENGINEERING
# ─────────────────────────────────────────────

def engineer_features(clients, churn_df, services, paiements, support, equipements, campagnes):
    """Construit la table analytique principale (feature matrix)."""
    print("=" * 60)
    print("  FEATURE ENGINEERING")
    print("=" * 60)

    # Variable cible : 1 = churned, 0 = retained
    churn_ids = set(churn_df["Client_ID"].astype(str))
    clients["churn"] = clients["Client_ID"].astype(str).isin(churn_ids).astype(int)

    df = clients[["Client_ID", "Segment_Client", "Nationalite",
                   "Statut_Actuel", "Ville_Client", "churn"]].copy()
    df["Client_ID"] = df["Client_ID"].astype(str)

    # --- Dates : durée d'abonnement ---
    clients["Date_Activation"] = pd.to_datetime(clients["Date_Activation"], errors="coerce")
    today = pd.Timestamp("2025-01-01")
    clients["duree_abonnement_jours"] = (today - clients["Date_Activation"]).dt.days.fillna(0)
    df = df.merge(clients[["Client_ID", "duree_abonnement_jours"]]
                  .assign(Client_ID=clients["Client_ID"].astype(str)), on="Client_ID", how="left")

    # --- Paiements : revenus, fréquence ---
    paiements["Client_ID"] = paiements["Client_ID"].astype(str)
    paiements["Montant_Paye"] = pd.to_numeric(paiements["Montant_Paye"], errors="coerce")
    pay_agg = paiements.groupby("Client_ID").agg(
        nb_paiements        = ("Montant_Paye", "count"),
        revenu_total        = ("Montant_Paye", "sum"),
        revenu_moyen        = ("Montant_Paye", "mean"),
        ecart_type_paiement = ("Montant_Paye", "std"),
    ).reset_index()
    # Mode de paiement dominant
    mode_pay = (paiements.groupby(["Client_ID", "Mode_Paiement"])
                .size().reset_index(name="n")
                .sort_values("n", ascending=False)
                .drop_duplicates("Client_ID")[["Client_ID", "Mode_Paiement"]]
                .rename(columns={"Mode_Paiement": "mode_paiement_dominant"}))
    pay_agg = pay_agg.merge(mode_pay, on="Client_ID", how="left")
    df = df.merge(pay_agg, on="Client_ID", how="left")

    # --- Services : nombre, types, interruptions ---
    services["Client_ID"] = services["Client_ID"].astype(str)
    services["Facture_Mensuelle"] = pd.to_numeric(services["Facture_Mensuelle"], errors="coerce")
    services["Utilisation_Mensuelle"] = pd.to_numeric(services["Utilisation_Mensuelle"], errors="coerce")
    svc_agg = services.groupby("Client_ID").agg(
        nb_services           = ("Service_ID", "count"),
        facture_mensuelle_moy = ("Facture_Mensuelle", "mean"),
        utilisation_moy       = ("Utilisation_Mensuelle", "mean"),
        nb_services_interrompus = ("Service_Interrompu", lambda x: (x == "TRUE").sum()),
    ).reset_index()
    # Type de service dominant
    type_svc = (services.groupby(["Client_ID", "Type_Service"])
                .size().reset_index(name="n")
                .sort_values("n", ascending=False)
                .drop_duplicates("Client_ID")[["Client_ID", "Type_Service"]]
                .rename(columns={"Type_Service": "type_service_dominant"}))
    svc_agg = svc_agg.merge(type_svc, on="Client_ID", how="left")
    df = df.merge(svc_agg, on="Client_ID", how="left")

    # --- Support : satisfaction, nb interactions ---
    support["Client_ID"] = support["Client_ID"].astype(str)
    support["Note_Satisfaction"] = pd.to_numeric(support["Note_Satisfaction"], errors="coerce")
    sup_agg = support.groupby("Client_ID").agg(
        nb_interactions    = ("Support_ID", "count"),
        satisfaction_moy   = ("Note_Satisfaction", "mean"),
        satisfaction_min   = ("Note_Satisfaction", "min"),
    ).reset_index()
    # Problème dominant signalé
    prob_dom = (support.groupby(["Client_ID", "Problemes_Signales"])
                .size().reset_index(name="n")
                .sort_values("n", ascending=False)
                .drop_duplicates("Client_ID")[["Client_ID", "Problemes_Signales"]]
                .rename(columns={"Problemes_Signales": "probleme_dominant"}))
    sup_agg = sup_agg.merge(prob_dom, on="Client_ID", how="left")
    df = df.merge(sup_agg, on="Client_ID", how="left")

    # --- Équipements : états ---
    equipements["Client_ID"] = equipements["Client_ID"].astype(str)
    eq_agg = equipements.groupby("Client_ID").agg(
        nb_equipements    = ("Equipement_ID", "count"),
        nb_eq_repares     = ("Etat_Equipement", lambda x: (x.str.contains("par", case=False, na=False)).sum()),
        nb_eq_retournes   = ("Etat_Equipement", lambda x: (x.str.contains("tour", case=False, na=False)).sum()),
    ).reset_index()
    df = df.merge(eq_agg, on="Client_ID", how="left")

    # --- Campagnes Marketing ---
    campagnes["Client_ID"] = campagnes["Client_ID"].astype(str)
    camp_agg = campagnes.groupby("Client_ID").agg(
        nb_campagnes        = ("Campagne_ID", "count"),
        nb_offres_acceptees = ("Reponse_Campagne", lambda x: x.str.contains("accept", case=False, na=False).sum()),
    ).reset_index()
    camp_agg["taux_acceptation_camp"] = (
        camp_agg["nb_offres_acceptees"] / camp_agg["nb_campagnes"]
    ).fillna(0)
    df = df.merge(camp_agg, on="Client_ID", how="left")

    # Remplissage des valeurs manquantes
    num_cols = df.select_dtypes(include=[np.number]).columns
    df[num_cols] = df[num_cols].fillna(df[num_cols].median())

    print(f"  Features construites : {df.shape[1] - 2} variables")
    print(f"  Observations         : {len(df):,}")
    print(f"  Taux de churn        : {df['churn'].mean():.1%}")
    print()

    return df


# ─────────────────────────────────────────────
# 3. PRÉPARATION DES DONNÉES POUR ML
# ─────────────────────────────────────────────

def prepare_ml_data(df):
    """Encode les variables catégorielles et divise le dataset."""
    print("=" * 60)
    print("  PRÉPARATION MACHINE LEARNING")
    print("=" * 60)

    feature_cols = [c for c in df.columns if c not in ["Client_ID", "churn"]]
    X = df[feature_cols].copy()
    y = df["churn"].copy()

    # Encodage des variables catégorielles
    cat_cols = X.select_dtypes(include=["object"]).columns
    le_dict = {}
    for col in cat_cols:
        le = LabelEncoder()
        X[col] = le.fit_transform(X[col].astype(str))
        le_dict[col] = le

    print(f"  Variables numériques  : {X.select_dtypes(include=[np.number]).shape[1]}")
    print(f"  Variables encodées    : {len(cat_cols)}")

    # Split train/test 80-20 stratifié
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    print(f"  Train                 : {len(X_train):,} ({len(X_train)/len(X):.0%})")
    print(f"  Test                  : {len(X_test):,}  ({len(X_test)/len(X):.0%})")
    print(f"  Churns dans train     : {y_train.sum()} ({y_train.mean():.1%})")
    print(f"  Churns dans test      : {y_test.sum()} ({y_test.mean():.1%})")
    print()

    return X_train, X_test, y_train, y_test, X.columns.tolist(), le_dict


# ─────────────────────────────────────────────
# 4. ENTRAÎNEMENT DES MODÈLES
# ─────────────────────────────────────────────

def train_models(X_train, y_train):
    """Entraîne les 4 algorithmes et retourne les résultats de cross-validation."""
    print("=" * 60)
    print("  ENTRAÎNEMENT DES MODÈLES")
    print("=" * 60)

    models = {
        "Random Forest": RandomForestClassifier(
            n_estimators=200, max_depth=10, min_samples_split=5,
            class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=150, learning_rate=0.1, max_depth=4,
            random_state=42
        ),
        "Régression Logistique": LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=42, C=1.0
        ),
        "SVM": SVC(
            probability=True, class_weight="balanced",
            kernel="rbf", C=1.0, random_state=42
        ),
    }

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    results = {}

    for name, model in models.items():
        # SVM et Régression Logistique nécessitent scaling
        X_fit = X_train_scaled if name in ["SVM", "Régression Logistique"] else X_train
        scores = cross_val_score(model, X_fit, y_train, cv=cv, scoring="roc_auc", n_jobs=-1)
        model.fit(X_fit, y_train)
        results[name] = {
            "model": model,
            "auc_cv": scores.mean(),
            "auc_std": scores.std(),
            "scaled": name in ["SVM", "Régression Logistique"],
        }
        print(f"  [{name}]  AUC-ROC = {scores.mean():.4f} ± {scores.std():.4f}")

    print()
    return results, scaler


# ─────────────────────────────────────────────
# 5. ÉVALUATION DES MODÈLES
# ─────────────────────────────────────────────

def evaluate_models(results, X_test, y_test, scaler):
    """Évalue tous les modèles sur le jeu de test et affiche les métriques."""
    print("=" * 60)
    print("  ÉVALUATION SUR LE JEU DE TEST")
    print("=" * 60)

    X_test_scaled = scaler.transform(X_test)
    test_results = {}

    for name, info in results.items():
        model = info["model"]
        X_eval = X_test_scaled if info["scaled"] else X_test

        y_pred = model.predict(X_eval)
        y_proba = model.predict_proba(X_eval)[:, 1]

        acc  = accuracy_score(y_test, y_pred)
        auc  = roc_auc_score(y_test, y_proba)
        f1   = f1_score(y_test, y_pred)

        test_results[name] = {
            "accuracy": acc, "auc": auc, "f1": f1,
            "y_pred": y_pred, "y_proba": y_proba,
            "model": model, "scaled": info["scaled"]
        }

        print(f"\n  ── {name} ──")
        print(f"     Accuracy  : {acc:.4f}")
        print(f"     AUC-ROC   : {auc:.4f}")
        print(f"     F1-Score  : {f1:.4f}")
        print(classification_report(y_test, y_pred,
              target_names=["Retenu", "Churné"], digits=4))

    return test_results


# ─────────────────────────────────────────────
# 6. VISUALISATIONS
# ─────────────────────────────────────────────

def plot_results(test_results, X_train, feature_names, output_dir="outputs/"):
    """Génère toutes les visualisations du projet."""
    os.makedirs(output_dir, exist_ok=True)
    colors = {"Random Forest": "#E1251B", "Gradient Boosting": "#D85A30",
              "Régression Logistique": "#378ADD", "SVM": "#1D9E75"}

    # ── Fig 1 : Comparaison AUC-ROC (courbes)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle("Comparaison des Modèles — Tunisie Telecom Churn", fontsize=14, fontweight="bold")

    for name, res in test_results.items():
        fpr, tpr, _ = roc_curve(y_test_global, res["y_proba"])
        axes[0].plot(fpr, tpr, label=f"{name} (AUC={res['auc']:.3f})",
                     color=colors[name], linewidth=2)
    axes[0].plot([0,1],[0,1],"--", color="gray", linewidth=1, alpha=0.6)
    axes[0].set_xlabel("Taux de Faux Positifs")
    axes[0].set_ylabel("Taux de Vrais Positifs")
    axes[0].set_title("Courbes ROC")
    axes[0].legend(fontsize=9)
    axes[0].grid(alpha=0.3)

    # ── Fig 1b : Barres métriques
    names = list(test_results.keys())
    accs  = [test_results[n]["accuracy"] for n in names]
    aucs  = [test_results[n]["auc"]      for n in names]
    f1s   = [test_results[n]["f1"]       for n in names]
    x = np.arange(len(names))
    w = 0.25
    axes[1].bar(x - w, accs, w, label="Accuracy", color="#378ADD", alpha=0.85)
    axes[1].bar(x,     aucs, w, label="AUC-ROC",  color="#E1251B", alpha=0.85)
    axes[1].bar(x + w, f1s,  w, label="F1-Score", color="#1D9E75", alpha=0.85)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([n.replace(" ", "\n") for n in names], fontsize=9)
    axes[1].set_ylim(0.5, 1.0)
    axes[1].set_title("Métriques de Performance")
    axes[1].legend()
    axes[1].grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_dir + "01_comparaison_modeles.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved: 01_comparaison_modeles.png")

    # ── Fig 2 : Matrice de confusion (meilleur modèle)
    best_name = max(test_results, key=lambda n: test_results[n]["auc"])
    best_pred = test_results[best_name]["y_pred"]
    cm = confusion_matrix(y_test_global, best_pred)

    fig, ax = plt.subplots(figsize=(6, 5))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Reds", ax=ax,
                xticklabels=["Retenu", "Churné"],
                yticklabels=["Retenu", "Churné"],
                linewidths=1, linecolor="white")
    ax.set_xlabel("Prédiction", fontsize=12)
    ax.set_ylabel("Réel", fontsize=12)
    ax.set_title(f"Matrice de Confusion — {best_name}", fontsize=12, fontweight="bold")
    plt.tight_layout()
    plt.savefig(output_dir + "02_matrice_confusion.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved: 02_matrice_confusion.png")

    # ── Fig 3 : Feature Importance (Random Forest)
    if "Random Forest" in test_results:
        rf = test_results["Random Forest"]["model"]
        importances = pd.Series(rf.feature_importances_, index=feature_names)
        top15 = importances.nlargest(15).sort_values()

        fig, ax = plt.subplots(figsize=(9, 6))
        bars = ax.barh(top15.index, top15.values, color="#E1251B", alpha=0.8, edgecolor="white")
        ax.set_xlabel("Importance relative", fontsize=11)
        ax.set_title("Top 15 Variables Prédictives — Random Forest", fontsize=12, fontweight="bold")
        for bar, val in zip(bars, top15.values):
            ax.text(val + 0.001, bar.get_y() + bar.get_height()/2,
                    f"{val:.3f}", va="center", fontsize=9)
        ax.grid(axis="x", alpha=0.3)
        plt.tight_layout()
        plt.savefig(output_dir + "03_feature_importance.png", dpi=150, bbox_inches="tight")
        plt.close()
        print("  Saved: 03_feature_importance.png")

    print()


# ─────────────────────────────────────────────
# 7. PRÉDICTION SUR NOUVEAUX CLIENTS
# ─────────────────────────────────────────────

def predict_churn_risk(model, scaler, le_dict, feature_names, scaled=False):
    """Prédit le risque de churn pour un nouveau client (exemple démonstratif)."""
    print("=" * 60)
    print("  PRÉDICTION — EXEMPLE CLIENT")
    print("=" * 60)

    # Exemple de nouveau client
    new_client = {
        "Segment_Client": "VIP",
        "Nationalite": "Tunisienne",
        "Statut_Actuel": "Actif",
        "Ville_Client": "Tunis",
        "duree_abonnement_jours": 365,
        "nb_paiements": 8,
        "revenu_total": 420.0,
        "revenu_moyen": 52.5,
        "ecart_type_paiement": 15.0,
        "mode_paiement_dominant": "Espèces",
        "nb_services": 2,
        "facture_mensuelle_moy": 45.0,
        "utilisation_moy": 350.0,
        "nb_services_interrompus": 1,
        "type_service_dominant": "Mobile",
        "nb_interactions": 3,
        "satisfaction_moy": 2.5,
        "satisfaction_min": 1.0,
        "probleme_dominant": "Problème technique",
        "nb_equipements": 1,
        "nb_eq_repares": 1,
        "nb_eq_retournes": 0,
        "nb_campagnes": 2,
        "nb_offres_acceptees": 0,
        "taux_acceptation_camp": 0.0,
    }

    df_new = pd.DataFrame([new_client])
    # Encoder les catégorielles
    for col, le in le_dict.items():
        if col in df_new.columns:
            val = df_new[col].astype(str).values[0]
            if val in le.classes_:
                df_new[col] = le.transform([val])
            else:
                df_new[col] = 0

    # Aligner les colonnes
    for col in feature_names:
        if col not in df_new.columns:
            df_new[col] = 0
    df_new = df_new[feature_names]
    df_new = df_new.fillna(0)

    X_new = scaler.transform(df_new) if scaled else df_new
    proba = model.predict_proba(X_new)[0][1]
    pred  = "CHURNÉ" if proba > 0.5 else "RETENU"

    print(f"  Segment           : VIP")
    print(f"  Satisfaction moy. : 2.5 / 5")
    print(f"  Services interr.  : 1")
    print()
    print(f"  ► Probabilité de churn  : {proba:.1%}")
    print(f"  ► Prédiction            : {pred}")
    if proba > 0.7:
        print("  ⚠  RISQUE ÉLEVÉ — Action commerciale recommandée")
    elif proba > 0.4:
        print("  ⚡ RISQUE MODÉRÉ — Suivi conseillé")
    else:
        print("  ✓  FAIBLE RISQUE — Client stable")
    print()


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

y_test_global = None

def main():
    global y_test_global

    # 1. Chargement
    clients, churn_df, services, paiements, support, equipements, campagnes = load_data()

    # 2. Feature engineering
    df = engineer_features(clients, churn_df, services, paiements, support, equipements, campagnes)

    # 3. Préparation ML
    X_train, X_test, y_train, y_test, feature_names, le_dict = prepare_ml_data(df)
    y_test_global = y_test

    # 4. Entraînement
    results, scaler = train_models(X_train, y_train)

    # 5. Évaluation
    test_results = evaluate_models(results, X_test, y_test, scaler)

    # 6. Visualisations
    plot_results(test_results, X_train, feature_names)

    # 7. Prédiction exemple
    best_name = max(test_results, key=lambda n: test_results[n]["auc"])
    best_model = test_results[best_name]["model"]
    predict_churn_risk(best_model, scaler, le_dict, feature_names,
                       scaled=test_results[best_name]["scaled"])

    print("=" * 60)
    print("  RÉCAPITULATIF FINAL")
    print("=" * 60)
    for name, res in sorted(test_results.items(), key=lambda x: -x[1]["auc"]):
        print(f"  {name:<25} AUC={res['auc']:.4f}  Acc={res['accuracy']:.4f}  F1={res['f1']:.4f}")
    print()
    print(f"  Meilleur modèle : {best_name}")
    print("  Fichiers générés dans : outputs/")
    print("=" * 60)


if __name__ == "__main__":
    main()
