import { describe, it, expect } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import ProjectCard from './ProjectCard.jsx'
import { mockFetch, renderRoutes } from '../test/utils.jsx'

const project = {
  id: 'proj-1',
  name: 'Vision Lab',
  description: 'Cameras and laptops',
  hardware: { Laptop: 3, Monitor: 1 },
}

function renderCard(value = project) {
  mockFetch({ 'GET /api/app/auth/me': [200, { user: { userId: 'u1', username: 'alice', orgId: 'AUS' } }] })
  return renderRoutes([<Route key="card" path="/" element={<ProjectCard project={value} />} />], ['/'])
}

describe('ProjectCard', () => {
  it('shows the name, ID, description and checked-out hardware', () => {
    renderCard()
    expect(screen.getByRole('heading', { name: 'Vision Lab' })).toBeInTheDocument()
    expect(screen.getByText('ID: proj-1')).toBeInTheDocument()
    expect(screen.getByText('Cameras and laptops')).toBeInTheDocument()
    expect(screen.getByText('Laptop:').parentElement).toHaveTextContent('Laptop: 3 units')
    expect(screen.getByText('Monitor:').parentElement).toHaveTextContent('Monitor: 1 units')
  })

  it('says so when no hardware is checked out', () => {
    renderCard({ id: 'proj-2', name: 'Robotics', description: 'Arms' })
    expect(screen.getByText('No hardware checked out')).toBeInTheDocument()
  })

  it('opens the project from the Open button', async () => {
    const ui = userEvent.setup()
    renderCard()
    await ui.click(screen.getByRole('button', { name: /Open/ }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/project/proj-1')
  })

  it('opens the project when the card itself is clicked', async () => {
    const ui = userEvent.setup()
    renderCard()
    await ui.click(screen.getByText('Cameras and laptops'))
    expect(await screen.findByTestId('location')).toHaveTextContent('/project/proj-1')
  })
})
