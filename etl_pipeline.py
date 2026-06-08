"""
============================================================
  Tunisie Telecom — Pipeline ETL (Extract Transform Load)
  Extraction -> Nettoyage -> Transformation -> Chargement
============================================================
  Mise a jour : Ajout export Power BI (Excel multi-feuilles)
               + Vues analytiques enrichies
============================================================
"""

import pandas as pd
import numpy as np
import os
import json
from datetime import datetime

CONFIG = {
    "source_path": "./data/",
    "output_path": "./data/warehouse/",
    "powerbi_path": "./data/powerbi/",
    "db_host": "localhost",
    "db_port": 5432,
    "db_name": "tt_churn_dw",
    "db_user": "tt_admin",
    "db_password": "admin123",
    "log_file": "./logs/etl_run.log",
}

os.makedirs(CONFIG["output_path"], exist_ok=True)
os.makedirs(CONFIG["powerbi_path"], exist_ok=True)
os.makedirs(os.path.dirname(CONFIG["log_file"]), exist_ok=True)


def log(msg, level="INFO"):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level}] {msg}"
    print(line)
    with open(CONFIG["log_file"], "a", encoding="utf-8") as f:
        f.write(line + "\n")


class Extractor:
    TABLES = {
        "clients":    "Clients.csv",
        "churn":      "Churn.csv",
        "services":   "Services.csv",
        "paiements":  "Paiements.csv",
        "support":    "Support.csv",
        "equipements":"Equipements.csv",
        "campagnes":  "Campagnes_Marketing.csv",
    }

    def extract(self):
        log("=== PHASE EXTRACTION ===")
        raw = {}
        total_rows = 0
        for name, filename in self.TABLES.items():
            path = CONFIG["source_path"] + filename
            try:
                df = pd.read_csv(path, encoding="latin-1", low_memory=False)
                raw[name] = df
                total_rows += len(df)
                log(f"  Extrait  [{name}] : {len(df):,} lignes, {df.shape[1]} colonnes")
            except FileNotFoundError:
                log(f"  ERREUR   [{name}] : fichier introuvable -> {path}", "ERROR")
                raise
        log(f"  Total extrait : {total_rows:,} lignes sur {len(self.TABLES)} tables")
        return raw


