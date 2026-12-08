import logging

from app.core.enums import Rol
from app.modules.avisos.servicio import obtener_servicio
from app.modules.bioinformatica.repository import (
    BioinformaticsRepository,
)


logger = logging.getLogger(__name__)


def notify_raw_data_available(
    study_id: int,
    raw_data_id: int,
) -> bool:
    event_key = (
        f"bioinformatics-raw-data-{raw_data_id}"
    )

    message = (
        f"El estudio N.º {study_id} se encuentra "
        "disponible para su análisis. "
        "Ingresá a GenLab para consultar "
        "los estudios pendientes."
    )

    try:
        service = obtener_servicio()

        recipients = service.listar_destinatarios_por_rol(
            Rol.BIOINFORMATICO
        )

    except Exception:
        logger.exception(
            "Could not retrieve bioinformaticians "
            "for study %s",
            study_id,
        )

        return False

    active_recipients = {
        recipient.id: recipient
        for recipient in recipients
        if not recipient.bloqueado
    }

    if not active_recipients:
        logger.warning(
            "No active bioinformaticians found "
            "for study %s",
            study_id,
        )

        return False

    all_notified = True

    for recipient in active_recipients.values():
        try:
            notified = service.notify_study(
                recipient=recipient.email,
                message=message,
                study_id=study_id,
                event_key=event_key,
            )

            if not notified:
                all_notified = False

                logger.warning(
                    "Notification could not be confirmed "
                    "for raw data %s and user %s",
                    raw_data_id,
                    recipient.id,
                )

        except Exception:
            all_notified = False

            logger.exception(
                "Could not notify user %s "
                "about raw data %s",
                recipient.id,
                raw_data_id,
            )

    return all_notified


def notify_analysis_result_available(
    repository: BioinformaticsRepository,
    study_id: int,
    analysis_id: int,
) -> bool:
    message = (
        f"El resultado del estudio N.º {study_id} "
        "ya se encuentra disponible. "
        "Ingresá a GenLab para consultarlo."
    )

    try:
        study = repository.get_study(
            study_id
        )

        if not study:
            logger.warning(
                "Study %s not found while "
                "preparing result notifications",
                study_id,
            )

            return False

        service = obtener_servicio()

    except Exception:
        logger.exception(
            "Could not prepare notifications "
            "for analysis %s",
            analysis_id,
        )

        return False

    all_notified = True

    for recipient_type in (
        "physician",
        "patient",
    ):
        try:
            if recipient_type == "physician":
                recipient = repository.get_user(
                    study["requested_by"]
                )

            else:
                patient = repository.get_patient(
                    study["patient_id"]
                )

                account_user_id = (
                    patient.get("account_user_id")
                    if patient
                    else None
                )

                recipient = (
                    repository.get_user(
                        account_user_id
                    )
                    if account_user_id
                    else None
                )

            if (
                not recipient
                or not recipient.get("email")
            ):
                all_notified = False

                logger.warning(
                    "Missing %s account for study %s",
                    recipient_type,
                    study_id,
                )

                continue

            event_key = (
                f"bioinformatics-result-"
                f"{analysis_id}-{recipient_type}"
            )

            notified = service.notify_study(
                recipient=recipient["email"],
                message=message,
                study_id=study_id,
                event_key=event_key,
            )

            if not notified:
                all_notified = False

                logger.warning(
                    "Result notification could not "
                    "be confirmed for analysis %s "
                    "and recipient type %s",
                    analysis_id,
                    recipient_type,
                )

        except Exception:
            all_notified = False

            logger.exception(
                "Could not notify %s about "
                "analysis %s",
                recipient_type,
                analysis_id,
            )

    return all_notified