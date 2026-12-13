"""The dashboard source over the in-memory repositories (`DEV_AUTH=true`).

The in-memory studies do not keep a creation date, so the indicators that need it come out empty:
the dashboard shows its empty state instead of inventing dates.
"""

from app.core.enums import EstadoEstudio
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.tablero.source import (
    AuthorizationRow,
    BudgetRow,
    DashboardSource,
    PaymentRow,
    Snapshot,
    StudyRow,
    Transition,
)


class MemorySource(DashboardSource):
    def load(self) -> Snapshot:
        repository = obtener_repositorio()
        snapshot = Snapshot()
        for study in repository.listar_por_estados(list(EstadoEstudio)):
            last_change = study.historial[-1].en if study.historial else None
            snapshot.studies.append(
                StudyRow(study.id, study.paciente, study.estado.value, None, last_change)
            )
            for change in study.historial:
                snapshot.transitions.append(
                    Transition(
                        study.id,
                        None if change.desde is None else change.desde.value,
                        change.hacia.value,
                        change.en,
                    )
                )
            if study.presupuesto_importe_usd is not None:
                coupon = study.cupon_aplicado
                snapshot.budgets.append(
                    BudgetRow(
                        study.id,
                        study.presupuesto_importe_usd,
                        study.presupuesto_emitido_en,
                        None if coupon is None else coupon.descuento,
                    )
                )
            if study.cobertura is not None:
                snapshot.authorizations.append(
                    AuthorizationRow(
                        study.id,
                        study.cobertura.obra_social,
                        study.cobertura.estado,
                        study.cobertura.elegida_en,
                    )
                )
        for entry in repository.listar_asientos():
            snapshot.payments.append(
                PaymentRow(
                    entry.estudio_id, entry.importe_usd, entry.metodo, entry.fecha, entry.cupon
                )
            )
        return snapshot