class Transformer:
    def transform(self, raw: dict) -> dict:
        log("=== PHASE TRANSFORMATION ===")
        transformed = {}
        transformed["dim_client"]    = self._build_dim_client(raw["clients"])
        transformed["dim_service"]   = self._build_dim_service(raw["services"])
        transformed["dim_temps"]     = self._build_dim_temps(raw)
        transformed["dim_motif"]     = self._build_dim_motif(raw["churn"])
        transformed["dim_ville"]     = self._build_dim_ville(raw["clients"])
        transformed["dim_segment"]   = self._build_dim_segment(raw["clients"])
        transformed["fact_churn"]    = self._build_fact_churn(raw, transformed)

        # Vues analytiques enrichies pour Power BI
        transformed["v_kpi_globaux"]           = self._build_v_kpi_globaux(transformed)
        transformed["v_churn_par_segment"]     = self._build_v_churn_par_segment(transformed)
        transformed["v_churn_par_motif"]       = self._build_v_churn_par_motif(transformed)
        transformed["v_tendance_mensuelle"]    = self._build_v_tendance_mensuelle(transformed)
        transformed["v_satisfaction_vs_churn"] = self._build_v_satisfaction_vs_churn(transformed)
        transformed["v_churn_par_ville"]       = self._build_v_churn_par_ville(transformed)
        transformed["v_clients_a_risque"]      = self._build_v_clients_risque(raw, transformed)

        for name, df in transformed.items():
            log(f"  Transforme [{name}] : {len(df):,} lignes")
        return transformed

    def _clean_date(self, s):    return pd.to_datetime(s, errors="coerce")
    def _clean_text(self, s):    return s.astype(str).str.strip().str.title()
    def _clean_amount(self, s):  return pd.to_numeric(s, errors="coerce").fillna(0.0).round(2)

    def _build_dim_client(self, df):
        log("  Building Dim_Client...")
        d = df.copy()
        d["Client_ID"]          = d["Client_ID"].astype(int)
        d["Segment_Client"]     = self._clean_text(d["Segment_Client"])
        d["Ville_Client"]       = self._clean_text(d["Ville_Client"])
        d["Nationalite"]        = self._clean_text(d["Nationalite"])
        d["Statut_Actuel"]      = self._clean_text(d["Statut_Actuel"])
        d["Date_Activation"]    = self._clean_date(d["Date_Activation"])
        d["Date_Resiliation"]   = self._clean_date(d["Date_Resiliation"])
        d["duree_abonnement_j"] = (pd.Timestamp("2025-01-01") - d["Date_Activation"]).dt.days.fillna(0).astype(int)
        d["tranche_duree"]      = pd.cut(
            d["duree_abonnement_j"],
            bins=[0, 180, 365, 730, 1825, 99999],
            labels=["0-6m", "6m-1an", "1-2ans", "2-5ans", "5ans+"]
        ).astype(str)
        # FIX: Dim_Client porte Segment_Client et Ville_Client (texte)
        # Segment_ID et Ville_ID seront joints ici aussi pour éviter des FK dans Fact_Churn
        return d[["Client_ID","Segment_Client","Nationalite","Statut_Actuel","Ville_Client",
                   "Date_Activation","Date_Resiliation","duree_abonnement_j","tranche_duree"]].drop_duplicates("Client_ID")

    def _build_dim_service(self, df):
        log("  Building Dim_Service...")
        d = df.copy()
        d["Service_ID"]           = d["Service_ID"].astype(str)
        d["Type_Service"]         = self._clean_text(d["Type_Service"])
        d["Detail_Service"]       = self._clean_text(d["Detail_Service"])
        d["Facture_Mensuelle"]    = self._clean_amount(d["Facture_Mensuelle"])
        d["Utilisation_Mensuelle"]= self._clean_amount(d["Utilisation_Mensuelle"])
        d["Service_Interrompu"]   = d["Service_Interrompu"].apply(
            lambda x: 1 if str(x).strip().upper() in ["TRUE","1","OUI"] else 0)
        d["Date_Souscription"]    = self._clean_date(d["Date_Souscription"])
        return d[["Service_ID","Client_ID","Type_Service","Detail_Service","Facture_Mensuelle",
                   "Utilisation_Mensuelle","Service_Interrompu","Date_Souscription","Type_Consommation"]]

    def _build_dim_temps(self, raw):
        log("  Building Dim_Temps...")
        dates = pd.Series(dtype="datetime64[ns]")
        for df, col in [(raw["churn"],"Date_Churn"),(raw["paiements"],"Date_Paiement"),(raw["clients"],"Date_Activation")]:
            if col in df.columns:
                dates = pd.concat([dates, pd.to_datetime(df[col], errors="coerce")])
        dates = dates.dropna().drop_duplicates().sort_values()
        dim = pd.DataFrame({"date_complete": dates})
        dim["annee"]       = dim["date_complete"].dt.year
        dim["trimestre"]   = dim["date_complete"].dt.quarter
        dim["mois"]        = dim["date_complete"].dt.month
        dim["mois_nom"]    = dim["date_complete"].dt.strftime("%B")
        dim["semaine"]     = dim["date_complete"].dt.isocalendar().week.astype(int)
        dim["jour"]        = dim["date_complete"].dt.day
        dim["jour_semaine"]= dim["date_complete"].dt.day_name()
        dim["est_weekend"] = dim["date_complete"].dt.dayofweek >= 5
        dim["Temps_ID"]    = dim["date_complete"].dt.strftime("%Y%m%d")  # string, aligné avec Fact_Churn
        return dim.reset_index(drop=True)

    def _build_dim_motif(self, df):
        log("  Building Dim_Motif...")
        motifs = df[["Motif_Churn","Impact_Churn"]].drop_duplicates()
        motifs["Motif_ID"] = range(1, len(motifs)+1)
        motifs["categorie_motif"] = motifs["Motif_Churn"].apply(
            lambda x: "Technique"  if "technique" in str(x).lower()
            else "Commercial" if "factur" in str(x).lower()
            else "Reseau"     if "couverture" in str(x).lower()
            else "Service"    if "client" in str(x).lower()
            else "Autre")
        return motifs[["Motif_ID","Motif_Churn","Impact_Churn","categorie_motif"]]

    def _build_dim_ville(self, df):
        log("  Building Dim_Ville...")
        villes = df["Ville_Client"].dropna().unique()
        dim = pd.DataFrame({"Ville_Client": villes})
        dim["Ville_ID"] = range(1, len(dim)+1)
        nord   = ["Tunis","Ariana","Bizerte","Nabeul","Zaghouan","Ben Arous","Manouba"]
        centre = ["Kairouan","Monastir","Mahdia","Sousse","Siliana","Kasserine","Sidi Bouzid"]
        sud    = ["Gabes","Medenine","Sfax","Tataouine","Tozeur","Kebili","Gafsa"]
        dim["region"] = dim["Ville_Client"].apply(
            lambda v: "Nord"   if any(n in str(v) for n in nord)
            else "Centre" if any(c in str(v) for c in centre)
            else "Sud"    if any(s in str(v) for s in sud)
            else "Autre")
        return dim

    def _build_dim_segment(self, df):
        log("  Building Dim_Segment...")
        segs = df[["Segment_Client"]].drop_duplicates()
        segs["Segment_ID"] = range(1, len(segs)+1)
        segs["valeur_strategique"] = segs["Segment_Client"].apply(
            lambda x: "Tres haute" if "vip" in str(x).lower()
            else "Haute"   if "entreprise" in str(x).lower()
            else "Moyenne" if "postpay" in str(x).lower()
            else "Faible")
        return segs

    def _build_fact_churn(self, raw, dims):
        log("  Building Fact_Churn...")
        clients     = raw["clients"].copy()
        churn_df    = raw["churn"].copy()
        paiements   = raw["paiements"].copy()
        services    = raw["services"].copy()
        support     = raw["support"].copy()
        equipements = raw["equipements"].copy()
        campagnes   = raw["campagnes"].copy()

        paiements["Montant_Paye"] = pd.to_numeric(paiements["Montant_Paye"], errors="coerce")
        pay_agg = paiements.groupby("Client_ID").agg(
            nb_transactions=("Montant_Paye","count"),
            revenu_total   =("Montant_Paye","sum"),
            revenu_moyen   =("Montant_Paye","mean"),
        ).reset_index()

        services["Facture_Mensuelle"] = pd.to_numeric(services["Facture_Mensuelle"], errors="coerce")
        svc_agg = services.groupby("Client_ID").agg(
            nb_services   =("Service_ID","count"),
            facture_moy   =("Facture_Mensuelle","mean"),
            nb_interrompus=("Service_Interrompu", lambda x: (x.astype(str).str.upper()=="TRUE").sum()),
        ).reset_index()

        support["Note_Satisfaction"] = pd.to_numeric(support["Note_Satisfaction"], errors="coerce")
        sup_agg = support.groupby("Client_ID").agg(
            nb_interactions =("Support_ID","count"),
            satisfaction_moy=("Note_Satisfaction","mean"),
        ).reset_index()

        eq_agg   = equipements.groupby("Client_ID").agg(nb_equipements=("Equipement_ID","count")).reset_index()
        camp_agg = campagnes.groupby("Client_ID").agg(
            nb_campagnes=("Campagne_ID","count"),
            nb_acceptees=("Reponse_Campagne", lambda x: x.str.contains("accept",case=False,na=False).sum()),
        ).reset_index()

        churn_ids = set(churn_df["Client_ID"].astype(str))
        clients["est_churne"] = clients["Client_ID"].astype(str).isin(churn_ids).astype(int)
        clients["Date_Activation"] = pd.to_datetime(clients["Date_Activation"], errors="coerce")
        clients["duree_j"] = (pd.Timestamp("2025-01-01") - clients["Date_Activation"]).dt.days.fillna(0).astype(int)

        fact = clients[["Client_ID","Segment_Client","Ville_Client","est_churne","duree_j"]].copy()
        for agg_df in [pay_agg, svc_agg, sup_agg, eq_agg, camp_agg]:
            fact = fact.merge(agg_df, on="Client_ID", how="left")

        # FIX: Un client churné peut avoir plusieurs motifs -> dédoublonner en gardant le motif principal
        # (Impact_Churn le plus élevé ou le premier enregistrement)
        if "Impact_Churn" in churn_df.columns:
            churn_df["Impact_Churn"] = pd.to_numeric(churn_df["Impact_Churn"], errors="coerce").fillna(0)
            motif_merge = (churn_df.sort_values("Impact_Churn", ascending=False)
                           .drop_duplicates("Client_ID")[["Client_ID","Motif_Churn","Date_Churn"]])
        else:
            motif_merge = churn_df.drop_duplicates("Client_ID")[["Client_ID","Motif_Churn","Date_Churn"]]
        fact = fact.merge(motif_merge, on="Client_ID", how="left")

        # FIX: Segment_ID et Ville_ID sont portés par Dim_Client -> pas besoin de FK directes dans Fact_Churn
        # Cela évite les chemins ambigus (relations inactives) dans Power BI
        fact = fact.merge(dims["dim_motif"][["Motif_Churn","Motif_ID"]], on="Motif_Churn", how="left")

        fact["Date_Churn"] = pd.to_datetime(fact["Date_Churn"], errors="coerce")
        fact["Temps_ID"]   = fact["Date_Churn"].dt.strftime("%Y%m%d")
        fact["taux_acceptation"] = (fact["nb_acceptees"] / fact["nb_campagnes"].replace(0, np.nan)).fillna(0).round(4)

        fact = fact.drop(columns=["Segment_Client","Ville_Client","Motif_Churn"])
        fact = fact.rename(columns={"duree_j":"duree_abonnement_j"})

        num_cols = fact.select_dtypes(include=[np.number]).columns
        fact[num_cols] = fact[num_cols].fillna(0)
        # FIX: Motif_ID et Temps_ID restent int; Segment_ID/Ville_ID supprimés de la fact
        for col in ["Motif_ID"]:
            fact[col] = pd.to_numeric(fact[col], errors="coerce").fillna(0).astype(int)
        # FIX: Temps_ID = 0 pour les non-churnes (pas de date), conserver comme string pour eviter Σ
        fact["Temps_ID"] = fact["Temps_ID"].fillna("0")
        return fact

    # ── Vues Power BI ──
    def _build_v_kpi_globaux(self, dims):
        fc = dims["fact_churn"]
        total = len(fc); churnes = int(fc["est_churne"].sum())
        return pd.DataFrame([{
            "total_clients":          total,
            "total_churnes":          churnes,
            "clients_actifs":         total - churnes,
            "taux_churn_pct":         round(churnes/total*100,2) if total else 0,
            "revenu_total_tnd":       round(fc["revenu_total"].sum(),2),
            "revenu_moyen_client":    round(fc["revenu_total"].mean(),2),
            "satisfaction_globale":   round(fc["satisfaction_moy"].mean(),2),
            "duree_moy_abonnement_j": round(fc["duree_abonnement_j"].mean(),0),
            "nb_services_moyen":      round(fc["nb_services"].mean(),2),
            "interactions_moy":       round(fc["nb_interactions"].mean(),2),
        }])

    def _build_v_churn_par_segment(self, dims):
        fc  = dims["fact_churn"]
        cli = dims["dim_client"][["Client_ID","Segment_Client"]]
        seg = dims["dim_segment"][["Segment_Client","valeur_strategique"]]
        m   = fc.merge(cli, on="Client_ID", how="left").merge(seg, on="Segment_Client", how="left")
        r   = m.groupby(["Segment_Client","valeur_strategique"]).agg(
            total_clients   =("Client_ID","count"),
            nb_churnes      =("est_churne","sum"),
            revenu_moyen    =("revenu_total","mean"),
            satisfaction_moy=("satisfaction_moy","mean"),
        ).reset_index()
        r["taux_churn_pct"]  = (r["nb_churnes"]/r["total_clients"]*100).round(2)
        r["revenu_moyen"]    = r["revenu_moyen"].round(2)
        r["satisfaction_moy"]= r["satisfaction_moy"].round(2)
        return r.sort_values("taux_churn_pct", ascending=False)

    def _build_v_churn_par_motif(self, dims):
        fc  = dims["fact_churn"][dims["fact_churn"]["est_churne"]==1]
        mot = dims["dim_motif"]
        m   = fc.merge(mot, on="Motif_ID", how="left")
        total = len(fc)
        r = m.groupby(["Motif_Churn","categorie_motif","Impact_Churn"]).agg(
            nb_clients=("Client_ID","count")
        ).reset_index()
        r["pct_du_total_churn"] = (r["nb_clients"]/total*100).round(2)
        return r.sort_values("nb_clients", ascending=False)

    def _build_v_tendance_mensuelle(self, dims):
        fc    = dims["fact_churn"].copy()
        temps = dims["dim_temps"][["Temps_ID","annee","mois","mois_nom"]]
        m     = fc.merge(temps, on="Temps_ID", how="left")
        m     = m[m["annee"] > 0]
        r = m.groupby(["annee","mois","mois_nom"]).agg(
            clients_actifs=("Client_ID","count"),
            nb_churnes    =("est_churne","sum"),
            revenu_mensuel=("revenu_total","sum"),
        ).reset_index()
        r["taux_churn_pct"] = (r["nb_churnes"]/r["clients_actifs"].replace(0,np.nan)*100).round(2).fillna(0)
        r["revenu_mensuel"] = r["revenu_mensuel"].round(2)
        r["periode"]        = r["annee"].astype(str)+"-"+r["mois"].astype(str).str.zfill(2)
        return r.sort_values(["annee","mois"])

    def _build_v_satisfaction_vs_churn(self, dims):
        fc = dims["fact_churn"].copy()
        fc = fc[fc["satisfaction_moy"] > 0]
        fc["tranche_satisfaction"] = pd.cut(
            fc["satisfaction_moy"],
            bins=[0,2,3,4,5],
            labels=["Tres insatisfait (1-2)","Insatisfait (2-3)","Neutre (3-4)","Satisfait (4-5)"]
        )
        r = fc.groupby("tranche_satisfaction", observed=True).agg(
            nb_clients  =("Client_ID","count"),
            nb_churnes  =("est_churne","sum"),
            revenu_moyen=("revenu_total","mean"),
        ).reset_index()
        r["taux_churn_pct"] = (r["nb_churnes"]/r["nb_clients"]*100).round(2)
        r["revenu_moyen"]   = r["revenu_moyen"].round(2)
        return r

    def _build_v_churn_par_ville(self, dims):
        fc  = dims["fact_churn"]
        cli = dims["dim_client"][["Client_ID","Ville_Client"]]
        vil = dims["dim_ville"][["Ville_Client","region"]]
        m   = fc.merge(cli, on="Client_ID", how="left").merge(vil, on="Ville_Client", how="left")
        r   = m.groupby(["Ville_Client","region"]).agg(
            total_clients   =("Client_ID","count"),
            nb_churnes      =("est_churne","sum"),
            revenu_moyen    =("revenu_total","mean"),
            satisfaction_moy=("satisfaction_moy","mean"),
        ).reset_index()
        r["taux_churn_pct"]   = (r["nb_churnes"]/r["total_clients"]*100).round(2)
        r["revenu_moyen"]     = r["revenu_moyen"].round(2)
        r["satisfaction_moy"] = r["satisfaction_moy"].round(2)
        return r.sort_values("taux_churn_pct", ascending=False)

    def _build_v_clients_risque(self, raw, dims):
        fc     = dims["fact_churn"]
        actifs = fc[fc["est_churne"]==0].copy()
        cli    = dims["dim_client"][["Client_ID","Ville_Client","Segment_Client"]]
        actifs = actifs.merge(cli, on="Client_ID", how="left")
        actifs["score_risque"] = (
            ((actifs["satisfaction_moy"] < 2.5).astype(int) * 30) +
            ((actifs["nb_interrompus"]   > 0  ).astype(int) * 25) +
            ((actifs["taux_acceptation"] < 0.2).astype(int) * 15) +
            ((actifs["nb_interactions"]  > 5  ).astype(int) * 15) +
            ((actifs["duree_abonnement_j"] < 365).astype(int) * 10) +
            ((actifs["revenu_total"] < actifs["revenu_total"].median()).astype(int) * 5)
        )
        actifs["niveau_risque"] = pd.cut(
            actifs["score_risque"],
            bins=[-1,20,50,75,101],
            labels=["Faible","Modere","Eleve","Critique"]
        ).astype(str)
        cols = ["Client_ID","Segment_Client","Ville_Client","revenu_total","satisfaction_moy",
                "nb_interrompus","nb_interactions","taux_acceptation","duree_abonnement_j",
                "score_risque","niveau_risque"]
        r = actifs[cols].copy()
        r["revenu_total"]      = r["revenu_total"].round(2)
        r["satisfaction_moy"]  = r["satisfaction_moy"].round(2)
        r["taux_acceptation"]  = r["taux_acceptation"].round(4)
        return r.sort_values("score_risque", ascending=False).head(200)


