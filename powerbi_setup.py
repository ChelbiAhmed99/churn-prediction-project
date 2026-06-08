"""
============================================================
  Tunisie Telecom -- Script de configuration Power BI
  Verifie l'environnement et guide la connexion Power BI
  a utiliser APRES etl_pipeline.py et load_postgres.py
============================================================
"""

import os
import sys
import subprocess


def check_python_deps():
    print("=== Verification des dependances Python ===")
    deps = {
        "pandas":     "pandas",
        "openpyxl":   "openpyxl",
        "sqlalchemy": "sqlalchemy",
        "psycopg2":   "psycopg2-binary",
    }
    missing = []
    for module, pip_name in deps.items():
        try:
            __import__(module)
            print(f"  OK  {module}")
        except ImportError:
            print(f"  MANQUANT  {module}  (pip install {pip_name})")
            missing.append(pip_name)

    if missing:
        print(f"\nInstallez les dependances manquantes :")
        print(f"  pip install {' '.join(missing)}")
        return False
    return True


def check_output_files():
    print("\n=== Verification des fichiers generes par l'ETL ===")
    warehouse = "./data/warehouse/"
    powerbi   = "./data/powerbi/"

    expected_warehouse = [
        "dim_client.csv","dim_service.csv","dim_temps.csv","dim_segment.csv",
        "dim_ville.csv","dim_motif.csv","fact_churn.csv",
        "v_kpi_globaux.csv","v_churn_par_segment.csv","v_churn_par_motif.csv",
        "v_tendance_mensuelle.csv","v_satisfaction_vs_churn.csv",
        "v_churn_par_ville.csv","v_clients_a_risque.csv",
    ]

    all_ok = True
    for f in expected_warehouse:
        path = os.path.join(warehouse, f)
        if os.path.exists(path):
            size = os.path.getsize(path)
            print(f"  OK  {f} ({size/1024:.1f} KB)")
        else:
            print(f"  MANQUANT  {path}")
            all_ok = False

    xlsx = os.path.join(powerbi, "tt_churn_powerbi.xlsx")
    if os.path.exists(xlsx):
        size = os.path.getsize(xlsx)
        print(f"  OK  tt_churn_powerbi.xlsx ({size/1024:.0f} KB) -- Pret pour Power BI")
    else:
        print(f"  MANQUANT  {xlsx}")
        all_ok = False

    return all_ok


def check_postgres():
    print("\n=== Verification connexion PostgreSQL ===")
    try:
        from sqlalchemy import create_engine, text
        engine = create_engine("postgresql://tt_admin:admin123@localhost:5432/tt_churn_dw")
        with engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM churn_dw.fact_churn"))
            count = result.scalar()
        print(f"  OK  PostgreSQL connecte -- fact_churn : {count:,} lignes")
        return True
    except Exception as e:
        print(f"  INFO PostgreSQL non disponible : {e}")
        print("       (Normal si vous utilisez uniquement le fichier Excel)")
        return False


def print_powerbi_guide():
    print("""
=================================================================
  GUIDE DE CONNEXION POWER BI
=================================================================

METHODE 1 : Via fichier Excel (RECOMMANDEE -- aucun serveur requis)
------------------------------------------------------------------
1. Ouvrez Power BI Desktop
2. Cliquez : Obtenir les donnees > Excel
3. Selectionnez : ./data/powerbi/tt_churn_powerbi.xlsx
4. Cochez TOUTES les feuilles dans le navigateur :
     Fact_Churn, Dim_Client, Dim_Service, Dim_Temps,
     Dim_Segment, Dim_Ville, Dim_Motif,
     KPI_Globaux, Churn_Par_Segment, Churn_Par_Motif,
     Tendance_Mensuelle, Satisfaction_Churn,
     Churn_Par_Ville, Clients_A_Risque
5. Cliquez "Charger"

Relations a creer dans Power BI (onglet Modele) :
     Fact_Churn[segment_id]  --> Dim_Segment[segment_id]
     Fact_Churn[ville_id]    --> Dim_Ville[ville_id]
     Fact_Churn[motif_id]    --> Dim_Motif[motif_id]
     Fact_Churn[temps_id]    --> Dim_Temps[temps_id]
     Fact_Churn[client_id]   --> Dim_Client[client_id]


METHODE 2 : Via PostgreSQL (pour usage entreprise)
------------------------------------------------------------------
1. Prerequis : PostgreSQL installe + load_postgres.py execute
2. Power BI Desktop > Obtenir les donnees > PostgreSQL
   - Serveur     : localhost
   - Base        : tt_churn_dw
   - Mode        : Import
3. Selectionnez le schema "churn_dw"
4. Choisissez ces tables/vues :
     TABLES     : fact_churn, dim_client, dim_service,
                  dim_temps, dim_segment, dim_ville, dim_motif
     VUE 360    : vue_client_360
     VUE HEATMAP: vue_heatmap_region_segment
     VUE ANNUELLE: vue_evolution_annuelle
     + toutes les tables v_*


DASHBOARDS SUGGERES
------------------------------------------------------------------
Page 1 - Vue Globale
   KPI Cards : Total clients, Taux churn, Revenu total, Satisfaction
   Graphique : Tendance mensuelle churn (courbe)
   Graphique : Repartition clients actifs vs churnes (donut)

Page 2 - Analyse par Segment
   Histogramme : Taux churn par segment
   Matrice     : Segment x Region (heatmap)
   Table       : Segment avec revenu moyen et satisfaction

Page 3 - Analyse Geographique
   Carte       : Taux churn par ville (carte Tunisie)
   Histogramme : Top 10 villes par taux churn
   Filtre tranchant : Region

Page 4 - Motifs & Satisfaction
   Graphique circulaire : Repartition des motifs churn
   Nuage de points : Satisfaction vs Revenu (colore par churn)
   Histogramme : Distribution notes satisfaction

Page 5 - Clients a Risque
   Table        : Top clients a risque avec score
   Filtre       : Niveau risque (Faible/Modere/Eleve/Critique)
   KPI Cards    : Nb clients critiques, revenu a risque

Page 6 - Evolution Temporelle
   Courbe       : Taux churn par mois/annee
   Histogramme  : Revenu mensuel vs churn
   Filtre       : Annee, Trimestre

=================================================================
""")


if __name__ == "__main__":
    print("=" * 60)
    print("  TUNISIE TELECOM -- Configuration Power BI")
    print("=" * 60)

    ok_deps  = check_python_deps()
    ok_files = check_output_files()
    ok_pg    = check_postgres()

    print_powerbi_guide()

    if not ok_files:
        print("ATTENTION : Des fichiers sont manquants.")
        print("Lancez d'abord : python3 etl_pipeline.py\n")
    elif ok_files:
        print("Tous les fichiers sont prets. Power BI peut etre configure.")

