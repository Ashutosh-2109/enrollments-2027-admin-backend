# IEEE-CS enrollment admin

A React and TypeScript portal for the dashboard, domain catalog, round controls and question bank. The sidebar switches to a menu on smaller screens. The record, cassette and album artwork are local SVGs. The fonts are bundled locally.

## Run the demo

Use Node 22.12+ or 24. From this directory, run `npm ci` and `npm run dev`. Open [localhost:8080](http://localhost:8080).

The default demo starts signed in, with three domains, three rounds, 24 sample questions and five sample results. Changes persist in this browser only. Click **Demo mode** to reset the samples. Logging out does not delete demo edits.

## Results and Settings

Results uses `GET /admin/results/round/{round_id}`, `GET /admin/results/round/{round_id}/user/{user_id}`, `POST /admin/results/round/{round_id}/application/{application_id}` and `POST /admin/results/round/{round_id}/apply-cutoff`. Score recording and cutoffs require a closed round. Recording a score resets its status to pending.

Settings reads enrollment options from `GET /config` and sends changed fields to `PUT /admin/flags`. The backend accepts published round numbers as a list and returns `published_rounds` as a comma separated string. The UI reads that string from the response after a save.

There is no `GET /admin/flags` on the routes branch. Until a save returns the flags, the publication list is unknown. Setting a publication list in this state explicitly replaces the entire list. The UI asks for confirmation. Reloading the page loses the last returned list. A read endpoint would allow the UI to display the current list immediately and refresh it after other admins make changes.

The `feature/routes` backend at `dab6cd6` includes `PUT /admin/flags`. The backend files on `feature/frontend` and its local admin entrypoint may still be older. Use the routes branch backend when testing live.

To try Results in demo mode, select Round 01, record a score for application `APP-125` and user `STU-125`, then find the user or apply a cutoff. In Settings, change an enrollment option or publish Round 01 and save. Demo changes stay in the browser.

Run `npm test -- tests/results-settings.spec.ts tests/api-connections.spec.ts` from this directory to exercise the demo flows and mocked HTTP requests. Run `npm run build` to check TypeScript and build the portal.

## Connect to FastAPI

1. Copy `.env.example` in this directory to `.env.local`. Set `VITE_DATA_MODE=live`, the API base URL and the Firebase web app settings. Use the same Firebase project as the API. Keep service account credentials and AWS keys on the server.
2. Enable Google sign-in for the web app. The API checks the email domain and admin membership. This backend snapshot looks up the admin by Firebase UID as the record ID. Both sign-in and session restore require a registered admin response.
3. Use an existing API or run the local admin-only entrypoint below. Restart Vite after environment changes. Live mode sends writes to the configured backend. There is no fallback to demo data on an API failure.

### Optional local backend

The original app at 9fd2697 imports a missing applicant dependency. The development entrypoint loads the existing authenticated admin routers and public configuration independently. It does not alter authentication or provide any sample credentials.

From the repository root with the Python virtual environment active, install the root requirements. Configure the root `.env` with `FIREBASE_PROJECT_ID`, an appropriate Firebase credential source, `DYNAMODB_TABLE_NAME`, `AWS_REGION` and an AWS credential source. Set `CORS_ORIGINS` to the UI origin (default http://localhost:8080). Use a development table.

```sh
python -m uvicorn devtools.admin_api:app --env-file .env --port 8000
```

Check the cycle and flags returned by `GET /config` before editing. The current backend can fall back to environment defaults when the stored APP_FLAGS row includes DynamoDB keys that fail validation. Set `CURRENT_CYCLE`, `ENROLLMENT_OPEN` and `DOMAIN_SELECTION_ENABLED` accordingly.

## Data and checks

- The dashboard reads enrollment status from `/config` and setup counts from the domain, round and question lists. Students and Admins count all profiles, including preloaded accounts, across cycles. The authenticated `GET /admin/counts` endpoint scans the table once per request. The UI treats these totals as fresh for five minutes. Refresh fetches them immediately.
- Questions use round, subdomain code and ID together. Use distinct subdomain codes across the catalog. Deleting a subdomain can hide its questions. Check references first.
- `npm run build` checks TypeScript and builds into `dist/`. Configure the static host to return `index.html` on browser routes. Set live mode before building a live deployment. Rollup uses its WebAssembly package to support Windows machines that block the native bundler.
- `npm test` starts a dedicated demo server on port 8081. Playwright uses installed Chrome by default. Set `BROWSER_CHANNEL=msedge` to use Edge.
- From the repository root, `python -m unittest devtools.test_admin_api` checks startup and the admin read routes with test doubles.