class Loader:
    WAREHOUSE_TABLES = ["dim_temps","dim_client","dim_segment","dim_ville","dim_motif","dim_service","fact_churn"]
    POWERBI_VIEWS = [
        "v_kpi_globaux","v_churn_par_segment","v_churn_par_motif",
        "v_tendance_mensuelle","v_satisfaction_vs_churn","v_churn_par_ville","v_clients_a_risque",
    ]

    def load(self, transformed: dict):
        log("=== PHASE CHARGEMENT ===")
        stats = {}

        for name in self.WAREHOUSE_TABLES + self.POWERBI_VIEWS:
            if name in transformed:
                df = transformed[name]
                out_path = CONFIG["output_path"] + f"{name}.csv"
                df.to_csv(out_path, index=False, encoding="utf-8-sig")
                stats[name] = len(df)
                log(f"  Charge [{name}] -> {out_path} ({len(df):,} lignes)")

        self._export_powerbi_excel(transformed)

        report = {
            "run_date": datetime.now().isoformat(),
            "status": "SUCCESS",
            "tables": stats,
            "total_rows": sum(stats.values()),
        }
        with open(CONFIG["output_path"] + "etl_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        log(f"  Rapport ETL sauvegarde.")
        log(f"  Total charge : {sum(stats.values()):,} lignes sur {len(stats)} tables")
        return report

    def _export_powerbi_excel(self, transformed):
        log("  Generation du classeur Power BI (Excel multi-feuilles)...")
        out_path = CONFIG["powerbi_path"] + "tt_churn_powerbi.xlsx"

        sheets = {
            "Fact_Churn":            "fact_churn",
            "Dim_Client":            "dim_client",
            "Dim_Service":           "dim_service",
            "Dim_Temps":             "dim_temps",
            "Dim_Segment":           "dim_segment",
            "Dim_Ville":             "dim_ville",
            "Dim_Motif":             "dim_motif",
            "KPI_Globaux":           "v_kpi_globaux",
            "Churn_Par_Segment":     "v_churn_par_segment",
            "Churn_Par_Motif":       "v_churn_par_motif",
            "Tendance_Mensuelle":    "v_tendance_mensuelle",
            "Satisfaction_Churn":    "v_satisfaction_vs_churn",
            "Churn_Par_Ville":       "v_churn_par_ville",
            "Clients_A_Risque":      "v_clients_a_risque",
        }

        try:
            with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
                for sheet_name, key in sheets.items():
                    if key in transformed:
                        df = transformed[key].copy()
                        for col in df.select_dtypes(include=["datetime64[ns]"]).columns:
                            df[col] = df[col].astype(str)
                        df.to_excel(writer, sheet_name=sheet_name, index=False)
                        log(f"    Feuille [{sheet_name}] : {len(df):,} lignes")
            log(f"  OK Classeur Power BI genere -> {out_path}")
        except Exception as e:
            log(f"  WARN Erreur generation Excel Power BI : {e}", "WARNING")
            log("       Verifiez que openpyxl est installe : pip install openpyxl", "WARNING")


class ETLPipeline:
    def __init__(self):
        self.extractor   = Extractor()
        self.transformer = Transformer()
        self.loader      = Loader()

    def run(self):
        log("=" * 60)
        log("   TUNISIE TELECOM -- PIPELINE ETL CHURN")
        log("   Demarrage : " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        log("=" * 60)

        t0          = datetime.now()
        raw         = self.extractor.extract()
        transformed = self.transformer.transform(raw)
        report      = self.loader.load(transformed)
        elapsed     = (datetime.now() - t0).total_seconds()

        log(f"\n  OK Pipeline termine en {elapsed:.1f}s")
        log(f"  OK Statut : {report['status']}")
        log(f"  OK Classeur Power BI : ./data/powerbi/tt_churn_powerbi.xlsx")
        return report


if __name__ == "__main__":
    pipeline = ETLPipeline()
    pipeline.run()
