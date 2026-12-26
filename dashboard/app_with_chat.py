"""Zippto Night Owl | Interactive analytics dashboard (M5).
Author: Vedant Anilrao Wadhonkar
Run from the project root: streamlit run dashboard/app.py
Requires validated outputs from notebooks 02, 03 and 05.
Optional Ask the Data readouts use notebooks 04 and 06.
"""
from pathlib import Path
import re
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).resolve().parent
BASE_DIR = HERE.parent if HERE.name == "dashboard" else HERE
CLEANED = BASE_DIR / "data" / "cleaned"
OUTPUT = BASE_DIR / "outputs"
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")
PRE_START = LAUNCH - pd.Timedelta(weeks=8)
DAY_COLOR = "#0F957D"
NIGHT_COLOR = "#635BCA"
CONTROL_COLOR = "#73839A"
FREE_COLOR = "#087FCA"
GROUP_LABELS = {"control": "Control", "free_delivery": "Free delivery"}
BANDS = ["Day", "Night"]
GROUPS = ["control", "free_delivery"]
PALETTE = {"Day": DAY_COLOR, "Night": NIGHT_COLOR, "Control": CONTROL_COLOR, "Free delivery": FREE_COLOR}

def safe_ratio(num, den, multiplier=1):
    return multiplier * num / den if den else np.nan

def money(value):
    return "N/A" if pd.isna(value) else f"{'−' if value < 0 else ''}₹{abs(value):,.2f}"

def pct(value):
    return "N/A" if pd.isna(value) else f"{value:,.2f}%"

def compact_money(value):
    if pd.isna(value):
        return "N/A"
    sign = "−" if value < 0 else ""
    x = abs(value)
    if x >= 1e7:
        return f"{sign}₹{x/1e7:,.2f} Cr"
    if x >= 1e5:
        return f"{sign}₹{x/1e5:,.2f} L"
    return f"{sign}₹{x:,.0f}"

def week_label(w):
    start = (LAUNCH + pd.Timedelta(weeks=int(w)-1)).strftime("%d %b")
    return f"{'Post' if w > 0 else 'Pre'} W{w if w > 0 else 1-w} · {start}"

