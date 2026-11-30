import { describe, it, expect, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { toast } from 'react-toastify'
import Signup from './signup.jsx'
import { mockFetch, renderRoutes, callsTo } from '../test/utils.jsx'

vi.mock('react-toastify', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const routes = [<Route key="signup" path="/signUp" element={<Signup />} />]

function setup(signup) {
  return mockFetch({
    'GET /api/app/auth/me': [401, { error: 'Please log in' }],
    ...(signup ? { 'POST /api/app/auth/signup': signup } : {}),
  })
}

async function fillForm(ui, { userName = 'alice', agency = 'DAL', password = 'correct-horse', confirm = password } = {}) {
  await ui.type(screen.getByLabelText('User Name'), userName)
  await ui.selectOptions(screen.getByLabelText('Agency'), agency)
  await ui.type(screen.getByLabelText('Password'), password)
  await ui.type(screen.getByLabelText('Confirm Password'), confirm)
}

describe('Signup', () => {
  it('renders the form with the submit button disabled until it is complete', async () => {
    setup()
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    expect(screen.getByRole('heading', { name: 'Sign Up' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Login' })).toHaveAttribute('href', '/login')
    const submit = screen.getByRole('button', { name: 'Sign Up' })
    expect(submit).toBeDisabled()
    await fillForm(ui)
    expect(submit).toBeEnabled()
  })

  it('shows validation messages and keeps the button disabled', async () => {
    const fetchMock = setup()
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    await fillForm(ui, { userName: 'a!', password: 'short', confirm: 'different' })
    expect(screen.getByText('Use 3–50 letters, digits, dots, underscores or hyphens.')).toBeInTheDocument()
    expect(screen.getByText('Password must be 8–72 characters.')).toBeInTheDocument()
    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign Up' })).toBeDisabled()
    expect(callsTo(fetchMock, 'POST', '/api/app/auth/signup')).toHaveLength(0)
  })

  it('creates the account and goes to the login page', async () => {
    const fetchMock = setup([201, { user: { userId: 'u1', username: 'alice', orgId: 'DAL' } }])
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    await fillForm(ui)
    await ui.click(screen.getByRole('button', { name: 'Sign Up' }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/login')
    const [, options] = callsTo(fetchMock, 'POST', '/api/app/auth/signup')[0]
    expect(JSON.parse(options.body)).toEqual({ username: 'alice', password: 'correct-horse', agencyCode: 'DAL' })
    expect(toast.success).toHaveBeenCalledTimes(1)
    expect(toast.error).not.toHaveBeenCalled()
  })

  it('reports a taken username and stays on the page', async () => {
    setup([409, { error: 'User already exists' }])
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    await fillForm(ui)
    await ui.click(screen.getByRole('button', { name: 'Sign Up' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('That username is already taken.'))
    expect(screen.getByRole('heading', { name: 'Sign Up' })).toBeInTheDocument()
    expect(screen.getByLabelText('User Name')).toHaveValue('alice')
  })

  it('shows the server error message', async () => {
    setup([500, { error: 'User service unavailable' }])
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    await fillForm(ui)
    await ui.click(screen.getByRole('button', { name: 'Sign Up' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('User service unavailable'))
    expect(toast.success).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign Up' })).toBeEnabled())
  })

  it('clears every field', async () => {
    setup()
    const ui = userEvent.setup()
    renderRoutes(routes, ['/signUp'])
    await fillForm(ui)
    await ui.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.getByLabelText('User Name')).toHaveValue('')
    expect(screen.getByLabelText('Agency')).toHaveValue('')
    expect(screen.getByLabelText('Password')).toHaveValue('')
    expect(screen.getByLabelText('Confirm Password')).toHaveValue('')
  })
})
