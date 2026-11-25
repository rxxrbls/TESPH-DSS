# Streamlit Community Cloud deployment

## Current app coordinates

- GitHub repository: `Charcoal25/Streamlit-Community-Cloud`
- Branch: `tesph-ready`
- Entrypoint: `app.py`
- Local manual-check URL: <http://localhost:8501>

The branch is already pushed to GitHub. If a Community Cloud app is linked to
these coordinates, it should rebuild from the pushed commit automatically. A
GitHub push alone does not create a Community Cloud app or reveal its URL.

## Create or update the Cloud app

1. Sign in at <https://share.streamlit.io/> with a GitHub account that can
   access the repository.
2. Choose **Create app**. For an existing deployment, open that app's settings
   and verify its repository, branch, and entrypoint instead.
3. Select repository `Charcoal25/Streamlit-Community-Cloud`, branch
   `tesph-ready`, and file path `app.py`.
4. In **Advanced settings → Secrets**, set a unique login username and a strong,
   private password. The application uses these to bootstrap its first account.
   Do not use sample or default credentials. Optional email password recovery
   also needs working SMTP settings and an `app_base_url` matching the URL Cloud
   assigns to the app.
5. Deploy. Wait for the build to finish, then open the URL shown by Community
   Cloud. If updating an existing app, confirm the build log shows the
   `tesph-ready` branch and latest commit before manual QA.

Community Cloud assigns the public `*.streamlit.app` URL during deployment.
The exact URL cannot be determined from the repository; it is shown in the
Cloud workspace after the app is created. If the workspace already has an app,
open its tile to find the current URL and confirm its GitHub coordinates.

## Manual verification

Open the Cloud URL and sign in with the credentials configured in its Secrets.
Check the dashboard, Sales & Product Analytics, Demand Forecast, Stock-out
Risk, Product Prioritization, and Replenishment Recommendations. Confirm that
the forecasted SKU count agrees with the eligibility table and that risk and
replenishment show the same SKU population. Historical data currently ends
April 24, 2026; the bundled seven-day forecast covers April 25–May 1, 2026.

For local review, start the app from the repository root with
`streamlit run app.py --server.port 8501` and open <http://localhost:8501>.
