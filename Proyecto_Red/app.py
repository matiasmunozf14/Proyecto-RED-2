import base64
import io
import os
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import psycopg2
from flask import Flask, render_template, request
from psycopg2.extras import Json


BASE_DIR = Path(__file__).resolve().parent
STEADY_DIR = BASE_DIR / "Datos_ciclo" / "Estacionario"
TRANSIENT_DIR = BASE_DIR / "Datos_ciclo" / "Transitorio"
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "proyecto_red"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

app = Flask(__name__)


def list_excel_files(directory: Path) -> list[str]:
    if not directory.exists():
        return []
    return sorted(file.name for file in directory.glob("*.xlsx"))


def load_series(file_path: Path, column: str) -> np.ndarray:
    df = pd.read_excel(file_path)
    return df[column].to_numpy()


def create_plot(x, y, title, xlabel, ylabel, label=None) -> str:
    fig, ax = plt.subplots(figsize=(12, 5))
    if isinstance(y, list):
        for item in y:
            ax.plot(x, item["values"], label=item["label"])
        ax.legend()
    else:
        ax.plot(x, y, label=label)
        if label:
            ax.legend()

    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True)
    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)
    return base64.b64encode(buffer.read()).decode("utf-8")


def get_db_connection():
    return psycopg2.connect(**DB_CONFIG)


def init_db(max_attempts: int = 10, wait_seconds: int = 2) -> None:
    last_error = None

    for attempt in range(max_attempts):
        try:
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS simulation_runs (
                            id SERIAL PRIMARY KEY,
                            selected_devices JSONB NOT NULL,
                            transient_map JSONB NOT NULL,
                            timings JSONB NOT NULL,
                            mode INTEGER NOT NULL,
                            simulation_time DOUBLE PRECISION NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                conn.commit()
            return
        except psycopg2.OperationalError as exc:
            last_error = exc
            if attempt < max_attempts - 1:
                time.sleep(wait_seconds)
            else:
                raise RuntimeError("Database initialization failed.") from last_error


def save_simulation(selected_devices, transient_map, timings, mode, simulation_time) -> int:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO simulation_runs (
                    selected_devices,
                    transient_map,
                    timings,
                    mode,
                    simulation_time
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    Json(selected_devices),
                    Json(transient_map),
                    Json(timings),
                    mode,
                    simulation_time,
                ),
            )
            simulation_id = cur.fetchone()[0]
        conn.commit()
    return simulation_id


def get_recent_simulations(limit: int = 5) -> list[dict]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, selected_devices, mode, simulation_time, created_at
                FROM simulation_runs
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

    return [
        {
            "id": row[0],
            "selected_devices": row[1],
            "mode": row[2],
            "simulation_time": row[3],
            "created_at": row[4],
        }
        for row in rows
    ]


def simulate(selected_devices, transient_map, timings, mode, simulation_time):
    reference_file = list_excel_files(STEADY_DIR)[0]
    reference_path = STEADY_DIR / reference_file
    df_ref = pd.read_excel(reference_path)

    time = df_ref["Tiempo (s)"].to_numpy()
    voltage = df_ref["Voltaje (V)"].to_numpy()

    time = time - time[0]
    dt = time[1] - time[0]
    samples = max(int(simulation_time / dt), 1)

    repeat_voltage = int(samples / len(voltage)) + 1
    voltage_sim = np.tile(voltage, repeat_voltage)[:samples]
    time_sim = np.arange(samples) * dt

    current_total = np.zeros(samples)
    current_plots = []

    for device_name in selected_devices:
        steady_path = STEADY_DIR / device_name
        transient_path = TRANSIENT_DIR / transient_map[device_name]

        current = load_series(steady_path, "Corriente (A)")
        current_trans = load_series(transient_path, "Corriente (A)")

        time_on = timings[device_name]["on"]
        time_off = timings[device_name]["off"]

        on_sample = max(int(time_on / dt), 0)
        off_sample = min(int(time_off / dt), samples)
        active_samples = off_sample - on_sample
        current_sim = np.zeros(samples)

        if active_samples > 0:
            if mode == 1:
                repeat_current = int(active_samples / len(current)) + 1
                current_sim[on_sample:off_sample] = np.tile(current, repeat_current)[:active_samples]
            elif mode == 2:
                transient_len = min(active_samples, len(current_trans))
                current_sim[on_sample:on_sample + transient_len] = current_trans[:transient_len]

                rest = active_samples - transient_len
                if rest > 0:
                    repeat_current = int(rest / len(current)) + 1
                    steady_tail = np.tile(current, repeat_current)[:rest]
                    current_sim[on_sample + transient_len:off_sample] = steady_tail
            elif mode == 3:
                transient_len = min(active_samples, len(current_trans))
                current_sim[on_sample:on_sample + transient_len] = current_trans[:transient_len]

        current_total += current_sim
        current_plots.append({"label": device_name, "values": current_sim})

    return {
        "voltage": create_plot(time_sim, voltage_sim, "Mains voltage", "Time [s]", "Voltage [V]"),
        "device_currents": create_plot(
            time_sim,
            current_plots,
            "Current per device",
            "Time [s]",
            "Current [A]",
        ),
        "total_current": create_plot(time_sim, current_total, "Total current", "Time [s]", "Current [A]"),
    }


@app.route("/", methods=["GET", "POST"])
def index():
    steady_files = list_excel_files(STEADY_DIR)
    transient_files = list_excel_files(TRANSIENT_DIR)
    error = None
    success = None
    plots = None

    if request.method == "POST":
        try:
            selected_devices = request.form.getlist("devices")
            simulation_time = float(request.form.get("simulation_time", "0"))
            mode = int(request.form.get("mode", "1"))

            if not selected_devices:
                raise ValueError("Select at least one steady-state file.")
            if simulation_time <= 0:
                raise ValueError("Simulation time must be greater than zero.")

            transient_map = {}
            timings = {}

            for device in selected_devices:
                transient_choice = request.form.get(f"transient__{device}")
                time_on = float(request.form.get(f"time_on__{device}", "0"))
                time_off = float(request.form.get(f"time_off__{device}", "0"))

                if not transient_choice:
                    raise ValueError(f"Select a transient file for {device}.")
                if time_off <= time_on:
                    raise ValueError(f"Turn-off time must be greater than turn-on time for {device}.")

                transient_map[device] = transient_choice
                timings[device] = {"on": time_on, "off": time_off}

            plots = simulate(selected_devices, transient_map, timings, mode, simulation_time)
            simulation_id = save_simulation(
                selected_devices,
                transient_map,
                timings,
                mode,
                simulation_time,
            )
            success = f"Simulation saved in PostgreSQL with ID {simulation_id}."
        except Exception as exc:
            error = str(exc)

    try:
        recent_simulations = get_recent_simulations()
    except Exception:
        recent_simulations = []

    return render_template(
        "index.html",
        steady_files=steady_files,
        transient_files=transient_files,
        plots=plots,
        error=error,
        success=success,
        recent_simulations=recent_simulations,
    )


init_db()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
