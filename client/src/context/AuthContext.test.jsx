import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AuthProvider, useAuth } from './AuthContext.jsx'
import { mockFetch, callsTo } from '../test/utils.jsx'

const alice = { userId: 'u1', username: 'alice', orgId: 'AUS' }

function Probe() {
  const { user, loading, isAuthenticated, setUser, logout, refresh } = useAuth()
  return (
    <div>
      <div data-testid="state">
        {loading ? 'loading' : isAuthenticated ? `signed in as ${user.username}` : 'signed out'}
      </div>
      <button onClick={() => setUser({ userId: 'u2', username: 'bob', orgId: 'DAL' })}>login</button>
      <button onClick={logout}>logout</button>
      <button onClick={refresh}>refresh</button>
    </div>
  )
}

function renderProbe() {
  return render(<AuthProvider><Probe /></AuthProvider>)
}

describe('AuthContext', () => {
  it('restores the session from /auth/me', async () => {
    const fetchMock = mockFetch({ 'GET /api/app/auth/me': [200, { user: alice }] })
    renderProbe()
    expect(screen.getByTestId('state')).toHaveTextContent('loading')
    expect(await screen.findByText('signed in as alice')).toBeInTheDocument()
    expect(callsTo(fetchMock, 'GET', '/api/app/auth/me')).toHaveLength(1)
  })

  it('is signed out when there is no session', async () => {
    mockFetch({ 'GET /api/app/auth/me': [401, { error: 'Please log in' }] })
    renderProbe()
    expect(await screen.findByText('signed out')).toBeInTheDocument()
  })

  it('is signed out when the session check cannot reach the server', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    renderProbe()
    expect(await screen.findByText('signed out')).toBeInTheDocument()
  })

  it('signs in with setUser and signs out with logout', async () => {
    mockFetch({ 'GET /api/app/auth/me': [401, { error: 'Please log in' }] })
    const ui = userEvent.setup()
    renderProbe()
    await screen.findByText('signed out')
    await ui.click(screen.getByRole('button', { name: 'login' }))
    expect(screen.getByTestId('state')).toHaveTextContent('signed in as bob')
    await ui.click(screen.getByRole('button', { name: 'logout' }))
    expect(screen.getByTestId('state')).toHaveTextContent('signed out')
  })

  it('refresh picks up a session that started later', async () => {
    let session = null
    mockFetch({
      'GET /api/app/auth/me': () => (session ? [200, { user: session }] : [401, { error: 'Please log in' }]),
    })
    const ui = userEvent.setup()
    renderProbe()
    await screen.findByText('signed out')
    session = alice
    await ui.click(screen.getByRole('button', { name: 'refresh' }))
    expect(await screen.findByText('signed in as alice')).toBeInTheDocument()
  })
})
