import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import JoinProjectModal from './JoinProjectModal.jsx'
import { mockFetch, callsTo } from '../test/utils.jsx'

function renderModal(props = {}) {
  const onJoin = vi.fn()
  const onClose = vi.fn()
  render(
    <JoinProjectModal
      isOpen
      onClose={onClose}
      onJoin={onJoin}
      {...props}
    />
  )
  return { onJoin, onClose }
}

async function submit(ui, projectId) {
  await ui.type(screen.getByLabelText('Project ID'), projectId)
  await ui.click(screen.getByRole('button', { name: 'Join' }))
}

describe('JoinProjectModal', () => {
  it('renders nothing while closed', () => {
    renderModal({ isOpen: false })
    expect(screen.queryByText('Join a Project')).not.toBeInTheDocument()
  })

  it('joins a project and hands its id to onJoin', async () => {
    const fetchMock = mockFetch({ 'POST /api/app/projects/join': [200, { success: true }] })
    const ui = userEvent.setup()
    const { onJoin } = renderModal()
    await submit(ui, '  proj-1  ')
    await vi.waitFor(() => expect(onJoin).toHaveBeenCalledWith({ id: 'proj-1' }))
    const [, options] = callsTo(fetchMock, 'POST', '/api/app/projects/join')[0]
    expect(JSON.parse(options.body)).toEqual({ projectId: 'proj-1' })
    expect(options.credentials).toBe('include')
    await vi.waitFor(() => expect(screen.getByLabelText('Project ID')).toHaveValue(''))
  })

  it('rejects a blank ID without calling the API', async () => {
    const fetchMock = mockFetch({})
    const ui = userEvent.setup()
    const { onJoin } = renderModal()
    await submit(ui, '   ')
    expect(screen.getByText('Project ID is required.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(onJoin).not.toHaveBeenCalled()
  })

  it('shows the error returned by the API', async () => {
    mockFetch({ 'POST /api/app/projects/join': [403, { error: 'Project belongs to another agency' }] })
    const ui = userEvent.setup()
    const { onJoin } = renderModal()
    await submit(ui, 'proj-1')
    expect(await screen.findByText('Project belongs to another agency')).toBeInTheDocument()
    expect(onJoin).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Join' })).toBeEnabled()
    expect(screen.getByLabelText('Project ID')).toHaveValue('proj-1')
  })

  it('shows a network error', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    const ui = userEvent.setup()
    const { onJoin } = renderModal()
    await submit(ui, 'proj-1')
    expect(await screen.findByText('Unable to join project: Failed to fetch')).toBeInTheDocument()
    expect(onJoin).not.toHaveBeenCalled()
  })

  it('clears the form and closes on cancel', async () => {
    mockFetch({})
    const ui = userEvent.setup()
    const { onClose } = renderModal()
    await submit(ui, '   ')
    await ui.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Project ID')).toHaveValue('')
    expect(screen.queryByText('Project ID is required.')).not.toBeInTheDocument()
  })
})
