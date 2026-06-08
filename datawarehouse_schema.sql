-- ============================================================
--   TUNISIE TELECOM -- DATA WAREHOUSE CHURN CLIENT
--   Schema en Etoile (Star Schema)
--   SGBD : PostgreSQL 15+
--   Mise a jour : Tables analytiques Power BI + index optimises
-- ============================================================

-- CREATION DU SCHEMA
CREATE SCHEMA IF NOT EXISTS churn_dw;
SET search_path TO churn_dw;

-- ─────────────────────────────────────────────
-- TABLES DE DIMENSIONS
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS dim_temps (
    temps_id      INTEGER PRIMARY KEY,
    date_complete DATE    NOT NULL,
    annee         SMALLINT NOT NULL,
    trimestre     SMALLINT NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    mois          SMALLINT NOT NULL CHECK (mois BETWEEN 1 AND 12),
    mois_nom      VARCHAR(20),
    semaine       SMALLINT,
    jour          SMALLINT,
    jour_semaine  VARCHAR(15),
    est_weekend   BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dim_client (
    client_id             INTEGER PRIMARY KEY,
    segment_client        VARCHAR(50)  NOT NULL,
    nationalite           VARCHAR(50),
    statut_actuel         VARCHAR(20),
    ville_client          VARCHAR(50),
    date_activation       DATE,
    date_resiliation      DATE,
    duree_abonnement_j    INTEGER DEFAULT 0,
    tranche_duree         VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS dim_segment (
    segment_id            SERIAL PRIMARY KEY,
    segment_client        VARCHAR(50) UNIQUE NOT NULL,
    valeur_strategique    VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS dim_ville (
    ville_id      SERIAL PRIMARY KEY,
    ville_client  VARCHAR(50) UNIQUE NOT NULL,
    region        VARCHAR(30)
);

CREATE TABLE IF NOT EXISTS dim_motif (
    motif_id        SERIAL PRIMARY KEY,
    motif_churn     VARCHAR(100) UNIQUE,
    impact_churn    VARCHAR(100),
    categorie_motif VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS dim_service (
    service_id            VARCHAR(20) PRIMARY KEY,
    client_id             INTEGER REFERENCES dim_client(client_id),
    type_service          VARCHAR(50),
    detail_service        VARCHAR(100),
    type_consommation     VARCHAR(30),
    date_souscription     DATE,
    facture_mensuelle     NUMERIC(8,2),
    utilisation_mensuelle NUMERIC(8,2),
    service_interrompu    SMALLINT DEFAULT 0
);

-- ─────────────────────────────────────────────
-- TABLE DE FAITS PRINCIPALE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fact_churn (
    fact_id                SERIAL PRIMARY KEY,
    client_id              INTEGER NOT NULL REFERENCES dim_client(client_id),
    temps_id               INTEGER REFERENCES dim_temps(temps_id),
    motif_id               INTEGER REFERENCES dim_motif(motif_id),
    ville_id               INTEGER REFERENCES dim_ville(ville_id),
    segment_id             INTEGER REFERENCES dim_segment(segment_id),
    -- Metriques financieres
    revenu_total           NUMERIC(10,2) DEFAULT 0,
    revenu_moyen           NUMERIC(8,2)  DEFAULT 0,
    nb_transactions        INTEGER DEFAULT 0,
    facture_moy            NUMERIC(8,2)  DEFAULT 0,
    -- Metriques services
    nb_services            SMALLINT DEFAULT 0,
    nb_interrompus         SMALLINT DEFAULT 0,
    -- Metriques support
    nb_interactions        SMALLINT DEFAULT 0,
    satisfaction_moy       NUMERIC(3,2) DEFAULT 0,
    -- Metriques equipements
    nb_equipements         SMALLINT DEFAULT 0,
    -- Metriques marketing
    nb_campagnes           SMALLINT DEFAULT 0,
    nb_acceptees           SMALLINT DEFAULT 0,
    taux_acceptation       NUMERIC(4,3) DEFAULT 0,
    -- Variable cible
    est_churne             SMALLINT DEFAULT 0 CHECK (est_churne IN (0, 1)),
    date_churn             DATE,
    duree_abonnement_j     INTEGER DEFAULT 0,
    -- Metadonnees
    date_chargement        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ─────────────────────────────────────────────
-- TABLES ANALYTIQUES POWER BI (materialisees)
-- ─────────────────────────────────────────────

-- KPI globaux (1 ligne de synthese)
CREATE TABLE IF NOT EXISTS v_kpi_globaux (
    total_clients          INTEGER,
    total_churnes          INTEGER,
    clients_actifs         INTEGER,
    taux_churn_pct         NUMERIC(5,2),
    revenu_total_tnd       NUMERIC(14,2),
    revenu_moyen_client    NUMERIC(10,2),
    satisfaction_globale   NUMERIC(4,2),
    duree_moy_abonnement_j NUMERIC(8,0),
    nb_services_moyen      NUMERIC(5,2),
    interactions_moy       NUMERIC(5,2)
);

-- Churn par segment
CREATE TABLE IF NOT EXISTS v_churn_par_segment (
    segment_client      VARCHAR(50),
    valeur_strategique  VARCHAR(30),
    total_clients       INTEGER,
    nb_churnes          INTEGER,
    revenu_moyen        NUMERIC(10,2),
    satisfaction_moy    NUMERIC(4,2),
    taux_churn_pct      NUMERIC(5,2)
);

-- Churn par motif
CREATE TABLE IF NOT EXISTS v_churn_par_motif (
    motif_churn         VARCHAR(100),
    categorie_motif     VARCHAR(50),
    impact_churn        VARCHAR(100),
    nb_clients          INTEGER,
    pct_du_total_churn  NUMERIC(5,2)
);

-- Tendance mensuelle
CREATE TABLE IF NOT EXISTS v_tendance_mensuelle (
    annee           SMALLINT,
    mois            SMALLINT,
    mois_nom        VARCHAR(20),
    clients_actifs  INTEGER,
    nb_churnes      INTEGER,
    revenu_mensuel  NUMERIC(12,2),
    taux_churn_pct  NUMERIC(5,2),
    periode         VARCHAR(10)
);

-- Satisfaction vs churn
CREATE TABLE IF NOT EXISTS v_satisfaction_vs_churn (
    tranche_satisfaction  VARCHAR(30),
    nb_clients            INTEGER,
    nb_churnes            INTEGER,
    revenu_moyen          NUMERIC(10,2),
    taux_churn_pct        NUMERIC(5,2)
);

-- Churn par ville
CREATE TABLE IF NOT EXISTS v_churn_par_ville (
    ville_client      VARCHAR(50),
    region            VARCHAR(30),
    total_clients     INTEGER,
    nb_churnes        INTEGER,
    revenu_moyen      NUMERIC(10,2),
    satisfaction_moy  NUMERIC(4,2),
    taux_churn_pct    NUMERIC(5,2)
);

-- Clients a risque (scoring)
CREATE TABLE IF NOT EXISTS v_clients_a_risque (
    client_id            INTEGER,
    segment_client       VARCHAR(50),
    ville_client         VARCHAR(50),
    revenu_total         NUMERIC(10,2),
    satisfaction_moy     NUMERIC(4,2),
    nb_interrompus       SMALLINT,
    nb_interactions      SMALLINT,
    taux_acceptation     NUMERIC(5,4),
    duree_abonnement_j   INTEGER,
    score_risque         INTEGER,
    niveau_risque        VARCHAR(20)
);

-- ─────────────────────────────────────────────
-- INDEX DE PERFORMANCE
-- ─────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_fact_churn_client    ON fact_churn(client_id);
CREATE INDEX IF NOT EXISTS idx_fact_churn_temps     ON fact_churn(temps_id);
CREATE INDEX IF NOT EXISTS idx_fact_churn_motif     ON fact_churn(motif_id);
CREATE INDEX IF NOT EXISTS idx_fact_churn_segment   ON fact_churn(segment_id);
CREATE INDEX IF NOT EXISTS idx_fact_churn_churne    ON fact_churn(est_churne);
CREATE INDEX IF NOT EXISTS idx_fact_churn_ville     ON fact_churn(ville_id);
CREATE INDEX IF NOT EXISTS idx_dim_temps_annee      ON dim_temps(annee);
CREATE INDEX IF NOT EXISTS idx_dim_temps_mois       ON dim_temps(mois);
CREATE INDEX IF NOT EXISTS idx_clients_risque_score ON v_clients_a_risque(score_risque DESC);

-- ─────────────────────────────────────────────
-- VUES SQL POUR POWER BI (en complement des tables)
-- Accessibles directement depuis Power BI via le connecteur PostgreSQL
-- ─────────────────────────────────────────────

-- Vue : Tableau de bord complet par client (pour cross-filtering Power BI)
CREATE OR REPLACE VIEW vue_client_360 AS
SELECT
    c.client_id,
    c.segment_client,
    c.statut_actuel,
    c.ville_client,
    c.duree_abonnement_j,
    c.tranche_duree,
    c.date_activation,
    f.revenu_total,
    f.revenu_moyen,
    f.satisfaction_moy,
    f.nb_services,
    f.nb_interrompus,
    f.nb_interactions,
    f.nb_campagnes,
    f.taux_acceptation,
    f.est_churne,
    f.date_churn,
    m.motif_churn,
    m.categorie_motif,
    v.region,
    s.valeur_strategique
FROM dim_client c
LEFT JOIN fact_churn f   ON c.client_id = f.client_id
LEFT JOIN dim_motif m    ON f.motif_id  = m.motif_id
LEFT JOIN dim_ville v    ON f.ville_id  = v.ville_id
LEFT JOIN dim_segment s  ON f.segment_id = s.segment_id;

-- Vue : Matricielle taux churn region x segment (pour heatmap Power BI)
CREATE OR REPLACE VIEW vue_heatmap_region_segment AS
SELECT
    v.region,
    s.segment_client,
    COUNT(*)                                         AS total_clients,
    SUM(f.est_churne)                                AS nb_churnes,
    ROUND(SUM(f.est_churne)*100.0/COUNT(*),2)        AS taux_churn_pct,
    ROUND(AVG(f.revenu_total),2)                     AS revenu_moyen
FROM fact_churn f
JOIN dim_ville   v ON f.ville_id   = v.ville_id
JOIN dim_segment s ON f.segment_id = s.segment_id
GROUP BY v.region, s.segment_client
ORDER BY taux_churn_pct DESC;

-- Vue : Evolution annuelle churn (pour graphique en courbes Power BI)
CREATE OR REPLACE VIEW vue_evolution_annuelle AS
SELECT
    t.annee,
    t.trimestre,
    COUNT(*)                                         AS total_clients,
    SUM(f.est_churne)                                AS nb_churnes,
    ROUND(SUM(f.est_churne)*100.0/COUNT(*),2)        AS taux_churn_pct,
    ROUND(SUM(f.revenu_total),2)                     AS revenu_total,
    ROUND(AVG(f.satisfaction_moy),2)                 AS satisfaction_moy
FROM fact_churn f
JOIN dim_temps t ON f.temps_id = t.temps_id
WHERE t.annee > 2000
GROUP BY t.annee, t.trimestre
ORDER BY t.annee, t.trimestre;

