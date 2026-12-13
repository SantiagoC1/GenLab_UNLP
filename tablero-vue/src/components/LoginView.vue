<script setup lang="ts">
import { ref } from 'vue'
import { api, errorMessage } from '../lib/api'
import { ALLOWED_ROLES, getDeviceId, saveSession } from '../lib/session'
import BrandLogo from './BrandLogo.vue'
import ThemeToggle from './ThemeToggle.vue'

interface SessionResponse {
  access_token: string
  role: string
  must_change_password: boolean
}

interface LoginResponse {
  state: 'authenticated' | 'code_sent'
  session: SessionResponse | null
  challenge: string | null
}

const email = ref('')
const password = ref('')
const code = ref('')
const challenge = ref<string | null>(null)
const error = ref('')
const busy = ref(false)

/**
 * Guarda la sesión. El rol ya lo revisó el backend en el primer paso, antes de mandar el código;
 * acá solo falta que no tenga que cambiar la contraseña inicial.
 */
function accept(response: SessionResponse): void {
  if (response.must_change_password) {
    error.value = 'Primero cambiá tu contraseña ingresando en la plataforma GenLab.'
    return
  }
  saveSession({ token: response.access_token, role: response.role, email: email.value })
}

/**
 * Paso 1: correo y contraseña. Se mandan los roles que admite el tablero para que el backend
 * rechace a los demás antes de enviar el código por mail.
 */
async function submitCredentials(): Promise<void> {
  error.value = ''
  busy.value = true
  try {
    const result = await api<LoginResponse>('/acceso/login', {
      method: 'POST',
      body: JSON.stringify({
        email: email.value,
        password: password.value,
        device_id: getDeviceId(),
        allowed_roles: ALLOWED_ROLES,
      }),
    })
    if (result.state === 'authenticated' && result.session) accept(result.session)
    else challenge.value = result.challenge
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}

/** Paso 2: el código del mail, junto con el desafío que devolvió el paso 1. */
async function submitCode(): Promise<void> {
  error.value = ''
  busy.value = true
  try {
    const result = await api<SessionResponse>('/acceso/verify-code', {
      method: 'POST',
      body: JSON.stringify({
        email: email.value,
        code: code.value,
        challenge: challenge.value,
        device_id: getDeviceId(),
      }),
    })
    accept(result)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login">
    <form
      class="panel"
      @submit.prevent="challenge ? submitCode() : submitCredentials()"
      aria-labelledby="login-title"
    >
      <div class="top">
        <BrandLogo class="logo" />
        <ThemeToggle />
      </div>
      <h1 id="login-title">Tablero de gerencia</h1>
      <p class="muted">Ingresá con tu cuenta de GenLab.</p>

      <template v-if="!challenge">
        <label class="field">
          Correo electrónico
          <input v-model="email" type="email" autocomplete="username" required />
        </label>
        <label class="field">
          Contraseña
          <input v-model="password" type="password" autocomplete="current-password" required />
        </label>
      </template>
      <template v-else>
        <p>Te mandamos un código por correo a {{ email }}.</p>
        <label class="field">
          Código de verificación
          <input v-model="code" inputmode="numeric" autocomplete="one-time-code" required />
        </label>
      </template>

      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="primary" type="submit" :disabled="busy">
        {{ challenge ? 'Verificar código' : 'Ingresar' }}
      </button>
    </form>
  </main>
</template>

<style scoped>
.login {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 1rem;
}
form {
  width: min(24rem, 100%);
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  padding: 2rem;
}
.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.logo {
  height: 4rem;
  width: auto;
}
</style>
