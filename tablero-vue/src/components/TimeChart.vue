<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { chartBase, gridLine } from '../lib/echarts'
import { formatUsd } from '../lib/format'
import type { Group } from '../lib/types'
import ChartEmptyState from './ChartEmptyState.vue'

export type TimeMetric = 'studies' | 'collected_usd' | 'budget_usd'

const props = defineProps<{ groups: Group[]; metric: TimeMetric; label: string }>()
const emit = defineEmits<{ drill: [key: string] }>()

/** Opciones de ECharts: una columna por año, mes o día, según el nivel que se esté viendo. */
const option = computed(() => ({
  ...chartBase(),
  tooltip: {
    trigger: 'axis',
    valueFormatter: (value: number) =>
      props.metric === 'studies' ? String(value) : formatUsd(value),
  },
  grid: { left: 60, right: 16, top: 16, bottom: 40 },
  xAxis: { type: 'category', data: props.groups.map((group) => group.label) },
  yAxis: { type: 'value', splitLine: gridLine() },
  series: [{ type: 'bar', name: props.label, data: props.groups.map((g) => g[props.metric]) }],
}))

/** Un clic en una columna baja un nivel: del año al mes y del mes al día. */
function onClick(params: { dataIndex: number }): void {
  emit('drill', props.groups[params.dataIndex].key)
}
</script>

<template>
  <ChartEmptyState v-if="groups.length === 0" :description="label" />
  <VChart
    v-else
    :option="option"
    autoresize
    class="chart"
    role="img"
    :aria-label="`Gráfico de columnas: ${label}`"
    @click="onClick"
  />
</template>

<style scoped>
.chart {
  height: 18rem;
}
</style>
