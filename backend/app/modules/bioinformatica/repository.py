import base64
import json
import mimetypes
import re
from uuid import uuid4

from app.database import supabase_admin

RAW_DATA_BUCKET = "study-raw-data"
RESULTS_BUCKET = "study-results"

AVAILABLE_STATE = "EnElAreaDeBioinformatica"
IN_TRANSIT_STATE = "EnViajeACorea"
ANALYSIS_STATE = "EnAnalisisPorUnBioinformatico"
RESULT_STATE = "ResultadoDisponible"


class BioinformaticsRepository:
    def __init__(self, client=None):
        self.client = client if client is not None else supabase_admin

        if self.client is None:
            raise RuntimeError("Supabase service role client is not configured.")

    # ========================================================
    # STUDIES
    # ========================================================

    def get_study(self, study_id: int) -> dict | None:
        rows = self.client.table("studies").select("*").eq("id", study_id).limit(1).execute().data

        return rows[0] if rows else None

    def list_studies_in_transit(self) -> list[dict]:
        return (
            self.client.table("studies")
            .select("*")
            .eq("state", IN_TRANSIT_STATE)
            .order("pompe_urgent", desc=True)
            .order("state_changed_at")
            .order("id")
            .execute()
            .data
        )

    def list_available_studies(self) -> list[dict]:
        return (
            self.client.table("studies")
            .select("*")
            .eq("state", AVAILABLE_STATE)
            .order("pompe_urgent", desc=True)
            .order("state_changed_at")
            .order("id")
            .execute()
            .data
        )

    def get_study_genes(self, study_id: int) -> list[dict]:
        return (
            self.client.table("study_genes")
            .select("gene, origin, analysis_id")
            .eq("study_id", study_id)
            .order("gene")
            .execute()
            .data
        )

    def get_study_pathologies(self, study_id: int) -> list[dict]:
        return (
            self.client.table("study_pathologies")
            .select("pathology_id, pathologies(*)")
            .eq("study_id", study_id)
            .execute()
            .data
        )

    # ========================================================
    # PATIENTS AND USERS
    # ========================================================

    def get_patient(self, patient_id: str) -> dict | None:
        rows = (
            self.client.table("patients").select("*").eq("id", patient_id).limit(1).execute().data
        )

        return rows[0] if rows else None

    def get_user(self, user_id: str) -> dict | None:
        rows = (
            self.client.table("users")
            .select("id, email, first_name, last_name, role")
            .eq("id", user_id)
            .limit(1)
            .execute()
            .data
        )

        return rows[0] if rows else None

    # ========================================================
    # RAW DATA
    # ========================================================

    def list_raw_data(self, study_id: int) -> list[dict]:
        return (
            self.client.table("raw_data")
            .select("*")
            .eq("study_id", study_id)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .execute()
            .data
        )

    def get_latest_raw_data(
        self,
        study_id: int,
    ) -> dict | None:
        rows = (
            self.client.table("raw_data")
            .select("*")
            .eq("study_id", study_id)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .limit(1)
            .execute()
            .data
        )

        return rows[0] if rows else None

    def get_latest_resampling(
        self,
        study_id: int,
    ) -> dict | None:
        rows = (
            self.client.table("resamplings")
            .select("*")
            .eq("study_id", study_id)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .limit(1)
            .execute()
            .data
        )

        return rows[0] if rows else None

    def attach_raw_data(
        self,
        study_id: int,
        file_path: str,
        attached_by: str,
    ) -> dict:
        return self._execute_rpc(
            "attach_study_raw_data",
            {
                "p_study_id": study_id,
                "p_file_path": file_path,
                "p_attached_by": attached_by,
            },
        )

    # ========================================================
    # ANALYSES
    # ========================================================

    def get_analysis(
        self,
        analysis_id: int,
    ) -> dict | None:
        rows = (
            self.client.table("analyses").select("*").eq("id", analysis_id).limit(1).execute().data
        )

        return rows[0] if rows else None

    def get_open_analysis(
        self,
        study_id: int,
    ) -> dict | None:
        rows = (
            self.client.table("analyses")
            .select("*")
            .eq("study_id", study_id)
            .is_("finished_at", "null")
            .limit(1)
            .execute()
            .data
        )

        return rows[0] if rows else None

    def list_assigned_analyses(
        self,
        bioinformatician_id: str,
    ) -> list[dict]:
        return (
            self.client.table("analyses")
            .select("*")
            .eq(
                "bioinformatician_id",
                bioinformatician_id,
            )
            .is_("finished_at", "null")
            .order("started_at")
            .order("id")
            .execute()
            .data
        )

    def list_study_analyses(
        self,
        study_id: int,
    ) -> list[dict]:
        return (
            self.client.table("analyses")
            .select("*")
            .eq("study_id", study_id)
            .order("started_at", desc=True)
            .order("id", desc=True)
            .execute()
            .data
        )

    def get_latest_result(
        self,
        study_id: int,
    ) -> dict | None:
        rows = (
            self.client.table("analyses")
            .select("*")
            .eq("study_id", study_id)
            .not_.is_("finished_at", "null")
            .not_.is_("result_pdf_path", "null")
            .order("finished_at", desc=True)
            .order("id", desc=True)
            .limit(1)
            .execute()
            .data
        )

        return rows[0] if rows else None

    def assign_analysis(
        self,
        study_id: int,
        bioinformatician_id: str,
    ) -> dict:
        return self._execute_rpc(
            "assign_study_analysis",
            {
                "p_study_id": study_id,
                "p_bioinformatician_id": (bioinformatician_id),
            },
        )

    def complete_analysis(
        self,
        analysis_id: int,
        bioinformatician_id: str,
        result_pdf_path: str,
        expected_variants: list[dict],
    ) -> dict:
        return self._execute_rpc(
            "complete_study_analysis",
            {
                "p_analysis_id": analysis_id,
                "p_bioinformatician_id": bioinformatician_id,
                "p_result_pdf_path": result_pdf_path,
                "p_expected_variants": expected_variants,
            },
        )

    # ========================================================
    # VARIANTS
    # ========================================================

    def list_variants(
        self,
        analysis_id: int,
    ) -> list[dict]:
        return (
            self.client.table("variants")
            .select("*")
            .eq("analysis_id", analysis_id)
            .order("gene")
            .order("id")
            .execute()
            .data
        )

    def register_variant(
        self,
        analysis_id: int,
        bioinformatician_id: str,
        gene: str,
        variant: str,
        classification: str,
        copies: int = 1,
    ) -> dict:
        return self._execute_rpc(
            "register_analysis_variant",
            {
                "p_analysis_id": analysis_id,
                "p_bioinformatician_id": (bioinformatician_id),
                "p_gene": gene,
                "p_variant": variant,
                "p_classification": classification,
                "p_copies": copies,
            },
        )

    def remove_variant(
        self,
        analysis_id: int,
        variant_id: int,
        bioinformatician_id: str,
    ) -> dict:
        return self._execute_rpc(
            "remove_analysis_variant",
            {
                "p_analysis_id": analysis_id,
                "p_variant_id": variant_id,
                "p_bioinformatician_id": (bioinformatician_id),
            },
        )

    # ========================================================
    # PRIVATE STORAGE
    # ========================================================

    def upload_raw_data(
        self,
        study_id: int,
        content: bytes,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        safe_filename = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        safe_filename = re.sub(r"[\x00-\x1f\x7f]", "", safe_filename).strip()

        if safe_filename in ("", ".", ".."):
            safe_filename = f"study-{study_id}-raw-data.bin"

        guessed_content_type, _ = mimetypes.guess_type(safe_filename)

        safe_content_type = content_type or guessed_content_type or "application/octet-stream"

        if not re.fullmatch(
            r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+",
            safe_content_type,
        ):
            safe_content_type = "application/octet-stream"

        metadata = json.dumps(
            {
                "filename": safe_filename,
                "content_type": safe_content_type,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")

        encoded_metadata = base64.urlsafe_b64encode(metadata).decode("ascii").rstrip("=")

        file_path = f"studies/{study_id}/{uuid4().hex}/v1-{encoded_metadata}"

        self.client.storage.from_(RAW_DATA_BUCKET).upload(
            path=file_path,
            file=content,
            file_options={
                "content-type": safe_content_type,
                "upsert": "false",
            },
        )

        return file_path

    def download_raw_data(
        self,
        file_path: str,
    ) -> bytes:
        return self.client.storage.from_(RAW_DATA_BUCKET).download(file_path)

    def get_raw_data_metadata(
        self,
        file_path: str,
    ) -> tuple[str | None, str]:
        path_parts = file_path.split("/")

        default_metadata = (
            None,
            "application/octet-stream",
        )

        if len(path_parts) != 4:
            return default_metadata

        encoded_metadata = path_parts[-1]

        if not encoded_metadata.startswith("v1-"):
            return default_metadata

        encoded_metadata = encoded_metadata[3:]
        padding = "=" * (-len(encoded_metadata) % 4)

        try:
            decoded_metadata = base64.urlsafe_b64decode(encoded_metadata + padding)

            metadata = json.loads(decoded_metadata.decode("utf-8"))

            if not isinstance(metadata, dict):
                return default_metadata

            filename = metadata.get("filename")
            content_type = metadata.get("content_type")

            if not isinstance(filename, str):
                return default_metadata

            filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
            filename = re.sub(r"[\x00-\x1f\x7f]", "", filename).strip()

            if filename in ("", ".", ".."):
                return default_metadata

            if not isinstance(content_type, str) or not re.fullmatch(
                r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+",
                content_type,
            ):
                content_type = "application/octet-stream"

            return filename, content_type

        except (ValueError, UnicodeError):
            return default_metadata

    def remove_raw_data_file(
        self,
        file_path: str,
    ) -> None:
        self.client.storage.from_(RAW_DATA_BUCKET).remove([file_path])

    def upload_result(
        self,
        study_id: int,
        analysis_id: int,
        content: bytes,
    ) -> str:
        file_path = f"studies/{study_id}/analyses/{analysis_id}/{uuid4().hex}.pdf"

        self.client.storage.from_(RESULTS_BUCKET).upload(
            path=file_path,
            file=content,
            file_options={
                "content-type": "application/pdf",
                "upsert": "false",
            },
        )

        return file_path

    def download_result(
        self,
        file_path: str,
    ) -> bytes:
        return self.client.storage.from_(RESULTS_BUCKET).download(file_path)

    def remove_result_file(
        self,
        file_path: str,
    ) -> None:
        self.client.storage.from_(RESULTS_BUCKET).remove([file_path])

    # ========================================================
    # DATABASE RPC
    # ========================================================

    def _execute_rpc(
        self,
        function_name: str,
        parameters: dict,
    ) -> dict:
        response = self.client.rpc(
            function_name,
            parameters,
        ).execute()

        if not isinstance(response.data, dict):
            raise RuntimeError("Invalid bioinformatics RPC response.")

        return response.data

    def get_analyzed_genes(
        self,
        study_id: int,
    ) -> list[str]:
        analyses = self.list_study_analyses(study_id)

        analysis_ids = [
            analysis["id"]
            for analysis in analyses
            if analysis.get("finished_at")
            and analysis.get("outcome")
            in (
                "Negativo",
                "ConVariantes",
            )
        ]

        if not analysis_ids:
            return []

        response = (
            self.client.table("analysis_genes")
            .select("gene")
            .in_("analysis_id", analysis_ids)
            .execute()
        )

        return sorted({row["gene"].strip().upper() for row in response.data})

    def get_pending_reanalysis(
        self,
        study_id: int,
    ) -> dict | None:
        response = (
            self.client.table("reanalysis_requests")
            .select("*")
            .eq("study_id", study_id)
            .eq("status", "PendingDefinition")
            .limit(1)
            .execute()
        )

        return response.data[0] if response.data else None

    def request_reanalysis(
        self,
        study_id: int,
        user_id: str,
        pathology_code: str,
        pathology_name: str,
        candidate_genes: list[str],
    ) -> dict:
        return self._execute_rpc(
            "request_study_reanalysis",
            {
                "p_study_id": study_id,
                "p_requested_by": user_id,
                "p_pathology_code": pathology_code,
                "p_pathology_name": pathology_name,
                "p_candidate_genes": candidate_genes,
            },
        )


def get_repository() -> BioinformaticsRepository:
    return BioinformaticsRepository()
