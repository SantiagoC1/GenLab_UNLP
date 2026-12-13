import { createApp } from 'vue'
import App from './App.vue'
import { applyTheme, theme } from './lib/theme'
import './style.css'

applyTheme(theme.value)
createApp(App).mount('#app')
