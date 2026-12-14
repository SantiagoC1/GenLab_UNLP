<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { chartBase, cssColor } from '../lib/echarts'
import type { Group } from '../lib/types'
import ChartEmptyState from './ChartEmptyState.vue'

const props = defineProps<{ groups: Group[] }>()

/** Opciones de ECharts: una porción por patología con la cantidad de estudios. */
const option = computed(() => ({
  ...chartBase(),
  tooltip: { trigger: 'item', formatter: '{b}: {c} estudios ({d}%)' },
  legend: { bottom: 0, type: 'scroll' },
  series: [
    {
      type: 'pie',
      radius: ['35%', '65%'],
      center: ['50%', '45%'],
      label: { color: cssColor('--ink-soft'), textBorderWidth: 0, textShadowBlur: 0 },
      data: props.groups.map((group) => ({ name: group.label, value: group.studies })),
    },
  ],
}))
</script>

<template>
  <ChartEmptyState v-if="groups.length === 0" description="estudios por patología" />
  <VChart
    v-else
    :option="option"
    autoresize
    class="chart"
    role="img"
    aria-label="Gráfico de torta: estudios por patología"
  />
</template>

<style scoped>
.chart {
  height: 18rem;
}
</style>
