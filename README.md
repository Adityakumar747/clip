# ClipStudio

[Start the local studio](docs/plan/local-studio.md) · [Connect a channel and schedule uploads](docs/plan/publishing.md) · [Design and engineering plan](docs/plan/README.md)

Use **Find clips** to select highlights from a longer video or **Auto Edit** to work with a whole take. Open the sample to compare the source with an edited short. The local API is for a trusted single-user machine. Keep it on loopback.

## Earlier project notes

The older deployment notes below describe the original prototype. Follow the linked local guide for the current app, setup, languages and account controls.

### AI Clipping Agent

Full-stack AI vertical video clipping & reframing web app powered by **Next.js**, **FastAPI**, **Groq API** (`llama-3.3-70b-versatile`), **Faster-Whisper**, **MediaPipe**, and **FFmpeg**.

---

## Key Features

- **Quality Over Quantity (Non-Negotiable)**: Clip count slider acts strictly as a ceiling limit. The AI & code enforce a minimum virality/hook score ($\ge 6/10$), returning fewer clips if only a few moments clear the bar.
- **Smart Auto-Reframing**: MediaPipe face detection at 5fps + 1s moving average crop center path keeps the speaker centered in 9:16 vertical frame without jitter.
- **Custom Subtitle Presets**: Supports `.ass` word-by-word karaoke highlights, minimalist, boxed cyan, and big center word animation styles.
- **Color Filter Grading**: Apply presets (`vibrant`, `warm`, `cool`, `moody_bw`, `cinematic_vignette`) directly in the FFmpeg filter chain.
- **Zero Paid APIs**: Runs entirely on open-source packages + free Groq tier.

---

## Repository Structure

```
/
├── frontend/    # Next.js 15 (React 19) + Tailwind CSS SPA UI (Deploy to Vercel)
├── backend/     # Python FastAPI + Video Pipeline (Deploy to Oracle Cloud / Docker VM)
└── README.md    # Local Setup & Production Deployment Blueprint
```

---

## Local Development Setup

### Prerequisites
- **Node.js**: v18+ installed
- **Python**: 3.10+ installed
- **FFmpeg**: System installed and available in `$PATH`
- **Groq API Key**: Free tier key from [Groq Console](https://console.groq.com/)

### 1. Backend Setup

```bash
cd backend
python -m venv venv

# On Windows PowerShell:
.\venv\Scripts\Activate.ps1
# On Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set your `GROQ_API_KEY`:
```env
GROQ_API_KEY=gsk_your_groq_api_key_here
PORT=8000
HOST=0.0.0.0
STORAGE_DIR=./storage
```

Run the backend server:
```bash
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## Production Deployment Blueprint

### Split Architecture Overview
- **Frontend**: Deployed to **Vercel** (Hobby Free Tier)
- **Backend**: Deployed to **Oracle Cloud Always Free VM** (Ampere A1 4 OCPU / 24GB RAM Ubuntu) or **Render.com / Fly.io**

### 1. Backend Deployment (Oracle Cloud VM / Ubuntu Docker)

1. Provision an **Ampere A1 Instance** on Oracle Cloud Always Free.
2. SSH into instance and install Docker & Docker Compose:
   ```bash
   sudo apt update && sudo apt install -y docker.io docker-compose git
   ```
3. Clone repository onto VM:
   ```bash
   git clone https://github.com/your-username/clipping-agent.git
   cd clipping-agent/backend
   ```
4. Create `.env` file on VM:
   ```bash
   nano .env
   # Add GROQ_API_KEY=...
   ```
5. Run container via systemd or Docker:
   ```bash
   docker build -t clipping-backend .
   docker run -d --name clipping-backend --restart always -p 8000:8000 --env-file .env -v $(pwd)/storage:/app/storage clipping-backend
   ```
6. Set up **Caddy** reverse proxy for HTTPS:
   ```bash
   sudo apt install -y caddy
   ```
   Add to `/etc/caddy/Caddyfile`:
   ```caddy
   clipping-api.yourdomain.com {
       reverse_proxy localhost:8000
   }
   ```
   Restart Caddy: `sudo systemctl restart caddy`

### 2. Frontend Deployment (Vercel)

1. Connect your GitHub repository to Vercel.
2. Set root directory to `frontend`.
3. Add Environment Variable in Vercel settings:
   - `NEXT_PUBLIC_API_URL` = `https://clipping-api.yourdomain.com`
4. Deploy!
