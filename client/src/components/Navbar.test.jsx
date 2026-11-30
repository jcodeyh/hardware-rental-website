import { describe, it, expect, vi } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import Navbar from './Navbar.jsx'
import { mockFetch, renderRoutes, callsTo } from '../test/utils.jsx'

vi.mock('./NotificationBell', () => ({
  default: ({ userId }) => <div data-testid="notification-bell">{userId}</div>,
}))

function setup(extra = {}) {
  return mockFetch({
    'GET /api/app/auth/me': [200, { user: { userId: 'u1', username: 'alice', orgId: 'AUS' } }],
    'POST /api/app/auth/logout': [200, { success: true }],
    ...extra,
  })
}

function renderNavbar(props = {}) {
  return renderRoutes([<Route key="nav" path="/" element={<Navbar {...props} />} />], ['/'])
}

describe('Navbar', () => {
  it('greets the signed-in user and gives the bell their ID', async () => {
    setup()
    renderNavbar()
    expect(screen.getByText('HaaS Portal')).toBeInTheDocument()
    expect(await screen.findByText('alice')).toBeInTheDocument()
    expect(screen.getByTestId('notification-bell')).toHaveTextContent('u1')
  })

  it('falls back to a generic name when nobody is signed in', async () => {
    setup({ 'GET /api/app/auth/me': [401, { error: 'Please log in' }] })
    renderNavbar()
    expect(await screen.findByText('User')).toBeInTheDocument()
  })

  it('calls the join and add handlers', async () => {
    setup()
    const onJoinClick = vi.fn()
    const onAddClick = vi.fn()
    const ui = userEvent.setup()
    renderNavbar({ onJoinClick, onAddClick })
    await ui.click(screen.getByRole('button', { name: 'Join Project' }))
    await ui.click(screen.getByRole('button', { name: 'Add New Project' }))
    expect(onJoinClick).toHaveBeenCalledTimes(1)
    expect(onAddClick).toHaveBeenCalledTimes(1)
  })

  it('goes to the dashboard', async () => {
    setup()
    const ui = userEvent.setup()
    renderNavbar()
    await ui.click(screen.getByRole('button', { name: 'Dashboard' }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/dashboard')
  })

  it('logs out on the server and goes to the login page', async () => {
    const fetchMock = setup()
    const ui = userEvent.setup()
    renderNavbar()
    await screen.findByText('alice')
    await ui.click(screen.getByRole('button', { name: 'Logout' }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/login')
    const calls = callsTo(fetchMock, 'POST', '/api/app/auth/logout')
    expect(calls).toHaveLength(1)
    expect(calls[0][1].credentials).toBe('include')
  })

  it('still leaves for the login page when the logout request fails', async () => {
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {})
    setup({ 'POST /api/app/auth/logout': () => { throw new TypeError('Failed to fetch') } })
    const ui = userEvent.setup()
    renderNavbar()
    await screen.findByText('alice')
    await ui.click(screen.getByRole('button', { name: 'Logout' }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/login')
    consoleError.mockRestore()
  })
})
