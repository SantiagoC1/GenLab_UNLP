"""Adaptador del módulo externo MA9."""

from abc import ABC, abstractmethod
from collections import Counter
from math import isfinite
from typing import TypedDict

import httpx

from app.core.config import get_settings
from app.core.errors import InvalidIntegration


class Coordenada(TypedDict):
    lat: float
    lon: float


def _clave_coordenada(coordenada: Coordenada) -> tuple[float, float]:
    lat = float(coordenada["lat"])
    lon = float(coordenada["lon"])

    if not isfinite(lat) or not isfinite(lon):
        raise ValueError("Coordenadas no finitas.")

    if not -90 <= lat <= 90:
        raise ValueError("Latitud inválida.")

    if not -180 <= lon <= 180:
        raise ValueError("Longitud inválida.")

    return lat, lon


class OptimizacionRecorridoIntegracion(ABC):
    """Interfaz de integración con MA9."""

    @abstractmethod
    def ordenar_recorrido(
        self,
        coordenadas: list[Coordenada],
    ) -> list[Coordenada]:
        """Devuelve las coordenadas en el orden del recorrido."""


class OptimizacionRecorridoSimulador(
    OptimizacionRecorridoIntegracion
):
    """Simulador disponible para desarrollo y pruebas."""

    def ordenar_recorrido(
        self,
        coordenadas: list[Coordenada],
    ) -> list[Coordenada]:
        return [dict(coordenada) for coordenada in coordenadas]


class OptimizacionRecorridoReal(
    OptimizacionRecorridoIntegracion
):
    """Cliente HTTP del servicio real de MA9."""

    def __init__(self, client: httpx.Client | None = None):
        self.client = client

    def ordenar_recorrido(
        self,
        coordenadas: list[Coordenada],
    ) -> list[Coordenada]:

        url = get_settings().optimizacion_recorrido_url

        if not url:
            raise InvalidIntegration("optimizacion_recorrido")

        if len(coordenadas) < 2:
            raise InvalidIntegration("optimizacion_recorrido")

        try:
            claves_originales = [
                _clave_coordenada(coordenada)
                for coordenada in coordenadas
            ]

            body = {
                "coordenadas": [
                    {"lat": lat, "lon": lon}
                    for lat, lon in claves_originales
                ]
            }

            if self.client is not None:
                response = self.client.post(
                    url,
                    json=body,
                    timeout=30.0,
                )
            else:
                with httpx.Client(timeout=30.0) as client:
                    response = client.post(
                        url,
                        json=body,
                    )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Respuesta inválida de MA9.")

            recorrido = data.get("coordenadas")

            if not isinstance(recorrido, list):
                raise ValueError("Respuesta inválida de MA9.")

            claves_recibidas = [
                _clave_coordenada(coordenada)
                for coordenada in recorrido
            ]

            # Verificar que no se hayan agregado, eliminado
            # ni duplicado coordenadas.
            if Counter(claves_originales) != Counter(
                claves_recibidas
            ):
                raise ValueError(
                    "MA9 modificó las coordenadas originales."
                )

            # Verificar que se conserve el origen.
            if claves_recibidas[0] != claves_originales[0]:
                raise ValueError(
                    "MA9 modificó el punto de partida."
                )

            # Verificar que se conserve el destino.
            if claves_recibidas[-1] != claves_originales[-1]:
                raise ValueError(
                    "MA9 modificó el punto de destino."
                )

            return [
                {"lat": lat, "lon": lon}
                for lat, lon in claves_recibidas
            ]

        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
        ) as exc:
            raise InvalidIntegration(
                "optimizacion_recorrido"
            ) from exc


def obtener_optimizacion_recorrido() -> (
    OptimizacionRecorridoIntegracion
):
    if (
        get_settings().integracion_optimizacion_recorrido
        == "real"
    ):
        return OptimizacionRecorridoReal()

    return OptimizacionRecorridoSimulador()