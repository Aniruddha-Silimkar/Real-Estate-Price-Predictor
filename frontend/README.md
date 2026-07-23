# Vercel frontend deployment

This folder is the static frontend for Vercel. The Flask app in the project root remains the Render backend.

## 1. Render backend

Keep deploying the project root on Render with the existing command from `Procfile`:

```text
web: gunicorn app:app
```

After Vercel gives you a frontend URL, set this Render environment variable:

```text
FRONTEND_ORIGIN=https://your-vercel-project.vercel.app
```

You can leave it unset while testing, but setting it is better for production.

## 2. Vercel frontend

In Vercel, import this same GitHub repo and set:

```text
Root Directory: frontend
Build Command: leave empty
Output Directory: leave empty
Install Command: leave empty
```

Before deploying, update `frontend/config.js`:

```js
window.API_BASE_URL = "https://your-render-backend-url.onrender.com";
```

Use the Render service URL only, without a trailing slash.
