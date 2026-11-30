import { describe, it, expect } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import ProjectList from './ProjectList.jsx'
import { mockFetch, renderRoutes } from '../test/utils.jsx'

const projects = [
  { id: 'proj-1', name: 'Vision Lab', description: 'Cameras', hardware: { Laptop: 3 } },
  { id: 'proj-2', name: 'Robotics', description: 'Arms', hardware: {} },
]

function renderList(value = projects) {
  mockFetch({ 'GET /api/app/auth/me': [200, { user: { userId: 'u1', username: 'alice', orgId: 'AUS' } }] })
  return renderRoutes([<Route key="list" path="/" element={<ProjectList projects={value} />} />], ['/'])
}

describe('ProjectList', () => {
  it('renders one card per project in order', () => {
    renderList()
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Vision Lab', 'Robotics'])
    expect(screen.getAllByRole('button', { name: /Open/ })).toHaveLength(2)
  })

  it('renders no cards for an empty list', () => {
    renderList([])
    expect(screen.queryByRole('heading', { level: 3 })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Open/ })).not.toBeInTheDocument()
  })

  it('opens the project whose card was chosen', async () => {
    const ui = userEvent.setup()
    renderList()
    await ui.click(screen.getAllByRole('button', { name: /Open/ })[1])
    expect(await screen.findByTestId('location')).toHaveTextContent('/project/proj-2')
  })
})
