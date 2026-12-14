<script setup lang="ts">
defineProps<{ description: string }>()
</script>

<template>
  <div class="empty-state" role="status">
    <p>No se obtuvieron resultados de {{ description.toLowerCase() }} en el rango seleccionado.</p>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 14rem;
  padding: 1.5rem;
  text-align: center;
  color: var(--ink-soft);
}

.empty-state p {
  max-width: 28rem;
  margin: 0;
  font-size: 0.95rem;
  line-height: 1.6;
}
</style>
