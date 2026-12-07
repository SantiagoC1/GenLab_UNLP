import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { SESSION_EXPIRED_EVENT } from '../lib/api'
import { clearSession, readSession } from '../lib/session'
import { RolProvider } from './RolProvider'
import { useRol } from './rol-context'

const PRIVATE_QUERY_KEY = ['private-data']

function TestConsumer() {
  const { rol, session, startSession, endSession } = useRol()

  return (
    <div>
      <span data-testid="current-role">{rol}</span>

      <span data-testid="session-status">
        {session ? 'authenticated' : 'anonymous'}
      </span>

      <button
        onClick={() =>
          startSession({
            token: 'patient-token',
            rol: 'paciente',
            mustChangePassword: false,
          })
        }
      >
        Start patient session
      </button>

      <button
        onClick={() =>
          startSession({
            token: 'another-patient-token',
            rol: 'paciente',
            mustChangePassword: false,
          })
        }
      >
        Start another patient session
      </button>

      <button onClick={endSession}>End session</button>
    </div>
  )
}

function renderProvider() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })

  render(
    <QueryClientProvider client={queryClient}>
      <RolProvider>
        <TestConsumer />
      </RolProvider>
    </QueryClientProvider>,
  )

  return queryClient
}

function populateCache(queryClient: QueryClient) {
  queryClient.setQueryData(PRIVATE_QUERY_KEY, {
    message: 'Private information',
  })
}

describe('Role provider cache isolation', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
  })

  it('clears cached data when a session starts', () => {
    const queryClient = renderProvider()

    populateCache(queryClient)

    fireEvent.click(screen.getByText('Start patient session'))

    expect(readSession()?.token).toBe('patient-token')

    expect(queryClient.getQueryData(PRIVATE_QUERY_KEY)).toBeUndefined()
  })

  it('clears cached data when switching accounts with the same role', () => {
    const queryClient = renderProvider()

    fireEvent.click(screen.getByText('Start patient session'))

    populateCache(queryClient)

    fireEvent.click(screen.getByText('Start another patient session'))

    expect(readSession()?.token).toBe('another-patient-token')

    expect(screen.getByTestId('current-role')).toHaveTextContent('paciente')

    expect(queryClient.getQueryData(PRIVATE_QUERY_KEY)).toBeUndefined()
  })

  it('clears cached data when the session ends', () => {
    const queryClient = renderProvider()

    fireEvent.click(screen.getByText('Start patient session'))

    populateCache(queryClient)

    fireEvent.click(screen.getByText('End session'))

    expect(readSession()).toBeNull()

    expect(screen.getByTestId('session-status')).toHaveTextContent('anonymous')

    expect(queryClient.getQueryData(PRIVATE_QUERY_KEY)).toBeUndefined()
  })

  it('clears cached data when the session expires', () => {
    const queryClient = renderProvider()

    fireEvent.click(screen.getByText('Start patient session'))

    populateCache(queryClient)

    clearSession()

    fireEvent(window, new Event(SESSION_EXPIRED_EVENT))

    expect(screen.getByTestId('session-status')).toHaveTextContent('anonymous')

    expect(queryClient.getQueryData(PRIVATE_QUERY_KEY)).toBeUndefined()
  })
})