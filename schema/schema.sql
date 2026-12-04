-- Columns used from the MIMIC-IV Clinical Database Demo v2.2 hosp module.
-- run.py loads the CSVs with DuckDB and does not execute this file.
-- The demo d_labitems file has no LOINC column.

CREATE TABLE patients (
  subject_id BIGINT,          -- patient key
  gender VARCHAR,
  anchor_age INTEGER,         -- age at the shifted anchor year; 18 or older is included
  anchor_year INTEGER,
  anchor_year_group VARCHAR,
  dod DATE                    -- date of death, possibly after discharge; not used for the landmark
);

CREATE TABLE admissions (
  subject_id BIGINT,
  hadm_id BIGINT,             -- one landmark per admission
  admittime TIMESTAMP,
  dischtime TIMESTAMP,
  deathtime TIMESTAMP,        -- in-hospital death time; null when the patient left alive
  admission_type VARCHAR,
  admit_provider_id VARCHAR,
  admission_location VARCHAR,
  discharge_location VARCHAR,
  insurance VARCHAR,
  language VARCHAR,
  marital_status VARCHAR,
  race VARCHAR,
  edregtime TIMESTAMP,
  edouttime TIMESTAMP,
  hospital_expire_flag INTEGER  -- 1 when the patient died during that stay
);

CREATE TABLE d_labitems (
  itemid BIGINT,
  label VARCHAR,
  fluid VARCHAR,
  category VARCHAR
);

CREATE TABLE labevents (
  labevent_id BIGINT,
  subject_id BIGINT,
  hadm_id BIGINT,             -- null on labs not tied to a hospital stay; those are excluded
  specimen_id BIGINT,
  itemid BIGINT,
  order_provider_id VARCHAR,
  charttime TIMESTAMP,        -- when the sample was drawn
  storetime TIMESTAMP,        -- when the result was entered
  value VARCHAR,
  valuenum DOUBLE,
  valueuom VARCHAR,
  ref_range_lower DOUBLE,
  ref_range_upper DOUBLE,
  flag VARCHAR,
  priority VARCHAR,
  comments VARCHAR
);
