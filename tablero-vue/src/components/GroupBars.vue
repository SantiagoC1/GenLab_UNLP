<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { BAR_METRICS, type BarMetric } from '../lib/bars'
import { chartBase, gridLine } from '../lib/echarts'
import type { Group } from '../lib/types'
import ChartEmptyState from './ChartEmptyState.vue'

const props = defineProps<{ groups: Group[]; metric: BarMetric; title: string }>()

const height = computed(() => `${Math.max(14, props.groups.length * 2)}rem`)

/**
 * Opciones de ECharts: una barra horizontal por grupo, en el orden en que llegan de arriba hacia
 * abajo. Los gráficos de médicos y de obras sociales los reciben ordenados por valor y el de
 * estados en el orden del circuito.
 */
const option = computed(() => {
  const { label, format } = BAR_METRICS[props.metric]
  const ordered = [...props.groups].reverse()
  return {
    ...chartBase(),
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (value: number) => format(value),
    },
    grid: { left: 8, right: 24, top: 8, bottom: 24, containLabel: true },
    xAxis: {
      type: 'value',
      ...(props.metric === 'studies' ? { minInterval: 1 } : {}),
      axisLabel: { formatter: (value: number) => format(value) },
      splitLine: gridLine(),
    },
    yAxis: {
      type: 'category',
      data: ordered.map((group) => group.label),
      axisLabel: { width: 160, overflow: 'truncate' },
    },
    series: [{ type: 'bar', name: label, data: ordered.map((group) => group[props.metric]) }],
  }
})
</script>

<template>
  <ChartEmptyState v-if="groups.length === 0" :description="title" />
  <VChart
    v-else
    :option="option"
    autoresize
    class="chart"
    :style="{ height }"
    role="img"
    :aria-label="`Gráfico de barras: ${title}`"
  />
</template>
