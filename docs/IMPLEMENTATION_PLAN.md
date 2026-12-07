# Implementation plan

## Current state
This repository is the staging-first starter for the Valkenburg Verhalen AI Customer Simulation Engine. Supabase schema and synthetic personas have been created separately in the existing project. No Google analytics credentials have been connected.

## Deployment
1. Configure Render to deploy the backend from `backend/` using Python 3.12.
2. Build command: `pip install -r requirements.txt`; start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Set secrets in Render environment variables; never commit `.env`.
4. Configure the Supabase connection using service role key stored only in Render secrets.
5. Keep crawler hostname allowlisted to the Cloudways staging host and use HTTP Basic Auth secrets.
6. Connect GA4 and Search Console in read-only mode after OAuth/service-account permissions are reviewed.
7. Run tests and verify staging before any further action.

## Production safety
Do not deploy write actions against the live WordPress site. No publishing or editing workflow is authorized by this starter. Personas are synthetic hypotheses, not actual customer records.
