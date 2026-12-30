# EconPulse AI — Commodity Price & Economic Shock Forecaster

**EconPulse AI** is a full-stack, 100% free ($0/month) predictive analytics and macro intelligence terminal that blends quantitative time-series forecasting (**StatsForecast** + **LightGBM Quantile Regression**) with **SHAP explainability**, **Open-Meteo** weather anomalies, **GDELT 2.0 / RSS** news shock extraction, and a **grounded Analyst Q&A** interface across **18 global commodities and currencies**.

---

## Architecture

```text
[GitHub Actions Cron (Every 6h)]
   ├── Market & FX: yfinance + optional FRED
   ├── Weather Anomalies: Open-Meteo (30-day rolling anomalies)
   ├── News & Risk Signals: RSS (feedparser) + GDELT 2.0 -> TF-IDF deduplication
   ├── Shock Scoring: Tiered Free LLM (Cerebras / Gemini / Groq / Ollama) + deterministic fallback
   ├── Forecasting Engine: StatsForecast (AutoETS) + LightGBM Quantile (P10/P50/P90) + SHAP
   └── Storage: Neon Serverless Postgres (or local SQLite)

[Cloud Hosting ($0/month)]
   ├── Frontend: React + TypeScript + Tailwind CSS + Recharts (Vercel Hobby)
   ├── Backend API & ML Inference: FastAPI + Uvicorn Docker (Hugging Face Spaces)
   └── Database: Neon Serverless Postgres
```

---

## Tracked Universe (18 Global Instruments)

- **Energy (4):** WTI Crude Oil (`CL=F`), Brent Crude Oil (`BZ=F`), Henry Hub Natural Gas (`NG=F`), RBOB Gasoline (`RB=F`)
- **Agriculture (5):** CBOT Wheat (`ZW=F`), CBOT Corn (`ZC=F`), CBOT Soybeans (`ZS=F`), Raw Sugar #11 (`SB=F`), ICE Arabica Coffee (`KC=F`)
- **Metals (4):** COMEX Gold (`GC=F`), COMEX Copper (`HG=F`), COMEX Silver (`SI=F`), NYMEX Platinum (`PL=F`)
- **Currencies (5):** EUR/USD (`EURUSD=X`), USD/JPY (`JPY=X`), USD/INR (`INR=X`), AUD/USD (`AUDUSD=X`), USD/BRL (`BRL=X`)

---

## Data Science & Modeling Highlights

1. **Probabilistic Multi-Horizon Forecasting (1–4 Weeks Ahead):**
   - **Statistical Baseline:** Nixtla `StatsForecast` (`AutoETS` with `SeasonalNaive` fallback).
   - **Shock-Adjusted Model:** Direct multi-horizon `LightGBM` quantile regressors ($\alpha \in \{0.10, 0.50, 0.90\}$) incorporating price lags, rolling volatility, cyclical seasonality, Open-Meteo temperature/precipitation anomalies, and exponentially decayed news shocks ($S_t = \text{raw}_t + 0.75 \cdot S_{t-1}$).
2. **3-Model Ablation & Walk-Forward Validation:**
   - Rolling-origin cross-validation (12 weekly origins) benchmarking **Statistical Baseline** vs. **Price-Only LightGBM** vs. **Shock-Augmented LightGBM** (`MAE`, `RMSE`, `sMAPE`, `Directional Accuracy`, and empirical `80% Interval Coverage`).
3. **Explainability & Interactive What-If Simulation:**
   - `SHAP` (`TreeExplainer`) attributes every 1-week forecast into human-readable driver groups (`Price Momentum`, `Volatility & Seasonality`, `Weather Anomalies`, `News & Geopolitical Shocks`, `GDELT Media Tone`).
   - Live scenario sliders re-run the trained quantile models in milliseconds.
4. **Cross-Asset Macro Lab:**
   - $18 \times 18$ weekly log-return Pearson correlation matrix, 12-week annualized volatility regimes (`Low` / `Normal` / `Elevated`), and Risk–Return Frontier.

---

## Local Development

```powershell
# 1. Backend & Python ML environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Ingest data & run forecasting pipeline
.\.venv\Scripts\python.exe -m econpulse.pipeline

# 3. Build React frontend
cd frontend
npm install
npm run build
cd ..

# 4. Start unified FastAPI + React server
.\.venv\Scripts\uvicorn.exe econpulse.api:app --host 127.0.0.1 --port 8088
```

Open `http://127.0.0.1:8088/` in your browser.

---

## Optional Free Environment Variables (`.env`)

| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL` | Neon Serverless Postgres URI (defaults to local `sqlite:///data/econpulse.db`) |
| `FRED_API_KEY` | Optional free St. Louis Fed API key |
| `CEREBRAS_API_KEY` / `GEMINI_API_KEY` / `GROQ_API_KEY` | Optional free-tier LLM keys for batched news extraction & natural-language Q&A |
