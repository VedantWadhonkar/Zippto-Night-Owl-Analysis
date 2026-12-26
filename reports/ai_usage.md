# Zippto Night Owl Analysis

## M7 - AI Judgment and Verification

**Author:** Vedant Anilrao Wadhonkar  
**AI tool:** ChatGPT  
**Purpose:** Analytical guidance, code generation, debugging, verification support and documentation.

## 1. Where AI helped

I used ChatGPT as a project assistant while working in VS Code. It helped structure the analysis, explain the business logic, generate Python and SQL code, troubleshoot errors and prepare documentation. I executed the suggested code locally and shared notebook outputs and screenshots for review.

| Project stage | AI assistance | Verification evidence |
|---|---|---|
| Data understanding and cleaning | Suggested Pandas operations for duplicates, city names, timezones, test records and refunds. | Executed notebook 02 and checked the audit, row reconciliation, and 14 final validation checks. |
| Unit economics | Helped implement the supplied revenue formula, hourly rider and packaging costs, and a complete store-night calendar. | Checked the supplied cost sheet, the 896 scheduled store-nights, INR 2,060,800 in night operating costs, and financial reconciliation. |
| Business questions | Generated the SQLite notebook, its 12 queries and the export code. | Executed notebook 04 locally, checked all 12 results and reconciled the key totals against notebook 02 and notebook 03. |
| Experiment analysis | Generated notebook 05, including intention-to-treat analysis, statistical tests, confidence intervals and weekly analysis. | Ran the notebook on all 42,000 assigned users and reviewed its group, balance, significance and reconciliation outputs. |
| Dashboard and decision memo | Generated the Streamlit application code and drafted the CFO memo from validated results. | Ran the application locally; inspected the unit economics dashboard and filter interface. AI's separate application tests also reconciled the dashboard metrics against the data. |

AI generated substantial portions of the implementation, particularly the complete business questions notebook, experiment notebook and Streamlit application. This project should not be represented as entirely unaided work.

## 2. How the analysis was checked

I used executable validation checks instead of accepting the AI-generated explanations as evidence.

- **Duplicate and row reconciliation:** 340,249 raw rows became 316,981 delivered orders. The duplicate count was 3,702 (1,133 exact duplicates and 2,569 further duplicates after standardisation). After deduplication, 900 test rows, 8,661 cancelled rows and 10,005 refund transaction rows were excluded from the delivered-order count.
- **Timezone checks:** 102,224 raw UTC timestamp rows were identified before deduplication. UTC timestamps were converted to IST before classifying the midnight delivery window.
- **Refund reconciliation:** All 10,005 retained refund records matched an original delivered order. Their amounts were preserved in net GMV rather than counted as additional deliveries.
- **Financial reconciliation:** The scheduled fixed operating cost was calculated from the complete 16-store, 56-night calendar, including any zero-order nights. The resulting margins matched the SQL analysis: INR 97.17 per day order and -INR 21.52 per night order. The refund-adjusted scenario was kept separate from the primary cost-sheet calculation.
- **Statistical judgment:** The experiment denominator included all assigned users, including those with no delivered orders. The primary lift of 14.85% was tested at the customer level, and exploratory p-values were adjusted for multiple testing. The experiment estimates the effect of fee-waiver assignment, not the causal effect of launching the service.

These checks are available in the executed notebooks and exported CSV summaries, so an evaluator can reproduce the analysis rather than rely solely on AI-generated prose.

## 3. One specific example where AI was wrong

### City-name standardisation overlooked trailing whitespace

The initial AI-generated mapping dictionary covered the visible city spellings, but the mapping operation did not remove whitespace:

```python
mapped_cities = orders["city"].map(city_mapping)
assert mapped_cities.notna().all(), "Unmapped city found"
```

When I ran the cell, it failed with:

```text
AssertionError: Unmapped city found
```

The assertion stopped the operation before the original city column was overwritten. I shared the error and then ran diagnostic checks using unmatched city counts and `repr()`. These showed that some values appeared as `"bengaluru "` and `"hyderabad "`, with trailing spaces.

| Unmatched value | Rows after exact deduplication |
|---|---:|
| `"bengaluru "` | 11,621 |
| `"hyderabad "` | 9,037 |
| **Total** | **20,658** |

The corrected operation was:

```python
mapped_cities = orders["city"].str.strip().map(city_mapping)
assert mapped_cities.notna().all(), "Unmapped city found"
orders["city"] = mapped_cities
```

After correction, the notebook recorded 102,281 city-standardised rows at that stage, four valid cities, zero missing city names and no records removed by the city transformation. I retained the assertion as a safeguard.

**Why this matters:** If the original mapping had silently converted unrecognised names to missing values, the city-level GMV and profitability reports could have excluded valid transactions. The diagnostic step exposed a problem that was not evident from the initial displayed city counts.

## 4. Final judgment and limitations

AI accelerated development and helped identify useful analytical approaches, but its output was treated as a draft requiring execution, validation and business interpretation. The cost sheet, original data and experiment assignment were the authoritative inputs. Statistical significance was not treated as proof of profitability or long-term habit formation.

The four-week paid-delivery pilot proposed in the CFO memo is a business recommendation, not a result directly established by the experiment. It requires further testing. Before public submission, dataset redistribution permissions should be checked and unnecessary customer-level information should not be published.

## 5. Evidence locations

- `notebooks/01_data_understanding.ipynb`
- `notebooks/02_data_cleaning.ipynb`
- `notebooks/03_unit_economics.ipynb`
- Business questions notebook (04) and `sql/business_questions.sql`
- `notebooks/05_experiment_analysis.ipynb`
- `outputs/data_quality_audit.csv`
- `outputs/data_validation_summary.csv`
- `outputs/cleaning_summary.csv`
- `outputs/hour_band_margin_summary.csv`
- `outputs/business_answer_table.csv`
- `outputs/experiment_effects.csv`
- `outputs/experiment_weekly_effects.csv`
- `dashboard/app.py`
- `reports/cfo_memo.pdf`
