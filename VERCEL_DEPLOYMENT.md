# Vercel Deployment Guide

यह guide आपको AlgoGenie application को Vercel पर deploy करने में मदद करेगी।

## Prerequisites

1. **Vercel Account**: [vercel.com](https://vercel.com) पर account बनाएं
2. **GitHub Repository**: आपका code GitHub पर होना चाहिए
3. **Environment Variables**: सभी required environment variables ready रखें

## Deployment Steps

### 1. Repository Setup

```bash
# अपना code GitHub पर push करें
git add .
git commit -m "Add Vercel deployment configuration"
git push origin main
```

### 2. Vercel CLI Installation (Optional)

```bash
npm i -g vercel
```

### 3. Deploy via Vercel Dashboard

1. [Vercel Dashboard](https://vercel.com/dashboard) पर जाएं
2. "New Project" पर click करें
3. अपना GitHub repository select करें
4. Framework Preset: "Other" select करें
5. Build और Output settings default रखें
6. Environment Variables add करें (नीचे देखें)
7. "Deploy" पर click करें

### 4. Deploy via Vercel CLI

```bash
# Project directory में जाएं
cd algogenie1.0.01-main

# Vercel login करें
vercel login

# Deploy करें
vercel

# Production deployment के लिए
vercel --prod
```

## Environment Variables

Vercel Dashboard में ये environment variables add करें:

### Required Variables
```
SECRET_KEY=your-secret-key-here
FLASK_ENV=production
DATABASE_URL=your-database-url
```

### Optional Variables
```
FLASK_HOST_IP=0.0.0.0
FLASK_PORT=5000
FLASK_DEBUG=False
```

### Broker API Keys (जो भी use कर रहे हैं)
```
ZERODHA_API_KEY=your-key
ZERODHA_API_SECRET=your-secret
ANGEL_API_KEY=your-key
ANGEL_API_SECRET=your-secret
# अन्य broker keys...
```

## File Structure

Deployment के लिए ये files create की गई हैं:

```
├── vercel.json          # Vercel configuration
├── api/
│   └── index.py        # Serverless function entry point
├── .vercelignore       # Files to ignore during deployment
└── requirements.txt    # Python dependencies
```

## Important Notes

### 1. Database Considerations
- Vercel serverless functions stateless होते हैं
- SQLite local database Vercel पर काम नहीं करेगा
- PostgreSQL, MySQL या अन्य cloud database use करें
- Environment variable में `DATABASE_URL` set करें

### 2. File Storage
- Local file storage Vercel पर persistent नहीं है
- Static files के लिए Vercel's static hosting use करें
- User uploads के लिए cloud storage (AWS S3, Cloudinary) use करें

### 3. WebSocket Limitations
- Vercel serverless functions WebSocket connections support नहीं करते
- Real-time features के लिए अलग WebSocket service use करें
- या Vercel के Edge Functions consider करें

### 4. Cold Starts
- Serverless functions में cold start delay हो सकता है
- Critical paths को optimize करें
- Caching strategies implement करें

## Troubleshooting

### Common Issues

1. **Import Errors**
   ```
   # api/index.py में path issues हो सकते हैं
   sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
   ```

2. **Database Connection**
   ```
   # Environment variables check करें
   DATABASE_URL=postgresql://user:pass@host:port/dbname
   ```

3. **Static Files**
   ```
   # Template और static folder paths check करें
   template_folder='../templates'
   static_folder='../static'
   ```

### Logs देखने के लिए

```bash
# Vercel CLI से logs देखें
vercel logs

# या Vercel Dashboard में Functions tab में जाएं
```

## Performance Optimization

1. **Dependencies को minimize करें**
2. **Database queries optimize करें**
3. **Caching implement करें**
4. **Static assets को CDN से serve करें**

## Security

1. **Environment variables में secrets store करें**
2. **CORS properly configure करें**
3. **Rate limiting enable करें**
4. **HTTPS enforce करें (Vercel automatically करता है)**

## Support

अगर deployment में कोई issue आए तो:

1. Vercel logs check करें
2. Environment variables verify करें
3. Database connectivity test करें
4. GitHub repository permissions check करें

---

**Happy Deploying! 🚀**