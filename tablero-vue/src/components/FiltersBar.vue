<script setup lang="ts">
import type { Filters, FiltersOut } from '../lib/types'

const filters = defineModel<Filters>({ required: true })
defineProps<{ options: FiltersOut }>()

/** Deja los cuatro filtros vacíos. */
function clear(): void {
  filters.value = { since: '', until: '', doctorId: '', pathologyId: '' }
}
</script>

<template>
  <form class="panel filters" aria-label="Filtros" @submit.prevent>
    <label class="field">
      Desde
      <input v-model="filters.since" type="date" />
    </label>
    <label class="field">
      Hasta
      <input v-model="filters.until" type="date" />
    </label>
    <label class="field">
      Médico
      <select v-model="filters.doctorId">
        <option value="">Todos</option>
        <option v-for="doctor in options.doctors" :key="doctor.id" :value="doctor.id">
          {{ doctor.name }}
        </option>
      </select>
    </label>
    <label class="field">
      Patología
      <select v-model="filters.pathologyId">
        <option value="">Todas</option>
        <option v-for="pathology in options.pathologies" :key="pathology.id" :value="pathology.id">
          {{ pathology.name }}
        </option>
      </select>
    </label>
    <button type="button" @click="clear">Limpiar filtros</button>
  </form>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: flex-end;
}
</style>
