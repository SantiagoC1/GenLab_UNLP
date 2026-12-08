"""Integration adapter for the external MA5 module."""

from abc import ABC, abstractmethod

import httpx

from app.core.config import get_settings


TIMEOUT_SECONDS = 5
GENE_SEARCH_LIMIT = 20
VARIANT_PAGE_SIZE = 50

VALID_DIAGNOSTIC_RESULTS = {
    "positivo",
    "portador",
    "negativo",
}


class ApigenIntegrationError(Exception):
    """Raised when APIGen cannot complete a request."""

    def __init__(
        self,
        message: str,
        status_code: int = 503,
    ):
        super().__init__(message)
        self.status_code = status_code


class ApigenIntegracion(ABC):
    """Interface used by the application to access APIGen."""

    @abstractmethod
    def genes_por_patologia(
        self,
        patologia: str,
        con_hallazgos_secundarios: bool = False,
    ) -> list[str]:
        """Return genes associated with a pathology."""

    @abstractmethod
    def listar_patologias(self) -> list[dict]:
        """Return available pathologies."""

    @abstractmethod
    def buscar_genes(self, prefijo: str) -> list[str]:
        """Return gene symbols matching a prefix."""

    @abstractmethod
    def variantes_por_gen(self, gen: str) -> list[dict]:
        """Return known variants associated with a gene."""

    @abstractmethod
    def confirmar_diagnostico(
        self,
        patologia: str,
        variantes: list[str],
    ) -> bool:
        """Return whether the diagnosis is confirmed."""

    def buscar_variantes(
        self,
        gene: str,
        search: str = "",
        limit: int = VARIANT_PAGE_SIZE,
        offset: int = 0,
    ) -> dict:
        """Return a paginated collection of variants."""

        variants = self.variantes_por_gen(gene)

        if search:
            normalized_search = search.casefold()

            variants = [
                variant
                for variant in variants
                if normalized_search
                in variant["variante"].casefold()
            ]

        return {
            "items": variants[offset:offset + limit],
            "total": len(variants),
            "limit": limit,
            "offset": offset,
        }

    def resultado_diagnostico(
        self,
        pathology: str,
        variants: list[str],
    ) -> str:
        """Return the diagnostic result."""

        raise NotImplementedError

    def hallazgos_secundarios(
        self,
        variants: list[str],
        excluded_pathologies: list[str],
    ) -> list[dict]:
        """Return relevant secondary findings."""

        raise NotImplementedError


class ApigenSimulador(ApigenIntegracion):
    """Provide simulated data for isolated development and tests."""

    def genes_por_patologia(
        self,
        patologia: str,
        con_hallazgos_secundarios: bool = False,
    ) -> list[str]:
        return ["GLA"] + (
            ["ACMG-1"]
            if con_hallazgos_secundarios
            else []
        )

    def listar_patologias(self) -> list[dict]:
        return [
            {
                "codigo": "ASMD",
                "nombre": "Deficiencia de esfingomielinasa ácida",
            },
            {
                "codigo": "FABRY",
                "nombre": "Enfermedad de Fabry",
            },
            {
                "codigo": "GAUCHER",
                "nombre": "Enfermedad de Gaucher",
            },
            {
                "codigo": "MPS1",
                "nombre": "Mucopolisacaridosis tipo 1",
            },
            {
                "codigo": "MPS2",
                "nombre": "Mucopolisacaridosis tipo 2",
            },
            {
                "codigo": "POMPE",
                "nombre": "Enfermedad de Pompe",
            },
        ]

    def buscar_genes(self, prefijo: str) -> list[str]:
        genes = [
            "GAA",
            "GBA1",
            "GLA",
            "IDS",
            "IDUA",
            "SMPD1",
        ]

        return [
            gene
            for gene in genes
            if gene.startswith(prefijo.upper())
        ]

    def variantes_por_gen(self, gen: str) -> list[dict]:
        return [
            {
                "variante": f"{gen}:c.1A>G",
                "clasificacion": "VUS",
            }
        ]

    def confirmar_diagnostico(
        self,
        patologia: str,
        variantes: list[str],
    ) -> bool:
        return bool(variantes)

    def resultado_diagnostico(
        self,
        pathology: str,
        variants: list[str],
    ) -> str:
        return (
            "positivo"
            if self.confirmar_diagnostico(
                pathology,
                variants,
            )
            else "negativo"
        )

    def hallazgos_secundarios(
        self,
        variants: list[str],
        excluded_pathologies: list[str],
    ) -> list[dict]:
        return []