def load_data(base):
    cleaned, output = base/"data"/"cleaned", base/"outputs"
    required = {
        "orders": cleaned/"orders_with_economics.csv",
        "assignment": cleaned/"experiment_assignment.csv",
        "calendar": output/"store_night_calendar.csv",
        "stores": cleaned/"stores.csv",
    }
    missing = [str(p.relative_to(base)) for p in required.values() if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing files. Run notebooks 02 and 03 first: " + ", ".join(missing))
    columns = [
        "order_id","customer_id","store_id","city","created_at_ist","status",
        "gmv","net_gmv","refund_amount","discount","delivery_fee","net_revenue",
        "rider_cost_per_order","packaging_cost","delivered_minutes","promised_minutes"
    ]
    orders = pd.read_csv(required["orders"], usecols=columns, parse_dates=["created_at_ist"])
    assignment = pd.read_csv(required["assignment"],usecols=["customer_id","experiment_group"])
    cal = pd.read_csv(required["calendar"],parse_dates=["order_date"])
    stores = pd.read_csv(required["stores"],usecols=["store_id","city","night_enabled"])
    if not orders["order_id"].is_unique or not orders["status"].eq("DELIVERED").all():
        raise ValueError("Orders are not unique delivered records. Re-run notebook 02.")
    if not assignment["customer_id"].is_unique or set(assignment["experiment_group"]) != set(GROUPS):
        raise ValueError("Unexpected experiment assignment data.")
    if cal.duplicated(["store_id","order_date"]).any():
        raise ValueError("Store-night calendar contains duplicate keys.")
    if orders[columns].isna().any().any():
        raise ValueError("Required order attributes contain missing values.")
    orders = orders.merge(assignment,on="customer_id",how="left",validate="many_to_one")
    if orders["experiment_group"].isna().any():
        raise ValueError("Some delivered orders have no experiment assignment.")
    orders = orders.loc[orders["created_at_ist"].ge(PRE_START)&orders["created_at_ist"].lt(END)].copy()
    orders["order_date"] = orders["created_at_ist"].dt.normalize()
    orders["order_hour"] = orders["created_at_ist"].dt.hour
    orders["week_number"] = ((orders["created_at_ist"]-LAUNCH).dt.days//7+1).astype(int)
    orders["hour_band"] = np.where(orders["order_hour"]<4,"Night","Day")
    orders["is_on_time"] = orders["delivered_minutes"].le(orders["promised_minutes"]).astype(int)
    orders["variable_cm"] = orders["net_revenue"]-orders["rider_cost_per_order"]-orders["packaging_cost"]
    cal = cal.loc[cal["order_date"].ge(LAUNCH)&cal["order_date"].lt(END)].copy()
    expected = int(stores["night_enabled"].sum())*56
    if len(cal)!=expected or cal["order_date"].nunique()!=56:
        raise ValueError("Incorrect store-night calendar. Re-run notebook 03.")
    night_count = int((orders["week_number"].gt(0)&orders["hour_band"].eq("Night")).sum())
    if cal["night_order_count"].sum()!=night_count:
        raise ValueError("Calendar and delivered night orders do not reconcile.")
    # Keep fixed costs in a separate fact table. Calendar rows survive even
    # if there are no orders in the filtered slice. Allocate by overall assigned
    # user share (same convention as notebook 05) to enable additive group filters.
    shares = assignment["experiment_group"].value_counts(normalize=True).rename("share").reset_index()
    shares.columns = ["experiment_group","share"]
    costs = cal[["store_id","city","order_date","night_store_cost"]].merge(shares,how="cross")
    costs["fixed_cost"] = costs["night_store_cost"]*costs["share"]
    costs["hour_band"] = "Night"
    costs["week_number"] = ((costs["order_date"]-LAUNCH).dt.days//7+1).astype(int)
    if not np.isclose(costs["fixed_cost"].sum(),cal["night_store_cost"].sum(),atol=.01):
        raise ValueError("Fixed costs do not reconcile.")
    return orders, costs, stores

@st.cache_data(show_spinner="Loading validated datasets...")
def cached_load(base, signatures):
    return load_data(Path(base))

@st.cache_data
def load_experiment(base, signatures):
    output=Path(base)/"outputs"
    names=["experiment_group_summary.csv","experiment_effects.csv","experiment_weekly_effects.csv",
           "experiment_novelty_summary.csv","experiment_srm.csv","experiment_balance.csv","experiment_fee_compliance.csv"]
    missing=[n for n in names if not (output/n).exists()]
    if missing:
        return None
    return {n:pd.read_csv(output/n) for n in names}

def signature(paths):
    return tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) if p.is_file() else (str(p),None,None) for p in paths)

def select_scope(frame, filters):
    mask = pd.Series(True,index=frame.index)
    for col, values in filters.items():
        mask &= frame[col].isin(values)
    return frame.loc[mask].copy()

def metrics(orders, costs):
    n=len(orders)
    active=orders["customer_id"].value_counts()
    gm=orders["gmv"].sum()
    fixed=costs["fixed_cost"].sum()
    contribution=orders["variable_cm"].sum()-fixed
    night_buyers=orders.loc[orders["hour_band"].eq("Night"),"customer_id"].value_counts()
    return {
        "orders":n,"gmv":gm,"net_gmv":orders["net_gmv"].sum(),
        "refund_amount":orders["refund_amount"].sum(),"net_revenue":orders["net_revenue"].sum(),
        "rider_cost":orders["rider_cost_per_order"].sum(),"packaging_cost":orders["packaging_cost"].sum(),
        "variable_cm":orders["variable_cm"].sum(),"fixed_cost":fixed,"contribution":contribution,
        "aov":safe_ratio(gm,n),"margin_per_order":safe_ratio(contribution,n),
        "on_time_pct":safe_ratio(orders["is_on_time"].sum(),n,100),
        "refund_rate_pct":safe_ratio(orders["refund_amount"].sum(),gm,100),
        "buyers":len(active),"repeat_buyers":int(active.ge(2).sum()),
        "repeat_rate_pct":safe_ratio(active.ge(2).sum(),len(active),100),
        "night_repeat_pct":safe_ratio(night_buyers.ge(2).sum(),len(night_buyers),100),
        "night_share_pct":safe_ratio(orders["hour_band"].eq("Night").sum(),n,100)
    }

def grouped_metrics(orders,costs,keys):
    """Aggregate the order and cost facts separately before outer joining."""
    g=orders.groupby(keys,observed=True,dropna=False).agg(
        orders=("order_id","size"),gmv=("gmv","sum"),net_gmv=("net_gmv","sum"),
        refund_amount=("refund_amount","sum"),net_revenue=("net_revenue","sum"),
        rider_cost=("rider_cost_per_order","sum"),packaging_cost=("packaging_cost","sum"),
        variable_cm=("variable_cm","sum"),on_time_orders=("is_on_time","sum")
    ).reset_index()
    c=costs.groupby(keys,observed=True,dropna=False)["fixed_cost"].sum().reset_index()
    g=g.merge(c,on=keys,how="outer")
    amounts=["orders","gmv","net_gmv","refund_amount","net_revenue","rider_cost","packaging_cost",
             "variable_cm","on_time_orders","fixed_cost"]
    g[amounts]=g[amounts].fillna(0)
    g["orders"]=g["orders"].astype(int)
    g["contribution"]=g["variable_cm"]-g["fixed_cost"]
    divisor=g["orders"].replace(0,np.nan)
    g["aov"]=g["gmv"]/divisor
    g["margin_per_order"]=g["contribution"]/divisor
    g["on_time_pct"]=100*g["on_time_orders"]/divisor
    g["refund_rate_pct"]=100*g["refund_amount"]/g["gmv"].replace(0,np.nan)
    buyers=orders.groupby(keys+["customer_id"],observed=True,dropna=False).size().rename("customer_orders").reset_index()
    r=buyers.groupby(keys,observed=True,dropna=False).agg(
        buyers=("customer_id","size"),repeat_buyers=("customer_orders",lambda x:x.ge(2).sum())
    ).reset_index()
    g=g.merge(r,on=keys,how="left")
    g[["buyers","repeat_buyers"]]=g[["buyers","repeat_buyers"]].fillna(0).astype(int)
    g["repeat_rate_pct"]=100*g["repeat_buyers"]/g["buyers"].replace(0,np.nan)
    return g

def chart(fig,height=330):
    fig.update_layout(
        height=height,margin=dict(l=8,r=8,t=16,b=12),
        font=dict(family="Arial",size=12),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        legend_title_text="",legend=dict(orientation="h",yanchor="bottom",y=1.02,xanchor="left",x=0),
        hoverlabel=dict(namelength=-1)
    )
    fig.update_xaxes(showgrid=False,title=None)
    fig.update_yaxes(gridcolor="rgba(125,140,160,.17)",zerolinecolor="rgba(125,140,160,.4)")
    st.plotly_chart(fig,use_container_width=True,config={"displaylogo":False,"responsive":True})

def show_table(frame):
    st.dataframe(frame,use_container_width=True,hide_index=True)

def bars(frame,x,y,color=None,labels=None,**kwargs):
    fig=px.bar(frame,x=x,y=y,color=color,barmode="group",color_discrete_map=PALETTE,
               color_discrete_sequence=[DAY_COLOR,NIGHT_COLOR,FREE_COLOR,CONTROL_COLOR],
               labels=labels or {},**kwargs)
    chart(fig)

def metric_card(col,label,value,help_text=None):
    col.metric(label,value,help=help_text)

def experiment_tab(report):
    st.subheader("Experiment readout")
    st.caption("Full post-launch randomized cohort from notebook 05. This section is intentionally independent of operational filters so assigned-user denominators and confidence intervals remain valid.")
    if report is None:
        st.info("Run notebook 05 to generate the experiment summary and statistical outputs.")
        return
    g=report["experiment_group_summary.csv"].set_index("experiment_group")
    e=report["experiment_effects.csv"].set_index("metric")
    w=report["experiment_weekly_effects.csv"].sort_values("week_number")
    novelty=report["experiment_novelty_summary.csv"]
    srm=report["experiment_srm.csv"]
    p=e.loc["Night orders per assigned user"]
    m=e.loc["Night fully loaded contribution per assigned user"]
    a,b,c,d=st.columns(4)
    a.metric("Assigned users",f"{int(g['assigned_users'].sum()):,}")
    b.metric("Night orders / user lift",f"{p['relative_lift_pct']:+.2f}%")
    c.metric("Night CM impact / user",money(m["difference"]))
    d.metric("SRM p-value",f"{srm['p_value'].iloc[0]:.4f}")
    l,r=st.columns(2)
    with l:
        st.markdown("**Weekly night orders per assigned user**")
        fig=go.Figure()
        fig.add_scatter(x=w["week_number"],y=w["control"],name="Control",mode="lines+markers",line_color=CONTROL_COLOR)
        fig.add_scatter(x=w["week_number"],y=w["free_delivery"],name="Free delivery",mode="lines+markers",line_color=FREE_COLOR)
        fig.update_yaxes(title="Orders / user / week")
        fig.update_xaxes(dtick=1)
        chart(fig)
    with r:
        st.markdown("**Weekly treatment effect with 95% confidence interval**")
        fig=go.Figure()
        fig.add_scatter(x=w["week_number"],y=w["difference"],mode="lines+markers",name="Effect",
                        line_color=FREE_COLOR,error_y=dict(type="data",symmetric=False,
                        array=w["ci_upper"]-w["difference"],arrayminus=w["difference"]-w["ci_lower"]))
        fig.add_hline(y=0,line_dash="dash",line_color=CONTROL_COLOR)
        fig.update_yaxes(title="Additional orders / user / week")
        fig.update_xaxes(dtick=1)
        chart(fig)
    st.markdown("**Group performance**")
    cols=["assigned_users","night_orders","night_conversion_pct","night_orders_per_user",
          "night_repeat_pct_among_night_buyers","night_aov_inr","night_full_cm_per_order","night_full_cm_per_user",
          "total_full_cm_per_user"]
    display=g[cols].T.rename(columns=GROUP_LABELS)
    display.index=["Assigned users","Night orders","Night conversion (%)","Night orders / assigned user",
                   "Night repeat (%) among night buyers","Night AOV (INR)","Night CM / order (INR)",
                   "Night CM / assigned user (INR)","All-hour CM / assigned user (INR)"]
    show_table(display.reset_index(names="Metric").round(4))
    st.markdown("**Statistical tests**")
    results=e.reset_index()[["metric","unit","control","free_delivery","difference","ci_lower","ci_upper",
                            "p_value","adjusted_p_value","significant_at_5pct"]].copy()
    # Scientific notation retains information for very small probabilities.
    for col in ["p_value","adjusted_p_value"]:
        results[col]=results[col].map(lambda x:f"{x:.3g}")
    show_table(results.round(4))
    st.caption("Primary test: night orders per assigned user. Secondary and weekly p-values are adjusted within their respective test families; confidence intervals are pointwise.")
    st.markdown("**Novelty: weeks 1–2 vs weeks 7–8**")
    n=novelty[["metric","difference","ci_lower","ci_upper","adjusted_p_value"]].copy()
    n["adjusted_p_value"]=n["adjusted_p_value"].map(lambda x:f"{x:.3g}")
    show_table(n.round(5))
    with st.expander("Randomisation and treatment compliance"):
        show_table(report["experiment_balance.csv"].round(4))
        show_table(report["experiment_fee_compliance.csv"].round(4))
    st.download_button("Download experiment effects",report["experiment_effects.csv"].to_csv(index=False),
                       "experiment_effects.csv","text/csv",key="download_experiment")

# Ask the Data: deterministic, auditable intent routing, without an external API.
# Answers contain aggregates only; no user-entered code or SQL is executed.
METRIC_RULES = [
    ("net_gmv", r"\bnet gmv\b", "Net GMV", "money", "Gross GMV minus refunds"),
    ("gmv", r"\b(?:gross gmv|gmv|gross merchandise value)\b", "Gross GMV", "money", "Sum of gross GMV"),
    ("aov", r"\b(?:aov|average order value|avg order value|average basket)\b", "Average order value", "money", "Gross GMV / delivered orders"),
    ("margin_per_order", r"\b(?:margin|profit|profitable|profitability|loss|contribution)\b", "Contribution per order", "money", "(Net revenue − rider − packaging − scheduled night costs) / delivered orders"),
    ("contribution", r"\b(?:total contribution|total margin|total profit|total loss|cash burn)\b", "Total contribution", "money", "Net revenue − rider − packaging − scheduled night costs"),
    ("fixed_cost", r"\b(?:store costs?|fixed costs?|operating costs?)\b", "Scheduled night cost", "money", "Sum of scheduled store-night costs, including zero-order nights"),
    ("on_time_pct", r"\b(?:on[ -]time|delivery performance|sla)\b", "On-time delivery", "pct", "Orders delivered within promised minutes / delivered orders"),
    ("refund_rate_pct", r"\b(?:refund rate|refunded gmv|refunds?)\b", "Refunded GMV rate", "pct", "Refund amount / gross GMV"),
    ("repeat_rate_pct", r"\b(?:repeat|retention)\b", "Repeat buyer rate", "pct", "Buyers with at least two orders / buyers with at least one in this scope"),
    ("night_share_pct", r"\b(?:night share|share of (?:night )?orders|percentage of orders|percent of orders|night order share|night orders share|night orders percentage)\b", "Night share", "pct", "Night orders / all delivered orders within the scope"),
    ("buyers", r"\b(?:unique (?:customers|buyers)|number of (?:customers|buyers)|how many (?:customers|buyers))\b", "Unique buyers", "count", "Distinct customers with a delivered order"),
    ("orders", r"\b(?:orders|order count|order volume|demand|volume)\b", "Delivered orders", "count", "Count of unique delivered order IDs"),
]

CHAT_EXAMPLES = [
    "How many delivered orders since launch?",
    "Compare night and day margin per order",
    "Which city has the lowest night margin?",
    "Rank net GMV by city",
    "What is the night repeat rate?",
    "What is the on-time rate in Mumbai?",
    "Did free delivery increase night orders?",
    "Did the experiment show a novelty effect?",
    "Do night users order more during the day?",
    "What is the four-week demand forecast?",
    "What is the break-even demand?",
]

def chat_fmt(value, kind):
    if pd.isna(value):
        return "N/A (no denominator)"
    if kind == "money":
        return money(value)
    if kind == "pct":
        return pct(value)
    return f"{int(value):,}"

def chat_output(name, answer, source, details="", table=None):
    return dict(title=name, answer=answer, source=source, details=details, table=table)

@st.cache_data
def load_bonus_chat(base, signatures):
    names = ["bonus_daytime_effects.csv", "bonus_daytime_adjusted.csv",
             "bonus_weekly_night_forecast.csv", "bonus_forecast_break_even.csv",
             "bonus_forecast_model_comparison.csv"]
    return {n:pd.read_csv(Path(base)/"outputs"/n) for n in names if (Path(base)/"outputs"/n).is_file()}

def global_chat(q, experiment, bonus, base):
    """Return precomputed, validated full-cohort analyses, or None."""
    source = "Notebook 05 · Full randomized cohort, all four cities, since launch. Sidebar filters do not change inference."
    exp_words = re.search(r"\b(?:experiment|free[ -]delivery|waiver|treatment|control|assigned user|randomi[sz]ation|novelty|habit)\b", q)
    comparison = re.search(r"\b(?:effect|impact|lift|increase|conversion|significan\w*|novelty|habit|compare|versus|vs|randomi[sz]ation|assigned user|experiment|worked|work)\b",q)
    cohort = re.search(r"\b(?:night (?:users|buyers|customers)|daytime behaviour|daytime behavior|daytime spillover)\b", q)
    if re.search(r"\b(?:forecast|predict\w*|break[ -]even)\b", q):
        need = "bonus_forecast_break_even.csv" if re.search(r"break[ -]even",q) else "bonus_weekly_night_forecast.csv"
        if need not in bonus:
            return chat_output("Forecast unavailable","Run notebook 06 to generate the required forecast CSV.","Notebook 06")
        f=bonus[need]
        date_range=f"{f.start_date.iloc[0]} to {f.end_date.iloc[-1]}"
        if need.endswith("break_even.csv"):
            return chat_output("Break-even demand",f"The model forecasts **{f.forecast_night_orders.sum():,}** orders over four weeks. Estimated break-even volume is **{int(f.minimum_aggregate_orders_per_week.iloc[0]):,} orders/week**, versus {int(f.forecast_night_orders.iloc[0]):,} forecast orders in week 1. Total scenario contribution: **{money(f.forecast_contribution_inr.sum())}**.",
                f"Notebook 06 · {date_range}, all cities (fixed scope).","Assumes unchanged operating footprint, cost and average variable margin; not a guarantee.",f[["forecast_week","forecast_night_orders","minimum_aggregate_orders_per_week","orders_gap_to_break_even","forecast_contribution_inr"]].round(2))
        model=bonus.get("bonus_forecast_model_comparison.csv")
        method=f" Selected model: {model.iloc[0]['model']}; historical MAE {model.iloc[0]['MAE']:.2f} orders/night." if model is not None else ""
        return chat_output("Four-week night demand forecast",f"Approximately **{int(f.forecast_night_orders.sum()):,} delivered night orders** are forecast for {date_range}.{method}",
            "Notebook 06 · All cities, forecast after the dataset ends (not after today's date).","Only eight observed weeks; rolling validation windows overlap. Forecast is conditional on similar operating conditions.",f.round(2))
    if cohort and re.search(r"\b(?:day|daytime|spillover)\b",q) and not exp_words:
        f=bonus.get("bonus_daytime_effects.csv")
        if f is None:
            return chat_output("Daytime behaviour unavailable","Run notebook 06 first.","Notebook 06")
        r=f.loc[f.metric.eq("Post-launch day orders per user")].iloc[0]
        return chat_output("Daytime behaviour of night buyers",f"Night buyers averaged **{r.night_buyers:.3f}** daytime orders per user; non-night buyers averaged **{r.non_night_buyers:.3f}**. Difference: {r.difference:+.4f} (95% CI {r.ci_lower:.4f} to {r.ci_upper:.4f}; p = {r.p_value:.3f}).",
            "Notebook 06 · All assigned users, retrospective cohorts, all cities.","No statistically significant difference. These cohorts are selected after launch, so this does not establish causality.",f.round(4))
    if exp_words and comparison:
        if experiment is None:
            return chat_output("Experiment unavailable","Run notebook 05 to generate the experiment results.","Notebook 05")
        e=experiment["experiment_effects.csv"].set_index("metric")
        if re.search(r"\b(?:novelty|habit)\b",q):
            w=experiment["experiment_weekly_effects.csv"].sort_values("week_number")
            n=experiment["experiment_novelty_summary.csv"].iloc[-1]
            return chat_output("Novelty effect",f"Night-order lift declined from **{w.relative_lift_pct.iloc[0]:+.2f}%** in week 1 to **{w.relative_lift_pct.iloc[-1]:+.2f}%** in week 8. Late-minus-early effect: {n.difference:+.4f} orders/user/week (95% CI {n.ci_lower:.4f} to {n.ci_upper:.4f}; adjusted p = {n.adjusted_p_value:.3g}).",source,"The decline is consistent with novelty wearing off; it does not prove durable habit formation.",w[["week_number","control","free_delivery","relative_lift_pct","adjusted_p_value"]].round({"control":5,"free_delivery":5,"relative_lift_pct":2}).assign(adjusted_p_value=lambda x:x.adjusted_p_value.map(lambda p:f"{p:.3g}")))
        if re.search(r"\brandomi[sz]ation\b",q):
            sr=experiment["experiment_srm.csv"].iloc[0]
            g=experiment["experiment_group_summary.csv"]
            return chat_output("Randomisation check", f"**{int(g.assigned_users.sum()):,} assigned users**. Sample-ratio mismatch p = {sr.p_value:.4f}; no significant mismatch detected.",source,"A non-significant balance test is not proof of perfect randomisation.",experiment["experiment_balance.csv"].round(4))
        key="Night orders per assigned user"
        if re.search(r"\b(?:margin|contribution|profit)\b",q):
            key="Night fully loaded contribution per order" if re.search(r"per order|/order",q) else "Night fully loaded contribution per assigned user"
            if re.search(r"all hours|all.hour|all orders|overall",q):
                key="All-order fully loaded contribution per assigned user"
        elif "conversion" in q: key="Night conversion"
        elif re.search(r"\b(?:aov|average order value)\b",q):
            key="All-order AOV" if re.search(r"all orders|overall|all.hour",q) else "Night AOV"
        elif re.search(r"\b(?:day orders|daytime|spillover)\b",q): key="Day orders per assigned user"
        elif re.search(r"\b(?:all orders|overall|all.hour)\b",q): key="All orders per assigned user"
        r=e.loc[key]
        lift=f" Relative lift: **{r.relative_lift_pct:+.2f}%**." if pd.notna(r.relative_lift_pct) else ""
        return chat_output(key,f"Control: **{r.control:,.4f}**; free delivery: **{r.free_delivery:,.4f}** ({r.unit}). Difference: {r.difference:+.4f}; 95% CI {r.ci_lower:.4f} to {r.ci_upper:.4f}.{lift}",
            source,f"p = {r.p_value:.3g}; adjusted p = {r.adjusted_p_value:.3g}. {'Significant' if r.adjusted_p_value < .05 else 'Not significant'} at 5% using the reported test family. Assigned-user metrics include zero-order users; margin uses the shared fixed-cost allocation.")
    if re.search(r"\b(?:duplicate|duplicates|utc)\b",q):
        path=Path(base)/"outputs"/"business_answer_table.csv"
        if not path.is_file():
            return chat_output("Raw data audit unavailable","Run notebook 04 to generate the answer table.","Notebook 04")
        t=pd.read_csv(path)
        ids=["Q10","Q11"] if "utc" in q and re.search(r"duplicate",q) else ["Q11"] if "utc" in q else ["Q10"]
        t=t[t.Question_ID.isin(ids)]
        return chat_output("Raw data audit","Results from the full 16-week raw-data cleaning audit.","Notebooks 02 and 04 · All raw rows; dashboard filters do not apply.","",t[["Question","Answer","SQL_Query"]])
    return None

def answer_question(question, orders, costs, filters, scope, experiment, bonus, base):
    q=" ".join(str(question).lower().replace("–","-").split())
    q=re.sub(r"\bbangalore\b","bengaluru",q)
    q=re.sub(r"\bgurgaon\b","gurugram",q)
    if not q or len(q)>300:
        return chat_output("Try a shorter question","Enter a supported business question (up to 300 characters).","Ask the Data")
    # Global readouts are fixed-scope. Reject requested city/week slices rather
    # than silently presenting full-cohort estimates as subgroup results.
    global_result=global_chat(q,experiment,bonus,base)
    city_names=sorted(orders.city.unique())
    mentioned_cities=[c for c in city_names if re.search(r"\b"+re.escape(c.lower())+r"\b",q)]
    week_match=re.search(r"\bweek\s*(\d+)\b",q)
    store_match=re.findall(r"\bs(?:ben|gur|hyd|mum)\d+\b",q)
    if global_result is not None:
        if (mentioned_cities or week_match or store_match or re.search(r"\bby (?:city|store|week)\b",q)):
            return chat_output("Subgroup inference unavailable","This validated analysis is available for the full cohort only. Use the Experiment tab for weekly results, or ask for a descriptive operational metric by city/store/week.","Ask the Data")
        return global_result
    # Operational questions work from selected filters, or an independent
    # full-project scope. Explicit constraints narrow selected filters.
    chosen={k:list(v) for k,v in filters.items()} if scope=="Current dashboard filters" else {
        "city":city_names,"store_id":list(orders.store_id.unique()),"hour_band":BANDS.copy(),
        "week_number":list(range(1,9)) if scope=="Since launch (all cities)" else list(range(-7,9)),
        "experiment_group":GROUPS.copy()}
    def narrow(key,values):
        chosen[key]=[v for v in chosen[key] if v in values]
    if re.search(r"\b(?:all 16 weeks|all time|after cleaning|full dataset)\b",q):
        narrow("week_number",range(-7,9))
        if scope=="Since launch (all cities)": chosen["week_number"]=list(range(-7,9))
    elif re.search(r"\b(?:before launch|pre.launch)\b",q):
        if scope!="Current dashboard filters": chosen["week_number"]=list(range(-7,1))
        else: narrow("week_number",range(-7,1))
    elif re.search(r"\b(?:since launch|post.launch|after launch)\b",q):
        narrow("week_number",range(1,9))
    if week_match:
        w=int(week_match.group(1))
        narrow("week_number",[1-w if re.search(r"\bpre[ -]?(?:launch )?week",q) else w])
    if mentioned_cities: narrow("city",mentioned_cities)
    if store_match: narrow("store_id",[s.upper() for s in store_match])
    if re.search(r"\bfree[ -]delivery\b",q) and not re.search(r"\bcontrol\b",q): narrow("experiment_group",["free_delivery"])
    if re.search(r"\bcontrol\b",q) and not re.search(r"\bfree[ -]delivery\b",q): narrow("experiment_group",["control"])
    # Known query patterns only. More specific metrics override generic words.
    matches=[r for r in METRIC_RULES if re.search(r[1],q)]
    keys={r[0] for r in matches}
    if "net_gmv" in keys or "refund_rate_pct" in keys or "aov" in keys: matches=[r for r in matches if r[0]!="gmv"]
    if "contribution" in keys: matches=[r for r in matches if r[0]!="margin_per_order"]
    if len(matches)>1: matches=[r for r in matches if r[0]!="orders"]
    if len(matches)!=1 or re.search(r"\b(?:customer id|customer_id|rider id|address|phone|email|category|product|sku|correlation|median|percentile|exact hour|hourly|tomorrow|yesterday|today|last month|next month|last week|last \d+ (?:days|weeks)|next week|month|monthly|\d{4}-\d{2}-\d{2})\b",q):
        return chat_output("Question not supported","Ask one supported aggregate metric at a time. Try the examples below or use the regular dashboard charts for other questions.","Ask the Data","No generated SQL or fabricated answer is used.")
    key,_,label,kind,formula=matches[0]
    night=bool(re.search(r"\b(?:night|midnight|nighttime)\b",q))
    day=bool(re.search(r"\b(?:day|daytime)\b",q))
    both=night and day
    if key=="night_share_pct":
        if len(chosen["hour_band"])!=2:
            return chat_output("Night share needs both hour bands","Select both Day and Night, or choose an all-city chat scope, to calculate the night share denominator.","Ask the Data")
    elif night and not day: narrow("hour_band",["Night"])
    elif day and not night: narrow("hour_band",["Day"])
    fo=select_scope(orders,chosen); fc=select_scope(costs,chosen)
    scope_label=("Operational scope: "+", ".join(chosen["city"])+
        f" | {', '.join(chosen['hour_band']) or 'no hour bands'} | weeks {', '.join(map(str,chosen['week_number'])) or 'none'}"
        f" | {len(chosen['store_id'])} stores | {', '.join(GROUP_LABELS[g] for g in chosen['experiment_group']) or 'no groups'}")
    source="Notebooks 02–03 · "+scope_label
    if not len(fo) and not len(fc):
        return chat_output("No matching data","The requested constraints have no matching records. Check the selected scope and filters.",source)
    if night and not day and key=="repeat_rate_pct": label="Night repeat rate"
    ranked=bool(re.search(r"\b(?:rank\w*|by city|which city|best city|worst city|highest city|lowest city)\b",q)) or len(mentioned_cities)>1
    by_store=bool(re.search(r"\b(?:by store|which store)\b",q))
    by_week=bool(re.search(r"\b(?:by week|weekly trend)\b",q))
    by_group=bool(re.search(r"\b(?:by (?:experiment )?group|free[ -]delivery.*control|control.*free[ -]delivery)\b",q))
    dims=(["city"] if ranked else [])+(["store_id"] if by_store else [])+(["week_number"] if by_week else [])+(["experiment_group"] if by_group else [])+(["hour_band"] if both and key!="night_share_pct" else [])
    if dims:
        if key=="night_share_pct":
            return chat_output("Use overall night share","Grouped night share is not supported in chat. Select a single city or week and ask for night share.","Ask the Data")
        table=grouped_metrics(fo,fc,dims)
        if key not in table: return chat_output("Unsupported grouping","Ask for the overall metric instead.","Ask the Data")
        asc=bool(re.search(r"\b(?:lowest|least|worst|most negative|smallest)\b",q))
        if re.search(r"\b(?:worst|highest)\b",q) and key=="refund_rate_pct": asc=False
        table=table.sort_values(key,ascending=asc,na_position="last")
        if table.empty or table[key].isna().all():
            return chat_output(label,"No defined value for this grouping.",source,formula)
        display=table[dims+[key]].copy()
        display[key]=display[key].map(lambda x:chat_fmt(x,kind))
        display=display.rename(columns={key:label,"city":"City","store_id":"Store","hour_band":"Hour band","week_number":"Week","experiment_group":"Group"})
        best=table.loc[table[key].notna()].iloc[0]
        best_name=" / ".join(str(best[d]) for d in dims)
        message=f"**{best_name}: {chat_fmt(best[key],kind)}** ({'lowest' if asc else 'highest'} in this comparison)." if ranked or by_store else f"Here is the {label.lower()} comparison."
        if ranked and key=="margin_per_order": message+=" Scheduled night costs are included."
        return chat_output(label,message,source,formula,display)
    value=metrics(fo,fc)[key]
    return chat_output(label,f"**{chat_fmt(value,kind)}**",source,formula+f". Delivered orders in this slice: {len(fo):,}.")
    
def ask_data_tab(orders,costs,filters,experiment,bonus):
    st.subheader("Ask the Data")
    st.caption("Ask a supported business question in natural language. Answers use validated aggregates and fixed query patterns, not a generative AI model. No API key required.")
    scope=st.radio("Operational question scope",["Since launch (all cities)","Current dashboard filters","All 16 weeks (all cities)"],horizontal=True,key="chat_scope")
    st.caption("Experiment and forecast answers use their original full-cohort scope. Explicit city, store, week and group constraints narrow operational queries.")
    prompt=st.selectbox("Example questions",["Choose a question…"]+CHAT_EXAMPLES,key="chat_example")
    if "zippto_chat" not in st.session_state: st.session_state.zippto_chat=[]
    a,b=st.columns([1,1])
    ask=a.button("Ask example",disabled=prompt== "Choose a question…",key="ask_example")
    clear=b.button("Clear conversation",key="clear_chat")
    if clear: st.session_state.zippto_chat=[]
    typed=st.chat_input("Ask about orders, margins, repeat rate, experiment or forecast",key="zippto_chat_input")
    query=typed if typed else prompt if ask else None
    if query:
        try:
            result=answer_question(query,orders,costs,filters,scope,experiment,bonus,BASE_DIR)
        except (KeyError,ValueError,IndexError,FileNotFoundError):
            result=chat_output("Data unavailable","A required validated output is missing or does not match the expected schema. Re-run the relevant notebook.","Ask the Data")
        st.session_state.zippto_chat=(st.session_state.zippto_chat+[(query,result)])[-15:]
    if not st.session_state.zippto_chat:
        st.info("Choose an example above or enter your own question below.")
    for question,result in st.session_state.zippto_chat:
        with st.chat_message("user"): st.write(question)
        with st.chat_message("assistant"):
            st.markdown("**"+result["title"]+"**")
            st.markdown(result["answer"])
            if result["table"] is not None: show_table(result["table"])
            if result["details"]: st.caption(result["details"])
            st.caption("Source: "+result["source"])


def main():
    st.set_page_config(page_title="Zippto | Night Owl Analytics",page_icon="🌙",layout="wide",
                       initial_sidebar_state="expanded")
    st.markdown("""
<style>
.block-container {padding-top:2rem; padding-bottom:2rem; max-width:1510px;}
[data-testid="stMetric"] {border:1px solid rgba(130,150,170,.23); border-radius:13px; padding:15px 17px;}
[data-testid="stMetricLabel"] p {font-size:0.82rem;}
[data-testid="stMetricValue"] {font-size:1.62rem;}
[data-testid="stSidebar"] {border-right:1px solid rgba(130,150,170,.18);}
h1 {letter-spacing:-1.4px; font-size:2.25rem;}
h2,h3 {letter-spacing:-.35px;}
</style>
""",unsafe_allow_html=True)
    st.title("Zippto · Night Owl Analytics")
    st.caption("Midnight delivery performance | Business intelligence dashboard")
    paths=[CLEANED/"orders_with_economics.csv",CLEANED/"experiment_assignment.csv",
           CLEANED/"stores.csv",OUTPUT/"store_night_calendar.csv"]
    try:
        orders,costs,stores=cached_load(str(BASE_DIR),signature(paths))
    except (FileNotFoundError,ValueError,KeyError) as exc:
        st.error(str(exc))
        st.stop()
    st.sidebar.header("Filters")
    period=st.sidebar.radio("Analysis period",["Since launch","Before launch","All 16 weeks"],index=0)
    weeks=sorted(orders["week_number"].unique())
    weeks=[w for w in weeks if period=="All 16 weeks" or (w>0 if period=="Since launch" else w<=0)]
    cities=sorted(stores["city"].unique())
    selected_cities=st.sidebar.multiselect("City",cities,default=cities,key="cities")
    store_options=sorted(stores.loc[stores["city"].isin(selected_cities),"store_id"].unique())
    # Keep city/store filters consistent and reset drill-down when city scope changes.
    selected_stores=st.sidebar.multiselect("Store drill-down",store_options,default=store_options,
                                          key="stores_"+"_".join(selected_cities))
    bands=st.sidebar.multiselect("Hour band",BANDS,default=BANDS)
    selected_weeks=st.sidebar.multiselect("Week",weeks,default=weeks,format_func=week_label,
                                         key="weeks_"+period)
    groups=st.sidebar.multiselect("Experiment group",GROUPS,default=GROUPS,format_func=lambda g:GROUP_LABELS[g])
    st.sidebar.divider()
    st.sidebar.caption("Night: 00:00–04:00 IST (04:00 excluded). Launch: 28 Sep 2026.")
    if period!="Since launch":
        st.sidebar.info("Pre-launch experiment groups are retrospective labels, not active treatment.")
    filters={"city":selected_cities,"store_id":selected_stores,"hour_band":bands,
             "week_number":selected_weeks,"experiment_group":groups}
    f=select_scope(orders,filters)
    fc=select_scope(costs,filters)
    k=metrics(f,fc)
    exp_paths=list(OUTPUT.glob("experiment_*.csv"))
    report=load_experiment(str(BASE_DIR),signature(sorted(exp_paths)))
    st.caption(f"{period} • {len(selected_cities)} cities • {len(selected_stores)} stores • {len(selected_weeks)} weeks • {len(groups)} groups")
    overview,finance,customers,experiment,ask_data=st.tabs(["Overview","Unit economics","Customers & delivery","Experiment","Ask the Data"])
    with overview:
        if not len(f):
            st.warning("No delivered orders match the filters. Scheduled fixed costs are retained where applicable.")
        r1=st.columns(4)
        metric_card(r1[0],"Delivered orders",f"{k['orders']:,}")
        metric_card(r1[1],"Gross GMV",compact_money(k["gmv"]),money(k["gmv"]))
        metric_card(r1[2],"Net GMV",compact_money(k["net_gmv"]),money(k["net_gmv"]))
        metric_card(r1[3],"Average order value",money(k["aov"]),"Gross GMV divided by delivered orders.")
        r2=st.columns(4)
        metric_card(r2[0],"Contribution / order",money(k["margin_per_order"]),"Includes scheduled night operating costs.")
        metric_card(r2[1],"On-time delivery",pct(k["on_time_pct"]))
        metric_card(r2[2],"Repeat buyer rate",pct(k["repeat_rate_pct"]),"Share of buyers with 2+ orders in the selected scope.")
        metric_card(r2[3],"Night share",pct(k["night_share_pct"]))
        left,right=st.columns(2)
        weekly=grouped_metrics(f,fc,["week_number","hour_band"]).sort_values("week_number")
        with left:
            st.subheader("Weekly demand")
            if not weekly.empty:
                fig=px.line(weekly,x="week_number",y="orders",color="hour_band",markers=True,
                            color_discrete_map=PALETTE,labels={"orders":"Delivered orders"})
                fig.update_xaxes(dtick=1)
                chart(fig)
            else: st.info("No data for this selection.")
        with right:
            st.subheader("Orders by city")
            city_band=grouped_metrics(f,fc,["city","hour_band"])
            if not city_band.empty:
                bars(city_band,"city","orders","hour_band",{"orders":"Delivered orders"})
            else: st.info("No data for this selection.")
        left,right=st.columns(2)
        with left:
            st.subheader("City net GMV")
            city=grouped_metrics(f,fc,["city"]).sort_values("net_gmv",ascending=False)
            if not city.empty: bars(city,"city","net_gmv",labels={"net_gmv":"Net GMV (INR)"})
        with right:
            st.subheader("Hourly demand (IST)")
            hourly=f.groupby(["order_hour","hour_band"]).size().rename("orders").reset_index()
            if not hourly.empty: bars(hourly,"order_hour","orders","hour_band",{"orders":"Delivered orders"})
        st.subheader("City & store drill-down")
        drill=grouped_metrics(f,fc,["city","store_id"]).sort_values(["city","contribution"],ascending=[True,False])
        cols=["city","store_id","orders","net_gmv","aov","fixed_cost","contribution","margin_per_order","repeat_rate_pct","on_time_pct"]
        show_table(drill[cols].round(2))
        st.download_button("Download filtered store summary",drill[cols].to_csv(index=False),
                           "zippto_filtered_store_summary.csv","text/csv",key="store_export")
    with finance:
        st.subheader("Contribution margin")
        st.caption("Fixed operating costs include every scheduled store-night in the selected city, store and week. Group-filtered cost is allocated by overall assigned-user share, as in notebook 05. No additional night cost is charged to daytime or pre-launch orders.")
        a,b,c,d=st.columns(4)
        metric_card(a,"Net revenue",compact_money(k["net_revenue"]),money(k["net_revenue"]))
        metric_card(b,"Variable contribution",compact_money(k["variable_cm"]),money(k["variable_cm"]))
        metric_card(c,"Scheduled night cost",compact_money(k["fixed_cost"]),money(k["fixed_cost"]))
        metric_card(d,"Total contribution",compact_money(k["contribution"]),money(k["contribution"]))
        l,r=st.columns(2)
        with l:
            st.markdown("**Contribution waterfall (INR)**")
            fig=go.Figure(go.Waterfall(
                x=["Net revenue","Rider","Packaging","Night store","Contribution"],
                measure=["relative","relative","relative","relative","total"],
                y=[k["net_revenue"],-k["rider_cost"],-k["packaging_cost"],-k["fixed_cost"],0],
                increasing={"marker":{"color":DAY_COLOR}},decreasing={"marker":{"color":"#DC655B"}},
                totals={"marker":{"color":NIGHT_COLOR}},connector={"line":{"color":"#A2ACBB"}}
            ))
            chart(fig)
        with r:
            st.markdown("**Contribution per order by city**")
            cb=grouped_metrics(f,fc,["city","hour_band"])
            if not cb.empty: bars(cb,"city","margin_per_order","hour_band",{"margin_per_order":"INR / order"})
        st.markdown("**Weekly contribution per order**")
        weekly=grouped_metrics(f,fc,["week_number","hour_band"]).sort_values("week_number")
        if not weekly.empty:
            fig=px.line(weekly,x="week_number",y="margin_per_order",color="hour_band",markers=True,
                        color_discrete_map=PALETTE,labels={"margin_per_order":"INR / order"})
            fig.add_hline(y=0,line_dash="dash",line_color=CONTROL_COLOR)
            fig.update_xaxes(dtick=1)
            chart(fig)
        st.markdown("**Financial breakdown by hour band**")
        breakdown=grouped_metrics(f,fc,["hour_band"])
        cols=["hour_band","orders","gmv","net_gmv","net_revenue","rider_cost","packaging_cost","fixed_cost","contribution","margin_per_order"]
        show_table(breakdown[cols].round(2))
        st.download_button("Download financial breakdown",breakdown[cols].to_csv(index=False),
                           "zippto_filtered_financial_summary.csv","text/csv",key="financial_export")
        st.caption("Net revenue uses the supplied cost sheet; refunds are reflected in net GMV and refund rate, not subtracted again from the main margin formula.")
    with customers:
        st.subheader("Customer behaviour & delivery performance")
        a,b,c,d=st.columns(4)
        metric_card(a,"Unique buyers",f"{k['buyers']:,}")
        metric_card(b,"Repeat buyers (2+)",f"{k['repeat_buyers']:,}")
        metric_card(c,"Night repeat rate",pct(k["night_repeat_pct"]),"Among customers with >=1 selected night order, percentage with >=2 selected night orders.")
        metric_card(d,"Refunded GMV rate",pct(k["refund_rate_pct"]))
        l,r=st.columns(2)
        cb=grouped_metrics(f,fc,["city","hour_band"])
        with l:
            st.markdown("**On-time delivery by city**")
            if not cb.empty: bars(cb,"city","on_time_pct","hour_band",{"on_time_pct":"On-time delivery (%)"})
        with r:
            st.markdown("**Refunded GMV by city**")
            if not cb.empty: bars(cb,"city","refund_rate_pct","hour_band",{"refund_rate_pct":"Refunded GMV (%)"})
        l,r=st.columns(2)
        with l:
            st.markdown("**Repeat purchase rate by city and hour band**")
            if not cb.empty: bars(cb,"city","repeat_rate_pct","hour_band",{"repeat_rate_pct":"Repeat buyers (%)"})
        with r:
            st.markdown("**Average order value by city**")
            if not cb.empty: bars(cb,"city","aov","hour_band",{"aov":"Gross GMV / order (INR)"})
        st.caption("Repeat rate is calculated at the selected aggregation: a customer must have at least two delivered orders within that specific filtered city, hour band and period. Rates across cities must not be averaged.")
        st.markdown("**Delivery and customer metrics**")
        show_table(cb[["city","hour_band","orders","buyers","repeat_buyers","repeat_rate_pct","on_time_pct","refund_rate_pct","aov"]].round(2))
    with experiment:
        experiment_tab(report)
    with ask_data:
        bonus=load_bonus_chat(str(BASE_DIR),signature(sorted(OUTPUT.glob("bonus_*.csv"))))
        ask_data_tab(orders,costs,filters,report,bonus)
    st.divider()
    st.caption("Zippto Night Owl Analysis · Vedant Anilrao Wadhonkar · M5 Dashboard + Bonus Chat")

if __name__=="__main__":
    main()
