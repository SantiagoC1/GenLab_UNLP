<script setup lang="ts">
import { computed } from 'vue'
import { formatNumber, formatRate, formatUsd } from '../lib/format'
import type { Metrics } from '../lib/types'

const props = defineProps<{ metrics: Metrics }>()

const cards = computed(() => [
  { label: 'Estudios', value: String(props.metrics.studies), big: true },
  {
    label: 'Presupuestado',
    value: formatUsd(props.metrics.budget_usd),
    hint: 'Incluye lo que se factura a obras sociales, que no cuenta como cobrado.',
  },
  {
    label: 'Cobrado',
    value: formatUsd(props.metrics.collected_usd),
    hint: 'Pagos de pacientes, en el mes en que se pidió el estudio y no en el del pago.',
  },
  {
    label: 'Descuento por cupones',
    value: formatUsd(props.metrics.coupon_discount_usd),
    hint: 'Presupuestado menos cobrado, en los estudios que usaron un cupón.',
  },
  {
    label: 'Días de solicitud a resultado',
    value: formatNumber(props.metrics.avg_days_to_result),
    hint: 'Promedio de los estudios que ya tienen resultado.',
  },
  {
    label: 'Tasa de rechazo',
    value: formatRate(props.metrics.rejection_rate),
    hint: 'Estudios cuya última autorización de obra social fue rechazada.',
  },
  {
    label: 'Tasa de remuestreo',
    value: formatRate(props.metrics.resampling_rate),
    hint: 'Estudios con al menos un remuestreo.',
  },
  { label: 'Pompe urgentes', value: String(props.metrics.pompe_urgent) },
  {
    label: 'Genes por estudio',
    value: formatNumber(props.metrics.avg_genes),
    hint: 'Promedio de los estudios con presupuesto.',
  },
])
</script>

<template>
  <section aria-label="Indicadores" class="cards">
    <article v-for="card in cards" :key="card.label" class="panel" :class="{ big: card.big }">
      <p class="muted">{{ card.label }}</p>
      <p class="value">{{ card.value }}</p>
      <p v-if="card.hint" class="hint muted">{{ card.hint }}</p>
    </article>
  </section>
</template>

<style scoped>
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
  gap: 0.8rem;
}
.cards p {
  margin: 0;
}
.value {
  font-size: 1.5rem;
  font-weight: 600;
  letter-spacing: -0.015em;
  margin-top: 0.3rem;
}
.cards .hint {
  font-size: 0.75rem;
  line-height: 1.35;
  margin-top: 0.4rem;
}
.big {
  border-left: 4px solid var(--brand);
}
.big .value {
  font-size: 2rem;
  color: var(--brand);
}
</style>
