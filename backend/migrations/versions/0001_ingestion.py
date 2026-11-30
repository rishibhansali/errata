"""Immutable ingestion evidence and durable fenced jobs."""
from alembic import op

revision = '0001'
down_revision = None


def upgrade():
    op.execute('''
    CREATE TABLE documents (
      id uuid PRIMARY KEY, manufacturer text NOT NULL, family_name text NOT NULL,
      publisher_document_id text NOT NULL, title text NOT NULL, kind text NOT NULL,
      UNIQUE(manufacturer, family_name, publisher_document_id));
    CREATE TABLE document_versions (
      id uuid PRIMARY KEY, document_id uuid NOT NULL REFERENCES documents(id),
      revision_label text NOT NULL, sha256 text NOT NULL CHECK(length(sha256)=64),
      artifact_key text NOT NULL, metadata jsonb NOT NULL, page_count integer NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(document_id,sha256));
    CREATE TABLE jobs (
      id uuid PRIMARY KEY, version_id uuid UNIQUE NOT NULL REFERENCES document_versions(id),
      status text NOT NULL CHECK(status IN ('queued','running','needs_review','succeeded','failed','cancelled')),
      stage text NOT NULL DEFAULT 'queued', progress double precision NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 1),
      attempts integer NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
      lease_token uuid, lease_until timestamptz, heartbeat_at timestamptz,
      safe_error text, retryable boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now());
    CREATE INDEX jobs_claim ON jobs(status,lease_until,created_at);
    CREATE TABLE upload_keys (
      key uuid PRIMARY KEY, fingerprint text NOT NULL, job_id uuid NOT NULL REFERENCES jobs(id));
    CREATE TABLE extraction_runs (
      id uuid PRIMARY KEY, version_id uuid UNIQUE NOT NULL REFERENCES document_versions(id),
      parser_version text NOT NULL, config_hash text NOT NULL,
      completed_at timestamptz NOT NULL DEFAULT now());
    CREATE TABLE pages (
      id uuid PRIMARY KEY, version_id uuid NOT NULL REFERENCES document_versions(id),
      page_number integer NOT NULL CHECK(page_number>0), width_pt double precision NOT NULL CHECK(width_pt>0),
      height_pt double precision NOT NULL CHECK(height_pt>0), rotation integer NOT NULL CHECK(rotation IN (0,90,180,270)),
      render_key text NOT NULL, UNIQUE(version_id,page_number));
    CREATE TABLE regions (
      id uuid PRIMARY KEY, page_id uuid NOT NULL REFERENCES pages(id),
      extraction_run_id uuid NOT NULL REFERENCES extraction_runs(id),
      kind text NOT NULL, bbox jsonb NOT NULL, text text NOT NULL,
      coordinate_transform jsonb NOT NULL, review_status text NOT NULL CHECK(review_status='unreviewed'));
    CREATE INDEX regions_page ON regions(page_id);
    CREATE FUNCTION immutable_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN RAISE EXCEPTION 'immutable evidence cannot be updated'; END; $$;
    CREATE TRIGGER immutable_version BEFORE UPDATE ON document_versions FOR EACH ROW EXECUTE FUNCTION immutable_evidence();
    CREATE TRIGGER immutable_page BEFORE UPDATE ON pages FOR EACH ROW EXECUTE FUNCTION immutable_evidence();
    CREATE TRIGGER immutable_region BEFORE UPDATE ON regions FOR EACH ROW EXECUTE FUNCTION immutable_evidence();
    CREATE TRIGGER immutable_run BEFORE UPDATE ON extraction_runs FOR EACH ROW EXECUTE FUNCTION immutable_evidence();
    ''')


def downgrade():
    op.execute('DROP TABLE regions,pages,extraction_runs,upload_keys,jobs,document_versions,documents; DROP FUNCTION immutable_evidence();')
