const STATE_LABELS: Record<string, string> = {
  TurnoSacado: 'Turno sacado',
  ListoParaRetirar: 'Listo para retirar',
  EnCaminoAlLaboratorioCentral: 'En camino al laboratorio central',
  EnLaboratorioCentral: 'En laboratorio central',
  EnViajeACorea: 'En viaje a Corea',
  EnElAreaDeBioinformatica: 'En el área de bioinformática',
  EnAnalisisPorUnBioinformatico: 'En análisis por un bioinformático',
  ResultadoDisponible: 'Resultado disponible',
}

/** El estado del estudio como se lee en pantalla; los de una sola palabra quedan igual. */
export function stateLabel(state: string): string {
  return STATE_LABELS[state] ?? state
}
