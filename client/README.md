# client

The React single-page app. In production it is built to static files and served by NGINX on port 3000, behind the gateway.

## Run it

```bash
npm ci
npm run dev      # http://localhost:8080
npm test
npm run build
```

The dev server proxies `/api/app` to a BFF on `localhost:8002` and other `/api` calls to `localhost:8000` (see [vite.config.js](vite.config.js)). To run everything together, use `docker compose up --build` from the repository root.

## Structure

| Path | What |
|---|---|
| `src/App.jsx` | Routes: `/login`, `/signUp`, `/landingPage`, `/project/:projectId`, `/dashboard` |
| `src/pages/` | One file per page |
| `src/components/` | Navbar, project cards and list, add and join modals, notification bell, `ProtectedRoute` |
| `src/context/AuthContext.jsx` | The logged-in user, restored from the session on load |
| `src/service/authService.js` | Every call to the BFF (`/api/app/...`) |
| `src/url.js` | The BFF paths in one place |
| `src/test/` | Test setup and helpers |
| `nginx.conf` | Production server config, with the single-page-app fallback |

## Back end

The app only calls its own origin. `/api/app/*` goes to the BFF, which holds the session cookie and calls the User, Project and Hardware teams' services. `/api/data/*` goes to the dashboard data service. Errors from the BFF are `{"error": "<message>"}` and are shown next to the form or as a toast.

Two optional build-time variables override the same-origin defaults: `VITE_API_BASE_URL` and `VITE_GATEWAY_BASE_URL`.
