# Bonus Analysis Conclusion

- **Customer behaviour:** 8,968 night buyers averaged 3.44 daytime orders per user after launch, compared with 3.44 for 33,032 non-night buyers. Before launch, their respective averages were 3.45 and 3.40.
- **Observed daytime difference:** +0.0018 daytime orders per user (95% CI -0.0694 to 0.0731; p = 0.960). The baseline-stratified difference was -0.04 across strata covering 100.0% of assigned users. This is an association, not evidence that night ordering causes daytime orders.
- **Four-week demand:** The Seasonal naive model forecasts approximately 14,152 delivered night orders from 23 November to 20 December 2026 (the 28 nights after the dataset ends), versus 14,280 in the most recent four observed weeks. Pooled chronological backtest MAE was 20.66 orders per night.
- **Financial scenario:** At unchanged variable contribution and scheduled operating costs, the four-week scenario contribution is approximately INR -341,061. 4 of four forecast weeks are below the estimated aggregate break-even demand.

### Business Interpretation

Use the forecast to plan staffing and test demand scenarios, rather than
treating it as a guarantee. Changes to fees, operating hours, store
availability or seasonality could materially change realised volumes.
Retrospective night-buyer groups cannot establish a causal habit effect.
The randomized fee-waiver experiment in notebook 05 remains the stronger
evidence for the effect of free delivery.

### Limitations

Only eight post-launch weeks are available. Forecast model selection
uses overlapping chronological validation windows and the residual bands
are illustrative. Delivered orders are a proxy for observed demand, not
unconstrained requests. The break-even scenario holds revenue mix and
costs constant and should be updated after changes in operating policy.
