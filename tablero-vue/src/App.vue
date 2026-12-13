<script setup lang="ts">
import DashboardView from './components/DashboardView.vue'
import LoginView from './components/LoginView.vue'
import { session } from './lib/session'
</script>

<template>
  <DashboardView v-if="session" />
  <LoginView v-else />
</template>
