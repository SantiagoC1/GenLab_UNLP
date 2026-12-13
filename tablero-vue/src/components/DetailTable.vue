<script setup lang="ts">
import { computed } from 'vue'
import { formatDate, formatNumber, formatUsd } from '../lib/format'
import { stateLabel } from '../lib/states'
import type { DetailOut } from '../lib/types'

const props = defineProps<{ detail: DetailOut; page: number; pageSize: number }>()
const emit = defineEmits<{ page: [page: number] }>()

const lastPage = computed(() => Math.max(1, Math.ceil(props.detail.total / props.pageSize)))
</script>

<template>
  <div>
    <div class="scroll">
      <table>
        <caption class="muted">
          {{
            detail.total
          }}
          estudios, del más reciente al más antiguo
        </caption>
        <thead>
          <tr>
            <th scope="col">Estudio</th>
            <th scope="col">Fecha</th>
            <th scope="col">Paciente</th>
            <th scope="col">Médico</th>
            <th scope="col">Patología</th>
            <th scope="col">Obra social</th>
            <th scope="col">Estado</th>
            <th scope="col">Presupuesto</th>
            <th scope="col">Cobrado</th>
            <th scope="col">Días a resultado</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in detail.items" :key="item.study_id">
            <td>{{ item.study_id }}</td>
            <td>{{ formatDate(item.request_date) }}</td>
            <td>{{ item.patient }}</td>
            <td>{{ item.doctor }}</td>
            <td>{{ item.pathologies.join(', ') }}</td>
            <td>{{ item.insurer }}</td>
            <td>{{ stateLabel(item.state) }}</td>
            <td>{{ formatUsd(item.budget_usd) }}</td>
            <td>{{ formatUsd(item.collected_usd) }}</td>
            <td>{{ formatNumber(item.days_request_to_result) }}</td>
          </tr>
          <tr v-if="detail.items.length === 0">
            <td colspan="10" class="muted">No hay estudios con estos filtros.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <nav class="pager" aria-label="Páginas del detalle">
      <button :disabled="page <= 1" @click="emit('page', page - 1)">Anterior</button>
      <span>Página {{ page }} de {{ lastPage }}</span>
      <button :disabled="page >= lastPage" @click="emit('page', page + 1)">Siguiente</button>
    </nav>
  </div>
</template>

<style scoped>
.scroll {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}
caption {
  text-align: left;
  padding-bottom: 0.5rem;
}
th,
td {
  text-align: left;
  padding: 0.6rem 0.75rem;
  border-bottom: 1px solid var(--hair);
  white-space: nowrap;
}
th {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--muted);
  background: var(--panel-2);
}
.pager {
  display: flex;
  gap: 1rem;
  align-items: center;
  justify-content: flex-end;
  margin-top: 0.8rem;
}
</style>
