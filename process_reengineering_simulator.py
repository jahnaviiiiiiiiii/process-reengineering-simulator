import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

st.set_page_config(page_title="Process Reengineering Simulator", layout="wide")

st.title("Process Reengineering Simulator")
st.markdown(
    "Upload an Excel dataset and a flowchart image. The app will wait until a valid Excel file is uploaded before running the simulation."
)

# Sidebar uploads
st.sidebar.header("Upload files")
excel_file = st.sidebar.file_uploader("Upload Excel dataset (.xlsx)", type=["xlsx"])
flowchart_file = st.sidebar.file_uploader(
    "Upload process flowchart image (.png, .jpg, .jpeg)", type=["png", "jpg", "jpeg"]
)

# --- Immediately require Excel upload and stop until provided ---
if excel_file is None:
    st.info("Please upload an Excel file (.xlsx) in the sidebar to proceed.")
    st.stop()  # Halts execution until an Excel file is uploaded

# At this point excel_file is not None. Try reading it safely.
df = None
try:
    df = pd.read_excel(excel_file, sheet_name=0)
except Exception as e:
    st.error(f"Failed to read Excel file: {e}")
    st.stop()

# Validate df
if not isinstance(df, pd.DataFrame) or df.empty:
    st.error("Uploaded Excel file did not yield a valid non-empty table. Please check the file/sheet.")
    st.stop()

# Load flowchart image (optional)
flowchart_img = None
if flowchart_file is not None:
    try:
        flowchart_img = Image.open(flowchart_file)
    except Exception as e:
        st.warning(f"Flowchart image could not be loaded: {e}")
        flowchart_img = None

# Debug info (file names)
st.sidebar.markdown("**Loaded files**")
st.sidebar.write("Excel:", getattr(excel_file, "name", "unknown"))
st.sidebar.write("Flowchart:", getattr(flowchart_file, "name", "not provided"))

# Main layout
col_left, col_right = st.columns([2, 1])

with col_right:
    if flowchart_img is not None:
        st.image(flowchart_img, caption="Process flowchart", use_column_width=True)
    else:
        st.info("No flowchart uploaded (optional).")

