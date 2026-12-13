from datetime import time
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ModoIntegracion = Literal["simulador", "real"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = ""
    session_expire_minutes: int = 30
    max_failed_attempts: int = 5
    code_expire_minutes: int = 10
    cors_origins: str = "http://localhost:5173,http://localhost:5174"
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
    # Cupones (Exoma Care API v2, con INTEGRACION_CUPONES=real). La apikey es un secreto del servidor.
    cupones_url: str = ""
    cupones_apikey: str = ""
    # Gerente con el que el grupo está registrado en el módulo de cupones. Si se define, se manda
    # siempre este y no el id del usuario que usa la plataforma.
    cupones_gerente_id: str = ""
    # Obras sociales, Grupo 9 (con INTEGRACION_OBRAS_SOCIALES=real). La apikey es un secreto del servidor.
    obras_sociales_url: str = ""
    obras_sociales_apikey: str = ""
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
    # MA7 - Avisos
    integracion_avisos: ModoIntegracion = "simulador"
    avisos_url: str = ""
    avisos_api_key: str = ""
    integracion_optimizacion_recorrido: ModoIntegracion = "simulador"
    optimizacion_recorrido_url: str = ""

    # Daily logistics route generation.
    logistics_generation_time: time = time(9, 0)
    logistics_timezone: str = "America/Argentina/Buenos_Aires"
    logistics_interval_seconds: int = Field(default=60, gt=0)
    integracion_fedex: ModoIntegracion = "simulador"
    fedex_url: str = ""
    fedex_username: str = ""
    fedex_password: str = ""
    integracion_ministerio_salud: ModoIntegracion = "simulador"
    chatbot_integration: ModoIntegracion = "simulador"
    integracion_mercadopago: ModoIntegracion = "simulador"
    # ARCA (factura electrónica): solo existe el simulador; "real" falla al emitir.
    integracion_arca: ModoIntegracion = "simulador"

    # Mercado Pago (Checkout Pro). El token es un secreto del servidor: nunca se escribe en el
    # código, ni en los logs, ni en el repositorio.
    mercadopago_access_token: str = ""
    # Moneda del cobro y cuántas unidades de esa moneda vale 1 USD (el presupuesto está en USD).
    mercadopago_currency_id: str = "ARS"
    mercadopago_usd_rate: float = 1.0
    # Máximo de cuotas que se ofrece en el checkout. Las cuotas las maneja Mercado Pago.
    mercadopago_max_installments: int = 6
    # A dónde vuelve el paciente desde Mercado Pago.
    frontend_url: str = "http://localhost:5173"

    @model_validator(mode="after")
    def _exigir_tasa_de_mercadopago(self):
        """With the real Mercado Pago the rate must be set on purpose.

        The default (1.0) is only for the simulator: with the real integration it would charge
        500 ARS for a budget of 500 USD.
        """
        if (
            self.integracion_mercadopago == "real"
            and "mercadopago_usd_rate" not in self.model_fields_set
        ):
            raise ValueError(
                "INTEGRACION_MERCADOPAGO=real requiere configurar MERCADOPAGO_USD_RATE "
                "(cuántos pesos vale 1 USD). No hay un valor por defecto para el cobro real."
            )
        return self

    @property
    def cors_origins_lista(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
