import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from dotenv import load_dotenv

load_dotenv()


def _ssl_engine_options():
    ca_path = os.path.join(os.path.dirname(__file__), "ca.pem")
    if os.path.exists(ca_path):
        return {"connect_args": {"ssl": {"ca": ca_path}}}
    return {"connect_args": {"ssl": {}}}


def _build_database_config():
    raw_url = (os.getenv("DATABASE_URL") or "").strip()
    ssl_required = (os.getenv("MYSQL_SSL") or "").strip().lower() in ("1", "true", "yes", "required")

    if raw_url:
        if raw_url.startswith("mysql://"):
            raw_url = "mysql+pymysql://" + raw_url[len("mysql://"):]

        parts = urlsplit(raw_url)
        if parts.scheme.startswith("mysql"):
            filtered_query = []
            for key, value in parse_qsl(parts.query, keep_blank_values=True):
                if key.lower() in ("ssl-mode", "ssl_mode"):
                    if value.strip().upper() != "DISABLED":
                        ssl_required = True
                else:
                    filtered_query.append((key, value))

            if parts.hostname and "aivencloud" in parts.hostname:
                ssl_required = True

            raw_url = urlunsplit((
                parts.scheme,
                parts.netloc,
                parts.path,
                urlencode(filtered_query),
                parts.fragment,
            ))
            engine_options = _ssl_engine_options() if ssl_required else {}
            return raw_url, engine_options

        return raw_url, {}

    mysql_host = (os.getenv("MYSQL_HOST") or "").strip()
    uri = (
        f"mysql+pymysql://"
        f"{os.getenv('MYSQL_USER')}:"
        f"{os.getenv('MYSQL_PASSWORD')}@"
        f"{mysql_host}:"
        f"{os.getenv('MYSQL_PORT')}/"
        f"{os.getenv('MYSQL_DB')}"
    )
    if "aivencloud" in mysql_host:
        ssl_required = True
    engine_options = _ssl_engine_options() if ssl_required else {}
    return uri, engine_options


_DB_URI, _ENGINE_OPTIONS = _build_database_config()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-secret-key"
    SQLALCHEMY_DATABASE_URI = _DB_URI
    SQLALCHEMY_ENGINE_OPTIONS = _ENGINE_OPTIONS
    SQLALCHEMY_TRACK_MODIFICATIONS = False
