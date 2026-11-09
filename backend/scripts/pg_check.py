"""Run migrations, seed and the pytest suite against a throwaway embedded PostgreSQL (needs: pip install pgserver psycopg2-binary).
Usage: python scripts/pg_check.py"""
import os, subprocess, sys, tempfile
import pgserver

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = tempfile.mkdtemp(prefix="nexa_pg_")
srv = pgserver.get_server(data)
uri = srv.get_uri().replace("postgresql://", "postgresql+psycopg2://", 1)
import psycopg2
_c = psycopg2.connect(srv.get_uri())
_cur = _c.cursor()
_cur.execute("select version()")
print("PostgreSQL:", _cur.fetchone()[0])
_c.close()
env = {**os.environ, "DATABASE_URL": uri}


def run(args, extra=None):
    r = subprocess.run([sys.executable, "-m", *args], cwd=here, env={**env, **(extra or {})})
    return r.returncode


rc = run(["alembic", "upgrade", "head"])
print("alembic upgrade head ->", rc)
rc2 = run(["app.seed"]) if rc == 0 else 1
print("seed ->", rc2)
rc3 = run(["pytest", "-q", "-x"], {"TEST_DATABASE_URL": uri.rsplit("/", 1)[0] + "/postgres"}) if rc == 0 else 1
print("pytest ->", rc3)
srv.cleanup()
sys.exit(rc or rc2 or rc3)
