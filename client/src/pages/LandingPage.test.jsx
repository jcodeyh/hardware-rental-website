import { describe, it, expect, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { toast } from 'react-toastify'
import LandingPage from './LandingPage.jsx'
import ProtectedRoute from '../components/ProtectedRoute.jsx'
import { mockFetch, renderRoutes, callsTo } from '../test/utils.jsx'

vi.mock('react-toastify', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('../components/NotificationBell', () => ({
  default: () => <div data-testid="notification-bell" />,
}))

const routes = [<Route key="landing" path="/landingPage" element={<ProtectedRoute><LandingPage /></ProtectedRoute>} />]

const visionLab = { projectId: 'proj-1', projectName: 'Vision Lab', projectDesc: 'Cameras and laptops', hardware: { Laptop: 3 } }
const robotics = { projectId: 'proj-2', projectName: 'Robotics', projectDesc: 'Arms' }

function setup({ mine = [visionLab], extra = {} } = {}) {
  const state = { mine: [...mine] }
  const fetchMock = mockFetch({
    'GET /api/app/auth/me': [200, { user: { userId: 'u1', username: 'alice', orgId: 'AUS' } }],
    'GET /api/app/projects': [200, {
      projectList: [
        { projectId: 'proj-1', projectName: 'Vision Lab' },
        { projectId: 'proj-2', projectName: 'Robotics' },
      ],
    }],
    'GET /api/app/projects/mine': () => [200, { projects: state.mine }],
    'GET /api/app/hardware': [200, { items: [{ id: 'hw-1', name: 'Laptop', available: 5 }] }],
    ...extra,
  })
  return { fetchMock, state }
}

async function fillNewProject(ui) {
  await ui.click(screen.getByRole('button', { name: 'Add New Project' }))
  await ui.type(screen.getByLabelText('Project ID'), 'proj-9')
  await ui.type(screen.getByLabelText('Project Name'), 'AI Vision')
  await ui.type(screen.getByLabelText('Project Description'), 'Edge cameras')
  await ui.type(screen.getByLabelText('Budget'), '500')
  await ui.type(await screen.findByLabelText('Laptop (5 available)'), '2')
  await ui.click(screen.getByRole('button', { name: 'Create' }))
}

describe('LandingPage', () => {
  it('lists the projects the user belongs to', async () => {
    setup()
    renderRoutes(routes, ['/landingPage'])
    expect(await screen.findByRole('heading', { name: 'Vision Lab' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Hardware as a Service' })).toBeInTheDocument()
    expect(screen.getByText('Cameras and laptops')).toBeInTheDocument()
    expect(screen.getByText('Laptop:').parentElement).toHaveTextContent('Laptop: 3 units')
    expect(screen.queryByRole('heading', { name: 'Robotics' })).not.toBeInTheDocument()
    expect(screen.getByText('alice')).toBeInTheDocument()
  })

  it('shows the empty state when the user has no projects', async () => {
    setup({ mine: [] })
    renderRoutes(routes, ['/landingPage'])
    expect(await screen.findByText(/You have not joined or created any projects yet/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Open/ })).not.toBeInTheDocument()
  })

  it('shows the error when projects cannot be loaded', async () => {
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {})
    setup({ extra: { 'GET /api/app/projects/mine': [502, { error: 'Projects service unavailable' }] } })
    renderRoutes(routes, ['/landingPage'])
    expect(await screen.findByText('Error: Projects service unavailable')).toBeInTheDocument()
    consoleError.mockRestore()
  })

  it('creates a project and shows it in the list', async () => {
    const { fetchMock, state } = setup({
      extra: {
        'POST /api/app/projects': () => {
          state.mine.push({ projectId: 'proj-9', projectName: 'AI Vision', projectDesc: 'Edge cameras' })
          return [201, { success: true, warnings: ['Laptop allocation reduced'] }]
        },
      },
    })
    const ui = userEvent.setup()
    renderRoutes(routes, ['/landingPage'])
    await screen.findByRole('heading', { name: 'Vision Lab' })
    await fillNewProject(ui)
    expect(await screen.findByRole('heading', { name: 'AI Vision' })).toBeInTheDocument()
    const [, options] = callsTo(fetchMock, 'POST', '/api/app/projects')[0]
    expect(JSON.parse(options.body)).toEqual({
      projectId: 'proj-9',
      projectName: 'AI Vision',
      projectDesc: 'Edge cameras',
      budget: 500,
      hardwareList: [{ hardwareId: 'hw-1', allocation: 2 }],
    })
    expect(toast.success).toHaveBeenCalledWith('Project proj-9 created')
    expect(toast.warning).toHaveBeenCalledWith('Laptop allocation reduced')
    expect(screen.queryByText('Create New Project')).not.toBeInTheDocument()
  })

  it('reports a failed project creation', async () => {
    setup({ extra: { 'POST /api/app/projects': [409, { error: 'Project already exists' }] } })
    const ui = userEvent.setup()
    renderRoutes(routes, ['/landingPage'])
    await screen.findByRole('heading', { name: 'Vision Lab' })
    await fillNewProject(ui)
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Could not create project: Project already exists'))
    expect(toast.success).not.toHaveBeenCalled()
    expect(screen.queryByRole('heading', { name: 'AI Vision' })).not.toBeInTheDocument()
  })

  it('joins a project and shows it in the list', async () => {
    const { fetchMock, state } = setup({
      extra: {
        'POST /api/app/projects/join': () => {
          state.mine.push(robotics)
          return [200, { success: true }]
        },
      },
    })
    const ui = userEvent.setup()
    renderRoutes(routes, ['/landingPage'])
    await screen.findByRole('heading', { name: 'Vision Lab' })
    await ui.click(screen.getByRole('button', { name: 'Join Project' }))
    await ui.type(screen.getByLabelText('Project ID'), 'proj-2')
    await ui.click(screen.getByRole('button', { name: 'Join' }))
    expect(await screen.findByRole('heading', { name: 'Robotics' })).toBeInTheDocument()
    expect(screen.getByText('No hardware checked out')).toBeInTheDocument()
    const [, options] = callsTo(fetchMock, 'POST', '/api/app/projects/join')[0]
    expect(JSON.parse(options.body)).toEqual({ projectId: 'proj-2' })
    await waitFor(() => expect(screen.queryByText('Join a Project')).not.toBeInTheDocument())
  })
})
