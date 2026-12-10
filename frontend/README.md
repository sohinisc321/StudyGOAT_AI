# StudyGOAT AI frontend

The web app uses React, Vite, and Tailwind CSS. The reference toolchain is Node.js 24.13.1 and npm 11.8.0. Follow the [root quickstart](../README.md#quickstart) to start FastAPI and configure its signing key.

From `frontend/`, install the locked dependencies and start Vite.

```sh
npm ci
npm run dev -- --port 5173 --strictPort
```

Open [the app](http://localhost:5173). The [API client](src/api/client.js) targets `http://localhost:8000`; keep the backend on port 8000 for the local setup. PowerShell users can substitute `npm.cmd` if script policy blocks `npm`.

```sh
npm run lint
npm test
npm run build
```

The Node tests cover API client and browser session behavior with stubbed responses. They require neither the backend nor a Gemini key. Vite writes the production bundle to `dist/`. The bundle still uses the local API URL. See the [V1.6 release scope](../README.md#release-scope) for public hosting requirements.
