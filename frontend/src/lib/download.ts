import { API_URL, ApiError, handleInvalidSession, request } from './api'
import { readSession } from './session'

// REUTILIZABLE: baja un archivo que el backend protege con la sesión (por ejemplo un PDF).
// Un enlace común no sirve porque el navegador no manda el token en una navegación.
export async function downloadFile(path: string, fileName: string): Promise<void> {
  const session = readSession()
  const response = await request(`${API_URL}${path}`, {
    headers: session ? { Authorization: `Bearer ${session.token}` } : {},
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    handleInvalidSession(response.status, body.code)
    throw new ApiError(response.status, body.detalle ?? response.statusText, body.code)
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
