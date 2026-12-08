"""Integration with the external FedEx pickup service."""

from abc import ABC, abstractmethod
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from app.core.config import get_settings


ARGENTINA_TIMEZONE = timezone(timedelta(hours=-3))
REQUEST_TIMEOUT = 15.0


class FedexIntegrationError(RuntimeError):
    """Raised when the external FedEx integration fails."""


class FedexUncertainPickupError(FedexIntegrationError):
    """Raised when a pickup may have been created externally."""


class FedexIntegracion(ABC):
    """Common interface for real and simulated FedEx integrations."""

    @abstractmethod
    def programar_retiro(
        self,
        dia: str,
        hora: str,
        lugar: str,
    ) -> str:
        """Schedule a pickup and return its tracking URL."""

    @abstractmethod
    def consultar_estado(self, url: str) -> str:
        """Return the current pickup status."""


class FedexSimulador(FedexIntegracion):
    """Preserve the existing simulator for isolated development."""

    def programar_retiro(
        self,
        dia: str,
        hora: str,
        lugar: str,
    ) -> str:
        return "https://fedex.example/estado/ejemplo"

    def consultar_estado(self, url: str) -> str:
        return "Programado"


class FedexReal(FedexIntegracion):
    """HTTP client for the external FedEx pickup API."""

    def __init__(self) -> None:
        settings = get_settings()

        self.base_url = settings.fedex_url.rstrip("/")
        self.username = settings.fedex_username
        self.password = settings.fedex_password

        if not self.base_url or not self.username or not self.password:
            raise FedexIntegrationError(
                "FedEx integration is not configured"
            )

        parsed_url = urlsplit(self.base_url)

        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or parsed_url.username is not None
            or parsed_url.password is not None
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise FedexIntegrationError(
                "Invalid FedEx base URL"
            )

    def _build_scheduled_date(
        self,
        day: str,
        hour: str,
    ) -> str:
        """Build the local datetime required by the external API."""

        try:
            pickup_date = date.fromisoformat(day)
            pickup_time = time.fromisoformat(hour)

            if pickup_time.tzinfo is not None:
                raise ValueError("Timezone is not allowed")

            scheduled_at = datetime.combine(
                pickup_date,
                pickup_time,
                tzinfo=ARGENTINA_TIMEZONE,
            )

        except (TypeError, ValueError) as error:
            raise FedexIntegrationError(
                "Invalid FedEx pickup date or time"
            ) from error

        if scheduled_at <= datetime.now(ARGENTINA_TIMEZONE):
            raise FedexIntegrationError(
                "FedEx pickup must be scheduled in the future"
            )

        return scheduled_at.replace(
            tzinfo=None,
            microsecond=0,
        ).isoformat(timespec="seconds")

    def _validate_tracking_url(self, url: str) -> str:
        """Accept only tracking URLs belonging to the configured API."""

        if not isinstance(url, str) or not url:
            raise FedexIntegrationError(
                "Missing FedEx tracking URL"
            )

        try:
            parsed_url = urlsplit(url)
            parsed_base = urlsplit(self.base_url)

            expected_prefix = (
                f"{parsed_base.path.rstrip('/')}/retiros/"
            )

            if (
                parsed_url.scheme != parsed_base.scheme
                or parsed_url.netloc != parsed_base.netloc
                or parsed_url.query
                or parsed_url.fragment
                or not parsed_url.path.startswith(expected_prefix)
            ):
                raise ValueError("Unexpected tracking URL")

            pickup_id = parsed_url.path[len(expected_prefix):]

            UUID(pickup_id)

        except (TypeError, ValueError) as error:
            raise FedexIntegrationError(
                "Invalid FedEx tracking URL"
            ) from error

        return url

    def list_pickups(
        self,
        page: int = 1,
        limit: int = 10,
    ) -> dict:
        """List pickups registered by the authenticated group."""

        if not 1 <= page <= 100000:
            raise ValueError("Invalid page number")

        if not 1 <= limit <= 50:
            raise ValueError("Invalid page size")

        try:
            response = httpx.get(
                f"{self.base_url}/retiros",
                auth=(self.username, self.password),
                params={
                    "pagina": page,
                    "limite": limit,
                },
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
            )

            response.raise_for_status()
            data = response.json()

        except (httpx.HTTPError, ValueError) as error:
            raise FedexIntegrationError(
                "Unable to retrieve FedEx pickups"
            ) from error

        if (
            not isinstance(data, dict)
            or not isinstance(data.get("retiros"), list)
        ):
            raise FedexIntegrationError(
                "Invalid FedEx pickup list response"
            )

        return data

    def programar_retiro(
        self,
        dia: str,
        hora: str,
        lugar: str,
    ) -> str:
        """Schedule a pickup without automatically retrying the POST."""

        if not isinstance(lugar, str) or not lugar.strip():
            raise FedexIntegrationError(
                "FedEx pickup location is required"
            )

        scheduled_date = self._build_scheduled_date(
            dia,
            hora,
        )

        payload = {
            "lugar": lugar.strip(),
            "fecha_programada": scheduled_date,
        }

        try:
            response = httpx.post(
                f"{self.base_url}/retiros",
                auth=(self.username, self.password),
                json=payload,
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
            )

        except httpx.RequestError as error:
            raise FedexUncertainPickupError(
                "FedEx pickup creation could not be confirmed"
            ) from error

        if response.status_code >= 500:
            raise FedexUncertainPickupError(
                "FedEx returned an uncertain pickup creation result"
            )

        if 400 <= response.status_code < 500:
            raise FedexIntegrationError(
                f"FedEx rejected the pickup: HTTP {response.status_code}"
            )

        if response.status_code != 201:
            raise FedexUncertainPickupError(
                "Unexpected FedEx pickup creation response"
            )

        try:
            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Invalid response body")

            tracking_url = data.get("url_seguimiento")

            return self._validate_tracking_url(tracking_url)

        except (ValueError, FedexIntegrationError) as error:
            raise FedexUncertainPickupError(
                "FedEx may have created a pickup without a valid tracking URL"
            ) from error

    def consultar_estado(self, url: str) -> str:
        """Retrieve the current pickup status from FedEx."""

        tracking_url = self._validate_tracking_url(url)

        try:
            response = httpx.get(
                tracking_url,
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
            )

            response.raise_for_status()
            data = response.json()

        except (httpx.HTTPError, ValueError) as error:
            raise FedexIntegrationError(
                "Unable to retrieve FedEx pickup status"
            ) from error

        if not isinstance(data, dict):
            raise FedexIntegrationError(
                "Invalid FedEx tracking response"
            )

        status = data.get("estado")

        if status not in ("PROGRAMADO", "RETIRADO"):
            raise FedexIntegrationError(
                "Unknown FedEx pickup status"
            )

        return status


def obtener_fedex() -> FedexIntegracion:
    """Return the configured FedEx integration."""

    if get_settings().integracion_fedex == "real":
        return FedexReal()

    return FedexSimulador()