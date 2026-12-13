import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { ToastProvider } from './components/ToastProvider'
import './index.css'
import { shouldRetryQuery } from './lib/api'
import { followSystemTheme, syncThemeFromStorage } from './lib/theme'
import { RolProvider } from './roles/RolProvider'

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: shouldRetryQuery } } })

// index.html already applied the saved theme before the first paint: this keeps the state of the
// app in step with it and follows the operating system while the choice is "Sistema".
syncThemeFromStorage()
followSystemTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <RolProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </RolProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
