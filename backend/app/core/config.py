from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ModoIntegracion = Literal["simulador", "real"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = ""
    session_expire_minutes: int = 30
    max_failed_attempts: int = 5
    code_expire_minutes: int = 10
    cors_origins: str = "http://localhost:5173"
    # Edge Function `chat` de Supabase. La apikey (publishable) y el token del grupo son secretos
    # del servidor: nunca van al frontend.
    chatbot_url: str = ""
    chatbot_apikey: str = ""
    chatbot_token: str = ""
    snomed_url: str = ""
    snomed_apikey: str = ""
    cdss_url: str = ""
    cdss_apikey: str = ""
    apigen_url: str = ""
    apigen_apikey: str = ""
    familiograma_url: str = ""
    familiograma_apikey: str = ""
    # Solo desarrollo: acepta X-Dev-Role en lugar del login. Nunca activarlo fuera de la máquina
    # de quien desarrolla (ver app/core/dev_auth.py).
    dev_auth: bool = False

    # Optional in-memory dataset for development demonstrations.
    # Independent from the authentication bypass.
    dev_seed_demo: bool = False

    # Un setting por integración: "simulador" o "real".
    integracion_familiograma: ModoIntegracion = "simulador"
    integracion_snomed: ModoIntegracion = "simulador"
    integracion_cupones: ModoIntegracion = "simulador"
    integracion_cdss: ModoIntegracion = "simulador"
    integracion_apigen: ModoIntegracion = "simulador"
    integracion_obras_sociales: ModoIntegracion = "simulador"
    integracion_avisos: ModoIntegracion = "simulador"
    integracion_optimizacion_recorrido: ModoIntegracion = "simulador"
    optimizacion_recorrido_url: str = ""
    integracion_fedex: ModoIntegracion = "simulador"
    integracion_ministerio_salud: ModoIntegracion = "simulador"
    chatbot_integration: ModoIntegracion = "simulador"

    @property
    def cors_origins_lista(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
