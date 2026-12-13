<script setup lang="ts">
import { computed } from 'vue'
import { theme } from '../lib/theme'

const source = computed(() => `/brand/01_horizontal_${theme.value}_transparente.svg`)
</script>

<template>
  <img :src="source" alt="GenLab" />
</template>
