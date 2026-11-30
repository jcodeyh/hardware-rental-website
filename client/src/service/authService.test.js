import { describe, it, expect, vi } from 'vitest'
import AuthService, { errorMessage } from './authService.js'
import { mockFetch, callsTo } from '../test/utils.jsx'

function lastCall(fetchMock) {
  const [url, options] = fetchMock.mock.calls.at(-1)
  return { url, options, body: options.body ? JSON.parse(options.body) : undefined }
}

describe('errorMessage', () => {
  it('prefers error, then message, then errorMessage', () => {
    expect(errorMessage({ error: 'a', message: 'b', errorMessage: 'c' }, 400)).toBe('a')
    expect(errorMessage({ message: 'b', errorMessage: 'c' }, 400)).toBe('b')
    expect(errorMessage({ errorMessage: 'c' }, 400)).toBe('c')
  })

  it('reads string, list and object detail', () => {
    expect(errorMessage({ detail: 'Not found' }, 404)).toBe('Not found')
    expect(errorMessage({ detail: [{ msg: 'too short' }, { msg: 'required' }] }, 422)).toBe('too short; required')
    expect(errorMessage({ detail: { msg: 'bad input' } }, 422)).toBe('bad input')
  })

  it('falls back to the status code', () => {
    expect(errorMessage({}, 503)).toBe('Request failed with status 503')
    expect(errorMessage({ error: { code: 1 } }, 500)).toBe('Request failed with status 500')
  })
})

describe('AuthService', () => {
  it('posts JSON with credentials for login, signup and 2FA', async () => {
    const fetchMock = mockFetch({
      'POST /api/app/auth/login': [200, { user: null, nextStep: '2fa_verify' }],
      'POST /api/app/auth/signup': [201, { user: { userId: 'u1' } }],
      'POST /api/app/auth/2fa/setup': [200, { secret: 'ABC' }],
      'POST /api/app/auth/2fa/verify': [200, { user: { userId: 'u1' } }],
    })

    const login = await AuthService.login({ username: 'alice', password: 'pw' })
    expect(login).toEqual({ user: null, nextStep: '2fa_verify', status: 200 })
    expect(lastCall(fetchMock)).toMatchObject({
      url: '/api/app/auth/login',
      body: { username: 'alice', password: 'pw' },
      options: { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' } },
    })

    const signup = await AuthService.signup({ username: 'alice', password: 'pw', agencyCode: 'AUS' })
    expect(signup.status).toBe(201)
    expect(signup.error).toBeUndefined()
    expect(lastCall(fetchMock).body).toEqual({ username: 'alice', password: 'pw', agencyCode: 'AUS' })

    const setupResult = await AuthService.setupTwoFactor()
    expect(setupResult.secret).toBe('ABC')
    expect(lastCall(fetchMock).options.body).toBeUndefined()
    expect(lastCall(fetchMock).options.headers).toBeUndefined()

    await AuthService.verifyTwoFactor('123456')
    expect(lastCall(fetchMock).body).toEqual({ code: '123456' })
  })

  it('gets the current user and reports a 401 as an error', async () => {
    const fetchMock = mockFetch({ 'GET /api/app/auth/me': [200, { user: { userId: 'u1', username: 'alice' } }] })
    expect(await AuthService.me()).toEqual({ user: { userId: 'u1', username: 'alice' }, status: 200 })
    expect(lastCall(fetchMock).options).toEqual({ method: 'GET', credentials: 'include' })

    mockFetch({ 'GET /api/app/auth/me': [401, { message: 'Please log in' }] })
    expect(await AuthService.me()).toMatchObject({ status: 401, error: 'Please log in' })
  })

  it('returns the status code from logout', async () => {
    const fetchMock = mockFetch({ 'POST /api/app/auth/logout': [204] })
    expect(await AuthService.logout()).toBe(204)
    expect(lastCall(fetchMock).options).toEqual({ method: 'POST', credentials: 'include' })
  })

  it('calls the project endpoints', async () => {
    const fetchMock = mockFetch({
      'GET /api/app/projects/a%2Fb': [200, { projectInfo: { projectId: 'a/b' } }],
      'POST /api/app/projects': [201, { success: true }],
      'POST /api/app/projects/join': [200, { success: true }],
      'GET /api/app/projects/mine': [200, { projects: [] }],
      'GET /api/app/projects': [200, { projectList: [] }],
    })

    expect((await AuthService.getProjectInfo('a/b')).projectInfo.projectId).toBe('a/b')
    expect(lastCall(fetchMock).url).toBe('/api/app/projects/a%2Fb')

    const project = { projectId: 'p1', projectName: 'One', projectDesc: 'd', budget: 5, hardwareList: [] }
    expect(await AuthService.createProject(project)).toEqual({ success: true, status: 201 })
    expect(lastCall(fetchMock).body).toEqual(project)

    await AuthService.joinProject({ projectId: 'p1' })
    expect(lastCall(fetchMock)).toMatchObject({ url: '/api/app/projects/join', body: { projectId: 'p1' } })

    expect(await AuthService.getUserProjects()).toEqual({ projects: [], status: 200 })
    expect(await AuthService.getInventory()).toEqual({ projectList: [], status: 200 })
    expect(callsTo(fetchMock, 'GET', '/api/app/projects')).toHaveLength(1)
  })

  it('calls the hardware endpoints', async () => {
    const fetchMock = mockFetch({
      'GET /api/app/hardware': [200, { items: [{ id: 'hw-1' }] }],
      'POST /api/app/hardware/check-out': [200, { success: true }],
      'POST /api/app/hardware/check-in': [200, { success: true }],
      'GET /api/app/dashboard/my-hardware': [200, { categories: ['Laptop'], items: [] }],
    })

    expect((await AuthService.getHardware()).items).toEqual([{ id: 'hw-1' }])
    expect(lastCall(fetchMock).url).toBe('/api/app/hardware?size=100')

    const request = { projectId: 'p1', hardwareId: 'hw-1', quantity: 2 }
    await AuthService.checkOut(request)
    expect(lastCall(fetchMock)).toMatchObject({ url: '/api/app/hardware/check-out', body: request })
    await AuthService.checkIn(request)
    expect(lastCall(fetchMock)).toMatchObject({ url: '/api/app/hardware/check-in', body: request })

    expect((await AuthService.getMyHardware()).categories).toEqual(['Laptop'])
  })

  it('builds an error message from failed responses', async () => {
    mockFetch({
      'POST /api/app/projects': [409, { error: 'Project already exists' }],
      'POST /api/app/projects/join': [422, { detail: [{ msg: 'projectId is required' }] }],
      'GET /api/app/projects/mine': [502],
    })
    expect(await AuthService.createProject({})).toEqual({ error: 'Project already exists', status: 409 })
    expect(await AuthService.joinProject({})).toMatchObject({ status: 422, error: 'projectId is required' })
    expect(await AuthService.getUserProjects()).toEqual({ status: 502, error: 'Request failed with status 502' })
  })

  it('wraps non-object bodies and rejects when the network fails', async () => {
    mockFetch({ 'GET /api/app/projects': [200, ['p1', 'p2']] })
    expect(await AuthService.getInventory()).toEqual({ data: ['p1', 'p2'], status: 200 })

    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    await expect(AuthService.me()).rejects.toThrow('Failed to fetch')
  })
})
