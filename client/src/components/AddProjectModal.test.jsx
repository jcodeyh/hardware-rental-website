import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AddProjectModal from './AddProjectModal.jsx'
import { mockFetch } from '../test/utils.jsx'

const hardwareItems = [
  { id: 'hw-1', name: 'Laptop', available: 5 },
  { id: 'hw-2', name: 'Monitor', available: 3 },
  { id: 'hw-3', name: 'Camera' },
]

const systemProjects = [{ id: 'proj-1', name: 'Vision Lab', description: '', hardware: {} }]

function setup(hardware = [200, { items: hardwareItems }]) {
  return mockFetch({ 'GET /api/app/hardware': hardware })
}

function renderModal(props = {}) {
  const onCreateProject = vi.fn()
  const onClose = vi.fn()
  render(
    <AddProjectModal
      isOpen
      onClose={onClose}
      onCreateProject={onCreateProject}
      allSystemProjects={systemProjects}
      {...props}
    />
  )
  return { onCreateProject, onClose }
}

async function fillDetails(ui, { id = 'proj-9', name = 'AI Vision', description = 'Cameras', budget = '20000' } = {}) {
  await ui.type(screen.getByLabelText('Project ID'), id)
  await ui.type(screen.getByLabelText('Project Name'), name)
  await ui.type(screen.getByLabelText('Project Description'), description)
  await ui.type(screen.getByLabelText('Budget'), budget)
}

describe('AddProjectModal', () => {
  it('renders nothing and loads no hardware while closed', () => {
    const fetchMock = setup()
    renderModal({ isOpen: false })
    expect(screen.queryByText('Create New Project')).not.toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('lists the hardware that can be allocated', async () => {
    setup()
    renderModal()
    expect(screen.getByText('Create New Project')).toBeInTheDocument()
    expect(await screen.findByLabelText('Laptop (5 available)')).toBeInTheDocument()
    expect(screen.getByLabelText('Monitor (3 available)')).toBeInTheDocument()
    expect(screen.getByLabelText('Camera')).toBeInTheDocument()
  })

  it('submits the trimmed project with its non-zero allocations and closes', async () => {
    setup()
    const ui = userEvent.setup()
    const { onCreateProject, onClose } = renderModal()
    await fillDetails(ui, { id: ' proj-9 ', name: ' AI Vision ', description: ' Cameras ' })
    await ui.type(await screen.findByLabelText('Laptop (5 available)'), '2')
    await ui.type(screen.getByLabelText('Monitor (3 available)'), '0')
    await ui.click(screen.getByRole('button', { name: 'Create' }))
    expect(onCreateProject).toHaveBeenCalledWith({
      id: 'proj-9',
      name: 'AI Vision',
      description: 'Cameras',
      budget: 20000,
      hardwareList: [{ hardwareId: 'hw-1', allocation: 2 }],
    })
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('submits without hardware when the hardware list cannot be loaded', async () => {
    setup([503, { error: 'Hardware service unavailable' }])
    const ui = userEvent.setup()
    const { onCreateProject } = renderModal()
    await fillDetails(ui)
    expect(screen.queryByText('Hardware allocation (optional)')).not.toBeInTheDocument()
    await ui.click(screen.getByRole('button', { name: 'Create' }))
    expect(onCreateProject).toHaveBeenCalledWith(expect.objectContaining({ id: 'proj-9', hardwareList: [] }))
  })

  it('stays open with the form intact when the project is not created', async () => {
    setup()
    const ui = userEvent.setup()
    const { onCreateProject, onClose } = renderModal()
    onCreateProject.mockResolvedValue(false)
    await fillDetails(ui)
    await ui.click(screen.getByRole('button', { name: 'Create' }))
    await vi.waitFor(() => expect(onCreateProject).toHaveBeenCalled())
    expect(onClose).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Project ID')).toHaveValue('proj-9')
  })

  it('rejects a project ID that already exists', async () => {
    setup()
    const ui = userEvent.setup()
    const { onCreateProject, onClose } = renderModal()
    await fillDetails(ui, { id: 'PROJ-1' })
    await ui.click(screen.getByRole('button', { name: 'Create' }))
    expect(screen.getByText('Project ID "PROJ-1" already exists. Please choose a different Project ID.')).toBeInTheDocument()
    expect(onCreateProject).not.toHaveBeenCalled()
    expect(onClose).not.toHaveBeenCalled()
  })

  it('rejects fields that are only whitespace', async () => {
    setup()
    const ui = userEvent.setup()
    const { onCreateProject } = renderModal()
    await fillDetails(ui, { name: '   ' })
    await ui.click(screen.getByRole('button', { name: 'Create' }))
    expect(screen.getByText('All fields (Project ID, Name, Description, and Budget) are required.')).toBeInTheDocument()
    expect(onCreateProject).not.toHaveBeenCalled()
  })

  it('clears the form and closes on cancel', async () => {
    setup()
    const ui = userEvent.setup()
    const { onCreateProject, onClose } = renderModal()
    await fillDetails(ui)
    await ui.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onCreateProject).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Project ID')).toHaveValue('')
    expect(screen.getByLabelText('Budget')).toHaveValue(null)
  })
})