class ApigenReal(ApigenIntegracion):
    """HTTP client for the real APIGen PostgREST API."""

    def _headers(self) -> dict:
        return {
            "apikey": get_settings().apigen_apikey
        }

    def _base(self) -> str:
        return get_settings().apigen_url.rstrip("/")

    # ========================================================
    # EXISTING OPERATIONS
    # ========================================================

    def genes_por_patologia(
        self,
        patologia: str,
        con_hallazgos_secundarios: bool = False,
    ) -> list[str]:
        response = httpx.post(
            f"{self._base()}/rpc/genes_por_patologia",
            json={"p_patologia": patologia},
            headers=self._headers(),
            timeout=TIMEOUT_SECONDS,
        )

        response.raise_for_status()
        genes = response.json()

        if not con_hallazgos_secundarios:
            return genes

        response = httpx.get(
            f"{self._base()}/genes_hallazgos_secundarios",
            params={"select": "gen"},
            headers=self._headers(),
            timeout=TIMEOUT_SECONDS,
        )

        response.raise_for_status()

        return genes + [
            row["gen"]
            for row in response.json()
            if row["gen"] not in genes
        ]

    def listar_patologias(self) -> list[dict]:
        response = httpx.post(
            f"{self._base()}/rpc/listar_patologias",
            json={},
            headers=self._headers(),
            timeout=TIMEOUT_SECONDS,
        )

        response.raise_for_status()

        return [
            {
                "codigo": row["codigo"],
                "nombre": row["nombre"],
            }
            for row in response.json()
        ]

    def buscar_genes(self, prefijo: str) -> list[str]:
        response = httpx.get(
            f"{self._base()}/gen",
            params={
                "simbolo": f"ilike.{prefijo}*",
                "select": "simbolo",
                "limit": GENE_SEARCH_LIMIT,
            },
            headers=self._headers(),
            timeout=TIMEOUT_SECONDS,
        )

        response.raise_for_status()

        return [
            row["simbolo"]
            for row in response.json()
        ]

    # ========================================================
    # HTTP REQUEST MANAGEMENT
    # ========================================================

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        payload: dict | None = None,
        extra_headers: dict | None = None,
    ) -> httpx.Response:
        if not self._base() or not self._headers()["apikey"]:
            raise ApigenIntegrationError(
                "APIGen no está configurado."
            )

        headers = self._headers()

        if extra_headers:
            headers.update(extra_headers)

        try:
            response = httpx.request(
                method,
                f"{self._base()}{path}",
                params=params,
                json=payload,
                headers=headers,
                timeout=TIMEOUT_SECONDS,
                follow_redirects=False,
            )

        except httpx.RequestError as exc:
            raise ApigenIntegrationError(
                "APIGen no responde."
            ) from exc

        if response.status_code == 400:
            try:
                body = response.json()

                message = (
                    body.get("message")
                    if isinstance(body, dict)
                    else None
                )

            except ValueError:
                message = None

            raise ApigenIntegrationError(
                message or "Solicitud inválida a APIGen.",
                status_code=400,
            )

        if not response.is_success:
            raise ApigenIntegrationError(
                "No se pudo completar la consulta a APIGen."
            )

        return response

    def _read_json(
        self,
        response: httpx.Response,
    ):
        try:
            return response.json()

        except ValueError as exc:
            raise ApigenIntegrationError(
                "APIGen devolvió una respuesta inválida."
            ) from exc

    # ========================================================
    # VARIANT CATALOG
    # ========================================================

    def _normalize_variant(
        self,
        row: dict,
    ) -> dict:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not isinstance(row.get("hgvs_c"), str)
            or not isinstance(row.get("clasificacion"), str)
        ):
            raise ApigenIntegrationError(
                "APIGen devolvió una variante inválida."
            )

        return {
            "variante": row["id"],
            "hgvs_c": row["hgvs_c"],
            "proteina": row.get("proteina"),
            "clasificacion": row["clasificacion"],
        }

    def buscar_variantes(
        self,
        gene: str,
        search: str = "",
        limit: int = VARIANT_PAGE_SIZE,
        offset: int = 0,
    ) -> dict:
        gene = gene.strip().upper()
        search = search.strip()

        if not gene:
            raise ApigenIntegrationError(
                "Debe indicar un gen.",
                status_code=400,
            )

        if limit < 1 or limit > VARIANT_PAGE_SIZE:
            raise ApigenIntegrationError(
                "El límite debe estar entre 1 y 50.",
                status_code=400,
            )

        if offset < 0:
            raise ApigenIntegrationError(
                "El desplazamiento no puede ser negativo.",
                status_code=400,
            )

        params = {
            "gen": f"eq.{gene}",
            "select": "id,hgvs_c,proteina,clasificacion",
            "order": "id.asc",
            "limit": limit,
            "offset": offset,
        }

        if search:
            params["hgvs_c"] = f"ilike.*{search}*"

        response = self._request(
            "GET",
            "/variantes",
            params=params,
            extra_headers={
                "Prefer": "count=exact",
            },
        )

        rows = self._read_json(response)

        if not isinstance(rows, list):
            raise ApigenIntegrationError(
                "APIGen devolvió un catálogo inválido."
            )

        items = [
            self._normalize_variant(row)
            for row in rows
        ]

        content_range = response.headers.get(
            "Content-Range",
            "",
        )

        try:
            total = int(
                content_range.rsplit("/", 1)[1]
            )

            if total < 0:
                raise ValueError

        except (ValueError, IndexError) as exc:
            raise ApigenIntegrationError(
                "APIGen no informó el total de variantes."
            ) from exc

        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def variantes_por_gen(
        self,
        gen: str,
    ) -> list[dict]:
        variants = []
        offset = 0

        while True:
            page = self.buscar_variantes(
                gene=gen,
                limit=VARIANT_PAGE_SIZE,
                offset=offset,
            )

            items = page["items"]

            if not items:
                break

            variants.extend(items)
            offset += len(items)

            if offset >= page["total"]:
                break

        return variants

    # ========================================================
    # DIAGNOSTIC OPERATIONS
    # ========================================================

    def confirmar_diagnostico(
        self,
        patologia: str,
        variantes: list[str],
    ) -> bool:
        response = self._request(
            "POST",
            "/rpc/confirma_diagnostico",
            payload={
                "p_patologia": patologia,
                "p_variantes": variantes,
                "p_grupo_id": "grupo5",
            },
        )

        result = self._read_json(response)

        if not isinstance(result, bool):
            raise ApigenIntegrationError(
                "APIGen devolvió una confirmación inválida."
            )

        return result

    def resultado_diagnostico(
        self,
        pathology: str,
        variants: list[str],
    ) -> str:
        response = self._request(
            "POST",
            "/rpc/resultado_diagnostico",
            payload={
                "p_patologia": pathology,
                "p_variantes": variants,
                "p_grupo_id": "grupo5",
            },
        )

        result = self._read_json(response)

        if (
            not isinstance(result, str)
            or result not in VALID_DIAGNOSTIC_RESULTS
        ):
            raise ApigenIntegrationError(
                "APIGen devolvió un diagnóstico inválido."
            )

        return result

    def hallazgos_secundarios(
        self,
        variants: list[str],
        excluded_pathologies: list[str],
    ) -> list[dict]:
        response = self._request(
            "POST",
            "/rpc/hallazgos_secundarios",
            payload={
                "p_variantes": variants,
                "p_excluir_patologias": excluded_pathologies,
            },
        )

        result = self._read_json(response)

        if (
            not isinstance(result, list)
            or not all(
                isinstance(item, dict)
                for item in result
            )
        ):
            raise ApigenIntegrationError(
                "APIGen devolvió hallazgos secundarios inválidos."
            )

        return result


def obtener_apigen() -> ApigenIntegracion:
    if get_settings().integracion_apigen == "real":
        return ApigenReal()

    return ApigenSimulador()