# Railway Backend Deployment Guide

## Prerequisites
- Railway account (https://railway.app)
- GitHub repository with your backend code

## Deployment Steps

### 1. Prepare Your Backend Repository
Create a separate GitHub repository for your backend with these files:
- `app.py` (your Flask API)
- `requirements.txt` 
- `Procfile`
- `uploads/` and `processed/` directories (can be empty initially)

### 2. Connect to Railway

1. Go to [Railway](https://railway.app) and sign in
2. Click "New Project" 
3. Select "Deploy from GitHub repo"
4. Choose your backend repository
5. Railway will automatically detect it's a Python app

### 3. Environment Variables

Set these environment variables in Railway:
- `PORT` = 5000 (usually auto-set)
- `FLASK_ENV` = production
- `PYTHONPATH` = .

### 4. Deployment Configuration

Railway will use your `Procfile`:
```
web: gunicorn app:app --timeout 300 --workers 2
```

### 5. Post-Deployment

1. Railway will provide you with a deployment URL like: 
   `https://your-app-name.railway.app`

2. Test your API endpoints:
   - Health check: `GET https://your-app-name.railway.app/health`
   - Upload: `POST https://your-app-name.railway.app/api/upload`

### 6. Update Frontend Configuration

Update your frontend's `index.html` with your Railway URL:
```javascript
// In frontend/index.html, update the default API URL:
const defaultApiUrl = 'https://your-app-name.railway.app';
```

## Important Notes

- Railway provides 500MB of storage on the free tier
- Processed files are stored temporarily and may be cleared
- Consider adding persistent storage for production use
- Monitor your usage in the Railway dashboard

## Troubleshooting

### Common Issues:

1. **Build Failures**: Check that all dependencies are in `requirements.txt`
2. **Memory Issues**: Consider reducing PDF processing workers or file size limits
3. **Timeout Issues**: Increase timeout in Procfile if needed
4. **CORS Issues**: Ensure Flask-CORS is configured correctly

### Logs:
Access logs in Railway dashboard > Deployments > View Logs