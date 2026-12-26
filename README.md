# Zippto Night Owl Analysis

**Author:** Vedant Anilrao Wadhonkar  
**Tools:** Python, Pandas, NumPy, SQLite, SciPy, Matplotlib, Plotly and Streamlit  
**Analysis period:** 3 August to 22 November 2026  
**Night delivery launch:** 28 September 2026, 00:00 IST

[Live Streamlit dashboard](https://zippto-night-owl-vedant.streamlit.app/) | [Final project report](reports/Zippto_Night_Owl_Report.pdf) | [GitHub repository](https://github.com/VedantWadhonkar/Zippto-Night-Owl-Analysis)

## 1. Project overview

Zippto introduced delivery between midnight and 4 AM in four cities and waived the delivery fee for a randomly selected half of its users. The goal of this project is to find out whether night delivery is profitable, whether free delivery increases demand, and whether that increase lasts over time.

I cleaned the supplied order data, calculated contribution margin using the cost sheet, answered the 12 business questions using SQLite, analysed the fee-waiver experiment, and built an interactive dashboard. The additional analysis covers daytime ordering behaviour and a four-week night demand forecast.

## 2. Key findings

| Metric | Result |
|---|---:|
| Raw order rows | 340,249 |
| Delivered orders after cleaning | 316,981 |
| Delivered orders since launch | 173,726 |
| Night orders since launch | 29,343 |
| Night share of orders | 16.89% |
| Day contribution per order | INR 97.17 |
| Night contribution per order | -INR 21.52 |
| Total night contribution | -INR 631,513.43 |
| Night repeat rate | 85.72% |
| Night / day on-time delivery | 80.31% / 66.58% |
| Free-delivery night order lift | 14.85% |
| Four-week night order forecast | 14,152 |

Night delivery has repeat demand, but its present operating costs make the service unprofitable. The randomized fee waiver increased night orders per assigned user, but reduced night contribution by INR 12.48 per assigned user. The order lift fell from 36.57% in week one to approximately zero in week eight.

**Recommendation:** End the blanket free-delivery waiver, test a paid night-delivery pilot in Bengaluru, assess lower-cost operating schedules in Hyderabad and Gurugram, and review contribution and retention after four weeks.

## 3. Project deliverables

- [Final report](reports/Zippto_Night_Owl_Report.pdf): methodology, findings, all 12 answers with SQL, experiment results and bonus analysis.
- [CFO decision memo](reports/cfo_memo.pdf): one-page decision, evidence and risks.
- [AI judgment](reports/ai_usage.md): how AI was used, how its results were checked, and an actual mistake that was corrected.
- [Business questions SQL](sql/business_questions.sql): reproducible SQLite queries.
- [Business answer table](outputs/business_answer_table.csv): answers and queries in one file.
- [Live Streamlit dashboard](https://zippto-night-owl-vedant.streamlit.app/): deployed dashboard with operational filters, experiment readout and Ask the Data.

## 4. Project structure

The filenames below are the recommended final names. If a downloaded notebook has a suffix such as "(1)", rename it to match before publishing.

```text
Zippto_Night_Owl_Analysis/
├── data/
│   ├── raw/                        # Assignment data (local only)
│   └── cleaned/                    # Generated datasets (local only)
├── notebooks/
│   ├── 01_data_understanding.ipynb
│   ├── 02_data_cleaning.ipynb
│   ├── 03_unit_economics.ipynb
│   ├── 04_business_questions.ipynb
│   ├── 05_experiment_analysis.ipynb
│   └── 06_bonus_analysis.ipynb
├── outputs/                        # Aggregate results, audit tables and charts
├── sql/
│   └── business_questions.sql
├── dashboard/
│   ├── app.py                      # Original dashboard
│   ├── app_with_chat.py            # Dashboard with chat
│   └── app_cloud.py                # Community Cloud entry point
├── reports/
│   ├── Zippto_Night_Owl_Report.pdf
│   ├── cfo_memo.pdf
│   └── ai_usage.md
├── README.md
├── requirements.txt
└── .gitignore
```

## 5. Data and definitions

The source is the assignment-provided [Zippto Night Owl v1.1 dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip), which includes orders, customers, stores, riders, experiment assignments, cost information and the business questions.

- **Night:** 00:00 inclusive to 04:00 exclusive IST.
- **Since launch:** 28 September 2026 inclusive to 23 November 2026 exclusive.
- **Orders:** Unique, delivered, non-test orders after cleaning.
- **Net GMV:** Gross GMV minus refunds.
- **AOV:** Gross GMV divided by delivered orders.
- **On-time delivery:** Delivered minutes less than or equal to promised minutes.
- **Night repeat:** Percentage of night buyers with at least two delivered night orders since launch.
- **Experiment:** Compare randomized assignment groups, including users who did not order.

Raw records are not modified. Duplicate IDs, mixed timestamps, inconsistent city names, test orders, cancellations and refunds are handled in notebook 02.

The main unit economics formula follows the supplied cost sheet:

```text
Net revenue = 22% × (GMV - discount) + delivery fee
Variable contribution = Net revenue - rider cost - packaging
Contribution = Variable contribution - scheduled night store cost
Contribution per order = Total contribution / delivered orders
```

Night store costs are calculated from a complete 16-store, 56-night calendar, independent of order volume. A refund-adjusted sensitivity is reported separately.

## 6. How to run the analysis locally

Python 3.12 is recommended. The requirements file records the package versions used for the tested dashboard/analysis environment, with compatible ranges for notebook support.

1. Download and extract the assignment archive. Copy its source data files into `data/raw/`.
2. Open the project root in VS Code.
3. Create and activate a virtual environment if one does not already exist. In Windows PowerShell:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   On macOS/Linux, activate with `source .venv/bin/activate`.

4. Select the environment as the notebook kernel. Run notebooks 01 through 06 in numerical order using **Run All**.
5. Check the exported summaries, SQL answer table and validation results in `outputs/` and `sql/`.

SQLite is part of Python's standard library; a separate database server is not required. Notebook 04 constructs the SQLite tables and views used by the SQL file.

## 7. Dashboard

Run from the project root after generating the cleaned datasets and outputs:

```bash
streamlit run dashboard/app_with_chat.py
```

The dashboard contains five tabs:

- **Overview:** Orders, GMV, AOV, margin, repeat rate, on-time rate and demand trends.
- **Unit economics:** Revenue, variable costs, scheduled store costs and contribution.
- **Customers & delivery:** Repeat ordering, delivery performance and refunds.
- **Experiment:** Assignment balance, group results, confidence intervals and weekly effects.
- **Ask the Data:** Supported natural-language questions, predefined calculations and validated CSV results.

Operational filters include city, store, hour band, week, experiment group and the analysis period. The experiment and forecast readouts retain their full-cohort scope to preserve valid denominators.

The chatbot uses a rule-based approach rather than a generative AI service. No API key is required. Unsupported questions are declined rather than answered with invented results.

### Dashboard data prerequisites

The current app requires the following files generated locally:

- `data/cleaned/orders_with_economics.csv`
- `data/cleaned/experiment_assignment.csv`
- `data/cleaned/stores.csv`
- `outputs/store_night_calendar.csv`

Notebook 05 and 06 aggregate exports enable the experiment and bonus readouts. For a fresh clone or Cloud deployment, the cloud entry point prepares the necessary runtime files from the official assignment dataset.

### Cloud deployment

The [live dashboard](https://zippto-night-owl-vedant.streamlit.app/) uses Streamlit Community Cloud, Python 3.12, branch `main` and entry point `dashboard/app_cloud.py`. It downloads the assignment archive on first use if the inputs are absent, recreates the cleaning and cost calculations, validates the counts and margins, and uses the committed aggregate exports for the statistical and forecast readouts. To test the same path locally:

```bash
python dashboard/app_cloud.py --prepare-only --force
streamlit run dashboard/app_cloud.py
```

The runtime uses replacement customer and order keys and hour-level placement timestamps, retaining only the attributes required by the dashboard. Runtime datasets remain under the ignored `data/cleaned/` directory. The published overview was observed with 173,726 delivered orders, INR 9.51 crore net GMV and a 16.89% night share.

## 8. Experiment and limitations

The experiment compares all assigned users in the treatment and control groups. Randomization checks examine the sample ratio, baseline balance and observed fee compliance. Customer-level statistical tests and confidence intervals assess frequency, conversion, AOV and margin. Secondary and weekly p-values use Holm adjustment.

The fee-waiver experiment identifies the effect of assigning free delivery, not the causal effect of launching the night service. Eight post-launch weeks are insufficient to establish a lasting habit after the offer ends. City comparisons and daytime cohorts are observational. The forecast is based on delivered orders and assumes comparable operating conditions.

## 9. AI use and verification

ChatGPT assisted with planning, coding, debugging, analysis, dashboard development and documentation. I executed the notebooks locally and reviewed the resulting counts, cost calculations, test outputs and dashboard.

One AI-generated city mapping initially missed trailing whitespace in two city names. The assertion exposed the issue; stripping the whitespace before mapping corrected it. The details and further verification are recorded in the AI judgment file.

## 10. Public repository and data handling

The [public repository](https://github.com/VedantWadhonkar/Zippto-Night-Owl-Analysis) contains the code, report, SQL and reviewed aggregate outputs. The raw dataset and row-level cleaned data are excluded from Git by default. Verify the assignment's data-sharing requirements before distributing any dataset, customer-level records or notebook outputs that display individual records.

The deployed app retrieves the assignment-provided data at runtime and does not publish the source order records in GitHub. Do not commit credentials or secrets. The app exposes aggregate results rather than source transactions.
