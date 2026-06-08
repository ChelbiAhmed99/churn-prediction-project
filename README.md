# Projet de Fin d'Etudes : Gestion du Churn Client chez Tunisie Telecom

Solution decisionnelle (Business Intelligence) et predictive pour analyser et anticiper le churn client, developpee selon la methodologie **Agile SCRUM**.

---

## Architecture du Projet

```
data/
  *.csv                  ← Sources brutes (CRM Tunisie Telecom)
  warehouse/             ← DataMart ETL (dimensions + fait + vues)
  powerbi/
    tt_churn_powerbi.xlsx ← Classeur Power BI pret a l'emploi

etl_pipeline.py          ← ETL complet + generation Excel Power BI
churn_model.py           ← Modeles Machine Learning (RF, SVM, GB, LR)
app.py                   ← Dashboard Flask interactif
load_postgres.py         ← Chargement PostgreSQL pour Power BI
datawarehouse_schema.sql ← Schema etoile PostgreSQL + vues analytiques
powerbi_setup.py         ← Verification environnement + guide Power BI
```

---

## Workflow d'Execution

### Etape 1 — ETL + Generation fichier Power BI
```bash
python3 etl_pipeline.py
```
Produit :
- `data/warehouse/` : tous les CSV du DataMart (dimensions + fact + 7 vues analytiques)
- `data/powerbi/tt_churn_powerbi.xlsx` : classeur Excel multi-feuilles pret pour Power BI

### Etape 2 — Machine Learning (Optionnel)
```bash
python3 churn_model.py
```
Entraine Random Forest, Gradient Boosting, SVM et Regression Logistique.
Genere les graphiques de performance dans `outputs/`.

### Etape 3 — Dashboard Web Flask
```bash
python3 app.py
```
Acces : http://127.0.0.1:5000

### Etape 4 — Connexion Power BI (deux methodes)

#### Methode A — Excel (recommandee, sans serveur)
1. Ouvrez Power BI Desktop
2. **Obtenir les donnees** > **Excel**
3. Selectionnez `data/powerbi/tt_churn_powerbi.xlsx`
4. Cochez toutes les feuilles dans le navigateur
5. Cliquez **Charger**
6. Creez les relations dans l'onglet **Modele** :
   - `Fact_Churn[segment_id]` → `Dim_Segment[segment_id]`
   - `Fact_Churn[ville_id]` → `Dim_Ville[ville_id]`
   - `Fact_Churn[motif_id]` → `Dim_Motif[motif_id]`
   - `Fact_Churn[temps_id]` → `Dim_Temps[temps_id]`
   - `Fact_Churn[client_id]` → `Dim_Client[client_id]`

#### Methode B — PostgreSQL (approche Entreprise)
```bash
# 1. Installer PostgreSQL
sudo apt update && sudo apt install postgresql postgresql-contrib
pip install psycopg2-binary SQLAlchemy pandas openpyxl

# 2. Creer la base
sudo -u postgres psql -c "CREATE DATABASE tt_churn_dw;"
sudo -u postgres psql -c "CREATE USER tt_admin WITH PASSWORD 'admin123';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE tt_churn_dw TO tt_admin;"

# 3. Initialiser le schema etoile
PGPASSWORD="admin123" psql -U tt_admin -d tt_churn_dw -h localhost -f datawarehouse_schema.sql

# 4. Charger les donnees
python3 load_postgres.py
```

Connexion Power BI Desktop :
- **Obtenir les donnees** > **Base de donnees PostgreSQL**
- Serveur : `localhost` | Base : `tt_churn_dw`
- Schema a selectionner : `churn_dw`
- Selectionnez les tables `dim_*`, `fact_churn` et les vues `vue_*` et `v_*`

### Etape 5 — Verification de l'environnement
```bash
python3 powerbi_setup.py
```
Verifie dependances, fichiers generes et connexion PostgreSQL. Affiche le guide complet.

---

## Feuilles du classeur Excel Power BI

| Feuille | Contenu |
|---------|---------|
| `Fact_Churn` | Table de faits centrale (1 ligne par client) |
| `Dim_Client` | Dimension client (segment, ville, duree) |
| `Dim_Temps` | Calendrier analytique (annee, mois, trimestre) |
| `Dim_Segment` | Segments et valeur strategique |
| `Dim_Ville` | Villes et regions Tunisie |
| `Dim_Motif` | Motifs de churn categorises |
| `Dim_Service` | Services souscrits par client |
| `KPI_Globaux` | 1 ligne — synthese KPIs (pret pour les cartes Power BI) |
| `Churn_Par_Segment` | Taux churn, revenu et satisfaction par segment |
| `Churn_Par_Motif` | Distribution et % des motifs de depart |
| `Tendance_Mensuelle` | Evolution mensuelle du churn et des revenus |
| `Satisfaction_Churn` | Correlation satisfaction et churn par tranche |
| `Churn_Par_Ville` | Taux churn et revenus par ville et region |
| `Clients_A_Risque` | Top 200 clients actifs a risque avec score multicritere |

---

## Dashboards suggeres dans Power BI

| Page | Visualisations cles |
|------|---------------------|
| Vue Globale | KPI cards, courbe tendance, donut actifs/churnes |
| Par Segment | Histogramme taux churn, matrice segment x region |
| Geographie | Carte Tunisie, top villes a risque |
| Satisfaction | Nuage de points satisfaction/revenu, distribution notes |
| Clients a Risque | Table filtrable par niveau risque (Faible/Modere/Eleve/Critique) |
| Evolution | Courbe mensuelle, filtre annee/trimestre |

---

## Stack Technologique

| Couche | Technologies |
|--------|-------------|
| Data | CSV (CRM), 1000 clients, 7 tables |
| ETL | Python, pandas, openpyxl |
| Data Warehouse | Schema etoile, PostgreSQL 15, SQLAlchemy |
| Machine Learning | scikit-learn (RF, SVM, GB, LR), AUC-ROC |
| Web App | Flask, Chart.js, HTML/JS |
| Reporting BI | Power BI Desktop, Excel multi-feuilles |
