import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { ToastProvider } from './components/ToastProvider'
import './index.css'
import { RolProvider } from './roles/RolProvider'

const queryClient = new QueryClient()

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
