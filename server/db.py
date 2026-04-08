import os
import subprocess
import json
import psycopg
from psycopg_pool import ConnectionPool

IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))


def _get_oauth_token() -> str:
    if IS_DATABRICKS_APP:
        import requests
        host = os.environ.get("DATABRICKS_HOST", "").rstrip("/")
        client_id = os.environ.get("DATABRICKS_CLIENT_ID", "")
        client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET", "")
        if not host.startswith("http"):
            host = f"https://{host}"
        resp = requests.post(
            f"{host}/oidc/v1/token",
            data={"grant_type": "client_credentials", "scope": "all-apis"},
            auth=(client_id, client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=15,
        )
        resp.raise_for_status()
        token = resp.json()["access_token"]
        print(f"OAuth token obtained via client_credentials flow")
        return token
    else:
        profile = os.environ.get("DATABRICKS_PROFILE", "fe-vm-uk-pubsec")
        result = subprocess.run(
            ["/opt/homebrew/bin/databricks", "auth", "token", "-p", profile],
            capture_output=True, text=True,
        )
        return json.loads(result.stdout)["access_token"]


class OAuthConnection(psycopg.Connection):
    @classmethod
    def connect(cls, conninfo='', **kwargs):
        kwargs['password'] = _get_oauth_token()
        return super().connect(conninfo, **kwargs)


username = os.environ.get("PGUSER", "pratiksha.saha@databricks.com")
host = os.environ.get("PGHOST", "instance-d6c0541c-732a-441a-8f34-8129d63fad62.database.cloud.databricks.com")
port = os.environ.get("PGPORT", "5432")
database = os.environ.get("PGDATABASE", "databricks_postgres")
sslmode = os.environ.get("PGSSLMODE", "require")

print(f"DB config: host={host}, user={username}, db={database}, port={port}")

pool = ConnectionPool(
    conninfo=f"dbname={database} user='{username}' host={host} port={port} sslmode={sslmode}",
    connection_class=OAuthConnection,
    min_size=0,
    max_size=5,
    max_lifetime=2700,
    open=True,
)
