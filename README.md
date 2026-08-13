# Underwriting Analysis System

An automated, intelligent underwriting system designed to analyze bank statement PDFs, extract transaction data via OCR, classify behavioural patterns, and forecast future cash flow.

## 🚀 Features

The system is built in **7 distinct phases**, ensuring a robust, fault-tolerant pipeline:

### 1. OCR Extraction & Normalization
* Parses raw PDF bank statements.
* Uses intelligent Regex extraction to normalize transactions into a standard schema (Date, Amount, Type, Balance).
* Automatically cleans formatting anomalies and irregular character spacings.

### 2. Data Validation Engine
* Strict verification of running balances: `Balance(N) = Balance(N-1) + Credit - Debit`.
* Flags balance mismatches and duplicate transactions.
* Maintains a clean, validated `transactions` array for downstream analysis.

### 3. Behavioural Feature Analysis
* Analyzes timing behaviour (e.g., transactions within 24h/48h of a credit).
* Tracks Credit $\rightarrow$ Debit flow patterns.
* Identifies recurring debit patterns and repeated transaction amounts.
* Aggregates features on a per-month basis.

### 4. Account Behaviour Classification
Classifies the transactional behaviour into specific underwriting profiles:
* **CURRENT (Pass-Through):** High credit velocity, immediate debits, low balance retention.
* **SAVINGS (Retention):** High balance retention, recurring debits, stable cash flow.
* **UNCLASSIFIED:** Insufficient history or conflicting signals.

### 5. Cash-Flow Forecasting (Machine Learning)
* Utilizes a pre-trained Scikit-Learn `RandomForestRegressor` (`forecast_model.pkl`).
* Maps 12 specific behavioural and statistical features from the current month to predict the **Next-Month Total Credit** volume.
* Fully fault-isolated: If the model is missing data, forecasting safely skips without breaking the core analysis pipeline.

### 6. Automated PDF Report Generation
* Generates a professional, downloadable **Underwriting Analysis Report**.
* Built using `reportlab`.
* Includes Data Quality metrics, Transaction Summaries, Classification results, Behavioural Evidence, and the Next-Month Forecast.
* Formatted in Indian Rupees (₹).

### 7. Modern Frontend Interface
* React + TypeScript + Vite.
* Secure, local file dropzone.
* Beautiful glassmorphic UI with dynamic state handling (Uploading, Processing Complete, Error states).
* Direct integration to download the generated analysis report.

---

## 🛠️ Architecture & Tech Stack

**Backend:**
* **Framework:** Flask (Python 3)
* **Libraries:** `reportlab` (PDF generation), `scikit-learn` & `joblib` (ML Forecasting), standard libraries (`re`, `datetime`, `statistics`).
* **Endpoints:**
  * `POST /api/upload`: Handles PDF upload, OCR, Normalization, Classification, and Forecasting.
  * `POST /api/report`: Generates the PDF underwriting report from the analysis payload.

**Frontend:**
* **Framework:** React 18, TypeScript, Vite
* **Styling:** Custom CSS (Glassmorphism, Inter font)
* **Components:** `UploadPanel.tsx` manages the entire user flow.

---

## ⚙️ Getting Started

### Prerequisites
* Python 3.10+
* Node.js 18+

### 1. Backend Setup
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
# (Make sure Flask, reportlab, scikit-learn, joblib, flask-cors are installed)

# Start the Flask server
python3 app.py
```
*The backend will run on `http://localhost:5000`.*

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
*The frontend will run on `http://localhost:5173`.*

---

## 📁 Project Structure

```
underwriting/
├── backend/
│   ├── app.py                     # Flask entry point & API routes
│   ├── behaviour_analyzer.py      # Aggregates transaction statistics
│   ├── classifier.py              # Current vs Savings logic
│   ├── forecast_adapter.py        # Maps Phase 5 data to the ML model
│   ├── forecast_service.py        # ML Model execution
│   ├── report_service.py          # PDF ReportLab generation
│   ├── forecast_model.pkl         # Pre-trained ML model
│   ├── forecast_model_metadata.json 
│   ├── uploads/                   # Temporary PDF storage
│   └── reports/                   # Generated PDF Underwriting reports
└── frontend/
    ├── src/
    │   ├── components/
    │   │   └── UploadPanel.tsx    # Main UI Component
    │   ├── App.tsx
    │   ├── main.tsx
    │   └── index.css              # Glassmorphic UI styles
    ├── package.json
    └── vite.config.ts
```

---

## 🔒 Security & Data Privacy
- **Stateless Processing:** Uploaded PDFs are processed in memory or temporary storage and can be configured to auto-delete.
- **Local ML Execution:** The `forecast_model.pkl` runs locally within the Flask environment. No external API calls are made for inference.
- **Fault Tolerance:** Each phase (OCR -> Classification -> Forecast -> Report) is deeply decoupled. A failure in forecasting will still return a valid OCR classification.
