"""
============================================================
  Tunisie Telecom -- Chargement PostgreSQL Data Warehouse
  Charge les CSV du DataWarehouse vers PostgreSQL
  Compatible Power BI via connecteur PostgreSQL natif
============================================================
"""

import pandas as pd
from sqlalchemy import create_engine, text
import os

DB_URI = "postgresql://tt_admin:admin123@localhost:5432/tt_churn_dw"
WAREHOUSE_DIR = "./data/warehouse/"

# Ordre de chargement (dimensions avant faits -- respect FK)
TABLES_MAPPING = [
    ("dim_temps.csv",    "dim_temps"),
    ("dim_client.csv",   "dim_client"),
    ("dim_segment.csv",  "dim_segment"),
    ("dim_ville.csv",    "dim_ville"),
    ("dim_motif.csv",    "dim_motif"),
    ("dim_service.csv",  "dim_service"),
    ("fact_churn.csv",   "fact_churn"),
]

# Vues analytiques stockees comme tables materialisees pour Power BI
VIEWS_MAPPING = [
    ("v_kpi_globaux.csv",            "v_kpi_globaux"),
    ("v_churn_par_segment.csv",      "v_churn_par_segment"),
    ("v_churn_par_motif.csv",        "v_churn_par_motif"),
    ("v_tendance_mensuelle.csv",     "v_tendance_mensuelle"),
    ("v_satisfaction_vs_churn.csv",  "v_satisfaction_vs_churn"),
    ("v_churn_par_ville.csv",        "v_churn_par_ville"),
    ("v_clients_a_risque.csv",       "v_clients_a_risque"),
]


def load_data_to_postgres():
    print("Demarrage du chargement des donnees vers PostgreSQL...")
    try:
        engine = create_engine(DB_URI)

        # Test de connexion
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("OK Connexion PostgreSQL etablie")

        # Truncate dans l'ordre inverse (faits avant dimensions)
        with engine.connect() as conn:
            conn.execute(text("SET search_path TO churn_dw;"))
            print("Nettoyage des anciennes donnees (TRUNCATE)...")
            for _, table in reversed(TABLES_MAPPING):
                try:
                    conn.execute(text(f"TRUNCATE TABLE {table} CASCADE;"))
                except Exception:
                    pass  # La table n'existe peut-etre pas encore
            conn.commit()

        # Chargement dimensions + faits
        print("\n-- Chargement Dimensions & Faits --")
        for csv_file, table_name in TABLES_MAPPING:
            filepath = os.path.join(WAREHOUSE_DIR, csv_file)
            if os.path.exists(filepath):
                print(f"  Chargement {csv_file} -> {table_name}...", end=" ")
                df = pd.read_csv(filepath, encoding="utf-8-sig")
                df.columns = [col.lower() for col in df.columns]
                df.to_sql(table_name, con=engine, schema="churn_dw", if_exists="append", index=False)
                print(f"{len(df):,} lignes inserees")
            else:
                print(f"  WARN Fichier introuvable : {filepath}")

        # Chargement vues analytiques (tables supplementaires pour Power BI)
        print("\n-- Chargement Vues Analytiques Power BI --")
        for csv_file, table_name in VIEWS_MAPPING:
            filepath = os.path.join(WAREHOUSE_DIR, csv_file)
            if os.path.exists(filepath):
                print(f"  Chargement {csv_file} -> {table_name}...", end=" ")
                df = pd.read_csv(filepath, encoding="utf-8-sig")
                df.columns = [col.lower() for col in df.columns]
                # Charger comme table ordinaire dans le schema (if_exists='replace' pour les vues)
                df.to_sql(table_name, con=engine, schema="churn_dw",
                          if_exists="replace", index=False)
                print(f"{len(df):,} lignes inserees")
            else:
                print(f"  WARN Fichier introuvable : {filepath}")

        print("\nChargement termine avec succes !")
        print("Votre Data Warehouse est pret pour Power BI.")
        print("\nConnexion Power BI:")
        print("  Serveur     : localhost")
        print("  Base        : tt_churn_dw")
        print("  Schema      : churn_dw")
        print("  Utilisateur : tt_admin")
        print("  Mot de passe: admin123")
        print("\nTables disponibles dans Power BI:")
        for _, t in TABLES_MAPPING + VIEWS_MAPPING:
            print(f"  churn_dw.{t}")

    except Exception as e:
        print(f"ERREUR lors du chargement : {e}")
        raise


if __name__ == "__main__":
    load_data_to_postgres()
