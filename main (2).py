import os
import yaml
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from dotenv import dotenv_values

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DEFAULTS = {
    "port": 8000,
    "workers": 1,
    "debug": False,
    "log_level": "info",
    "api_key": "default-secret-000",
}


def coerce(key: str, value):
    """Apply type coercion rules per the spec."""
    if key in ("port", "workers"):
        return int(value)
    if key == "debug":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("true", "1", "yes", "on")
    return str(value)


def load_yaml_layer():
    path = os.path.join(os.path.dirname(__file__), "config.development.yaml")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        data = yaml.safe_load(f)
        return data or {}


def load_env_file_layer():
    path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(path):
        return {}
    return dict(dotenv_values(path))


def apply_env_aliases(layer: dict, target: dict):
    """Map APP_* / NUM_WORKERS style keys onto the canonical config keys."""
    for k, v in layer.items():
        if k == "NUM_WORKERS":
            target["workers"] = v
        elif k == "APP_DEBUG":
            target["debug"] = v
        elif k == "APP_API_KEY":
            target["api_key"] = v
        elif k == "APP_PORT":
            target["port"] = v
        elif k == "APP_LOG_LEVEL":
            target["log_level"] = v
        elif k.startswith("APP_"):
            target[k[4:].lower()] = v
        else:
            # Non-prefixed keys (rare) - ignore, since spec only defines APP_* + NUM_WORKERS alias
            pass


@app.get("/effective-config")
async def effective_config(request: Request):
    # Layer 1: defaults
    cfg = dict(DEFAULTS)

    # Layer 2: config.<env>.yaml (low->high precedence step 2)
    yaml_layer = load_yaml_layer()
    cfg.update(yaml_layer)

    # Layer 3: .env file (step 3) - includes alias handling
    env_file_layer = load_env_file_layer()
    apply_env_aliases(env_file_layer, cfg)

    # Layer 4: real OS environment variables with APP_ prefix (step 4, highest of the automatic layers)
    os_env_layer = {k: v for k, v in os.environ.items() if k.startswith("APP_") or k == "NUM_WORKERS"}
    apply_env_aliases(os_env_layer, cfg)

    # Layer 5: CLI overrides via ?set=key=value query params (highest precedence overall)
    for key in request.query_params.getlist("set"):
        if "=" in key:
            k, v = key.split("=", 1)
            cfg[k] = v

    result = {k: coerce(k, v) for k, v in cfg.items()}
    result["api_key"] = "****"
    return result


@app.get("/")
async def root():
    return {"status": "ok", "endpoint": "GET /effective-config"}
