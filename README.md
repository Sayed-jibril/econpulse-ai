# EconPulse AI — Commodity Price & Economic Shock Forecaster

[![Live Demo](https://img.shields.io/badge/Live_App-Vercel-0ea5e9?style=for-the-badge&logo=vercel)](https://econpulse-ai-a3so-git-main-ziyat1.vercel.app/)
[![GitHub](https://img.shields.io/badge/Stack-100%25_Free_%240%2Fmo-10b981?style=for-the-badge)](https://github.com/Sayed-jibril/econpulse-ai)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-TypeScript-61dafb?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)

**Live Web App:** **https://econpulse-ai-a3so-git-main-ziyat1.vercel.app/**

**EconPulse AI** is a full-stack, **100% free ($0/month)** predictive analytics and macro intelligence terminal that combines quantitative time-series forecasting (**StatsForecast AutoETS** + **LightGBM Quantile Regression**) with **SHAP explainability**, **Open-Meteo** regional weather anomalies, **GDELT 2.0 / RSS** news shock extraction, and a **grounded Analyst Q&A** assistant across **18 global commodities and currencies**.

![EconPulse AI Dashboard Preview](docs/preview.jpg)

---

## Key Features

- **Market Overview:** Real-time `LIVE 60s` parallel Yahoo Finance ticks, 4-card KPI strip, interactive probabilistic forecast fan chart (`P10–P90` confidence band vs. `AutoETS` baseline) with `EMA-20` and `Bollinger 2σ` overlays, grounded Executive Outlook Brief, SHAP Driver Attribution, and 4-Horizon Forecast Ladder (`W+1` to `W+4`).
- **What-If Shock Simulator:** Instant scenario stress-testing across News/Supply Shock, Temperature Anomaly (`°C`), GDELT Media Tone, and Volatility Regime multipliers with `Reset`, `Supply +`, and `Slump -` presets.
- **Cross-Asset Macro Lab:** $18 \times 18$ weekly log-return Pearson correlation matrix, 12-week annualized volatility vs. 4-week expected return Risk–Return Frontier, and regional Open-Meteo weather anomaly monitor.
- **News & Risk Signals:** TF-IDF deduplicated RSS/GDELT headlines scored into structured directional risk categories (`supply_disruption`, `weather_shock`, `policy_tariff`, `demand_surge`, `macro_neutral`) with exponential shock decay.
- **Validation & Grounded Analyst Q&A:** 12-week rolling-origin 3-model ablation study (**Statistical Baseline** vs. **Price-Only LightGBM** vs. **Shock-Augmented LightGBM**), Walk-Forward `Fit` / `Residuals` diagnostics, CSV benchmark export, and a multi-intent quantitative Q&A assistant.
- **Dark & Light Themes + Responsive Design:** Institutional Dark Mode (`#0B0E14`) and high-contrast Light Mode (`#F4F6F9`), responsive across desktop, tablet, and mobile slide-over navigation.

---

## Tracked Market Universe (18 Global Instruments)

| Asset Class | Instruments | Symbols |
| :--- | :--- | :--- |
| **Energy (4)** | WTI Crude Oil, Brent Crude Oil, Henry Hub Natural Gas, RBOB Gasoline | `CL=F`, `BZ=F`, `NG=F`, `RB=F` |
| **Agriculture (5)** | CBOT Wheat, CBOT Corn, CBOT Soybeans, Raw Sugar #11, ICE Arabica Coffee | `ZW=F`, `ZC=F`, `ZS=F`, `SB=F`, `KC=F` |
| **Metals (4)** | COMEX Gold, COMEX Copper, COMEX Silver, NYMEX Platinum | `GC=F`, `HG=F`, `SI=F`, `PL=F` |
| **Currencies (5)** | EUR/USD, USD/JPY, USD/INR, AUD/USD, USD/BRL | `EURUSD=X`, `JPY=X`, `INR=X`, `AUDUSD=X`, `BRL=X` |

---

## System Architecture ($0/Month Serverless Stack)

```text
[GitHub Actions Cron (Every 6h)]
   ├── Market & FX: yfinance + optional FRED
   ├── Weather Anomalies: Open-Meteo (30-day rolling anomalies)
   ├── News & Risk Signals: RSS (feedparser) + GDELT 2.0 -> TF-IDF deduplication
   ├── Shock Scoring: Tiered Free LLM (Cerebras / Gemini / Groq / Ollama) + lexicon fallback
   ├── Forecasting Engine: StatsForecast (AutoETS) + LightGBM Quantile (P10/P50/P90) + SHAP
   └── Storage: Neon Serverless Postgres

[Vercel Unified Deployment (Frontend + Serverless API)]
   ├── Frontend: React + TypeScript + Tailwind CSS + Recharts (frontend/dist)
   ├── Backend API: FastAPI Python Serverless Function (api/index.py)
   └── Live Ticks: Parallel Yahoo Finance HTTP chart quotes + Neon Postgres queries
```

---

## Data Science & Modeling Methodology

1. **Multi-Horizon Quantile Forecasting (1–4 Weeks Ahead):**
   - **Statistical Baseline:** Nixtla `StatsForecast` (`AutoETS` with `SeasonalNaive` fallback).
   - **Shock-Adjusted Model:** Direct multi-horizon `LightGBM` quantile regressors ($\alpha \in \{0.10, 0.50, 0.90\}$) trained on lagged prices, rolling returns/volatility, cyclical week-of-year features, Open-Meteo 30-day temperature/precipitation anomalies, and exponentially decayed news shocks ($S_t = \text{raw}_t + 0.75 \cdot S_{t-1}$).
2. **3-Model Ablation & Walk-Forward Validation:**
   - 12-week rolling-origin cross-validation comparing **Statistical Baseline**, **Price-Only LightGBM**, and **Shock-Augmented LightGBM** using `MAE`, `RMSE`, `sMAPE`, `Directional Accuracy (%)`, and empirical `80% Interval Coverage (%)`.
3. **Explainability & Zero-Hallucination Grounding:**
   - `SHAP` (`TreeExplainer`) computes exact marginal feature-group contributions; executive briefs and Analyst Q&A responses are strictly grounded in stored Postgres metrics.

---

## Project Structure

```text
econpulse-ai/
├── api/index.py                  # Vercel Python serverless FastAPI entrypoint
├── config/assets.yaml            # 18-instrument registry (tickers, coordinates, keywords)
├── docs/preview.jpg              # Dashboard preview screenshot
├── frontend/                     # React + TypeScript + Tailwind CSS + Recharts UI
├── src/econpulse/
│   ├── api.py                    # FastAPI REST endpoints + SPA serving
│   ├── config.py                 # Pydantic settings & asset loader
│   ├── db/                       # SQLAlchemy ORM models & Neon/SQLite session
│   ├── ingest/                   # Market (yfinance/FRED), Open-Meteo weather, RSS/GDELT news
│   ├── llm/                      # Tiered free LLM router, batched JSON extractor & Q&A engine
│   ├── models/                   # Feature engineering, LightGBM/StatsForecast/SHAP & Macro Lab
│   └── pipeline.py               # End-to-end ingestion, training & briefing orchestrator
├── tests/test_core.py            # Automated pytest suite
├── .github/workflows/daily_ingest.yml
├── pyproject.toml
├── requirements.txt
└── vercel.json
```

---

## Local Development

```powershell
# 1. Create virtual environment and install full ML + dev dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Run unit tests
.\.venv\Scripts\pytest.exe -q

# 3. Ingest market, weather & news data and train models
.\.venv\Scripts\python.exe -m econpulse.pipeline

# 4. Build React frontend
cd frontend
npm install
npm run build
cd ..

# 5. Start unified FastAPI + React server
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