with col_left:
    # Safe to use df now
    st.subheader("Dataset summary")
    st.write("Rows:", len(df))
    st.write("Columns:", list(df.columns))

    # Compute baseline FTP if column exists
    if "Is_First_Time_Pass" in df.columns:
        baseline_ftp = (df["Is_First_Time_Pass"].astype(str).str.upper() == "Y").mean()
        st.metric("Baseline FTP (First Time Pass)", f"{baseline_ftp:.2%}")
    else:
        baseline_ftp = 0.7
        st.info("Column 'Is_First_Time_Pass' not found; using default baseline FTP = 70%.")

    if "Rework_Reason" in df.columns:
        reasons = df["Rework_Reason"].replace("-", pd.NA).dropna()
        if not reasons.empty:
            st.write("Top Rework Reasons (sample):")
            st.dataframe(reasons.value_counts().head(10).rename_axis("Reason").reset_index(name="Count"))

    # Simulation controls
    st.subheader("Simulation controls")
    n_transactions = st.number_input("Number of transactions to simulate", min_value=10, max_value=200000, value=1000, step=10)
    base_time_minutes = st.number_input("Base processing time per transaction (minutes)", min_value=1, max_value=10000, value=60)
    automation_rate = st.slider("Automation rate (%)", min_value=0, max_value=100, value=20)
    ocr_accuracy = st.slider("OCR accuracy (%)", min_value=50, max_value=100, value=85)
    qa_efficiency = st.slider("QA efficiency improvement (%)", min_value=0, max_value=100, value=10)
    cost_per_minute = st.number_input("Labor cost per minute", min_value=0.0, value=0.5, format="%.2f")
    avg_rework_minutes = st.number_input("Average rework time per failing transaction (minutes)", min_value=1, max_value=1000, value=30)

    st.markdown("---")

    # Simulation logic (heuristics)
    baseline_rework_rate = 1 - baseline_ftp

    automation_impact_on_ftp = (automation_rate / 100.0) * 0.25
    qa_impact_on_ftp = (qa_efficiency / 100.0) * 0.20
    ocr_impact_on_ftp = ((ocr_accuracy - 70) / 30.0) * 0.15
    total_ftp_gain = np.clip(automation_impact_on_ftp + qa_impact_on_ftp + ocr_impact_on_ftp, 0, 0.45)

    new_ftp = np.clip(baseline_ftp + total_ftp_gain, 0, 0.99)
    new_rework_rate = 1 - new_ftp

    cycle_time_multiplier = 1 - (automation_rate / 100.0) * 0.45
    avg_cycle_time_baseline = float(base_time_minutes)
    avg_cycle_time_new = avg_cycle_time_baseline * cycle_time_multiplier + new_rework_rate * float(avg_rework_minutes)

    total_time_baseline = n_transactions * avg_cycle_time_baseline
    total_time_new = n_transactions * avg_cycle_time_new
    labor_cost_baseline = total_time_baseline * cost_per_minute
    labor_cost_new = total_time_new * cost_per_minute
    cost_savings = labor_cost_baseline - labor_cost_new

    expected_reworks_baseline = int(n_transactions * baseline_rework_rate)
    expected_reworks_new = int(n_transactions * new_rework_rate)

    # Results display
    st.subheader("Simulation results (Before vs After)")
    rcol1, rcol2, rcol3 = st.columns(3)
    rcol1.metric("FTP (Before)", f"{baseline_ftp:.2%}")
    rcol1.metric("FTP (After)", f"{new_ftp:.2%}", delta=f"{(new_ftp - baseline_ftp):.2%}")

    rcol2.metric("Avg cycle time (Before)", f"{avg_cycle_time_baseline:.1f} min")
    rcol2.metric("Avg cycle time (After)", f"{avg_cycle_time_new:.1f} min", delta=f"{(avg_cycle_time_new - avg_cycle_time_baseline):.1f} min")

    rcol3.metric("Labor cost (Before)", f"{labor_cost_baseline:,.2f}")
    rcol3.metric("Labor cost (After)", f"{labor_cost_new:,.2f}", delta=f"{cost_savings:,.2f}")

    st.write("Expected rework count (Before → After):", expected_reworks_baseline, "→", expected_reworks_new)

    # Charts
    st.subheader("Charts")
    fig1, ax1 = plt.subplots()
    ax1.bar(["Before", "After"], [baseline_ftp, new_ftp])
    ax1.set_ylim(0, 1)
    ax1.set_ylabel("FTP rate")
    ax1.set_title("First Time Pass: Before vs After")
    st.pyplot(fig1)

    fig2, ax2 = plt.subplots()
    ax2.bar(["Before", "After"], [avg_cycle_time_baseline, avg_cycle_time_new])
    ax2.set_ylabel("Avg cycle time (minutes)")
    ax2.set_title("Cycle time comparison")
    st.pyplot(fig2)

    if "Rework_Reason" in df.columns:
        reasons = df["Rework_Reason"].replace("-", pd.NA).dropna()
        if not reasons.empty:
            rcounts = reasons.value_counts().head(8)
            fig3, ax3 = plt.subplots()
            ax3.pie(rcounts.values, labels=rcounts.index, autopct="%1.1f%%")
            ax3.set_title("Top Rework Reasons")
            st.pyplot(fig3)

    # Transaction-level preview (stochastic)
    st.subheader("Transaction-level preview (sample)")
    preview_n = min(1000, n_transactions)
    rng = np.random.default_rng(seed=42)
    simulated_pass = rng.random(preview_n) < new_ftp
    sim_df = pd.DataFrame({"Transaction": np.arange(preview_n) + 1, "Passed_First_Time": simulated_pass})
    st.dataframe(sim_df.head(50))

    # Download summary
    st.subheader("Download summary")
    summary = {
        "n_transactions": n_transactions,
        "baseline_ftp": float(baseline_ftp),
        "new_ftp": float(new_ftp),
        "avg_cycle_time_before": float(avg_cycle_time_baseline),
        "avg_cycle_time_after": float(avg_cycle_time_new),
        "labor_cost_before": float(labor_cost_baseline),
        "labor_cost_after": float(labor_cost_new),
        "expected_reworks_before": expected_reworks_baseline,
        "expected_reworks_after": expected_reworks_new,
    }
    summary_df = pd.DataFrame([summary])
    csv = summary_df.to_csv(index=False).encode("utf-8")
    st.download_button("Download summary CSV", csv, "simulation_summary.csv", "text/csv")

st.success("Ready.")
