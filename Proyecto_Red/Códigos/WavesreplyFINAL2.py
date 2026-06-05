import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import os

folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Estacionario"
transient_folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Transitorio"
off_folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Apagado"

read_files = sorted(os.listdir(folder))
transient_files = sorted(os.listdir(transient_folder))
off_files = sorted(os.listdir(off_folder))


def select_file_from_list(file_list, message, allow_zero=False):
    if len(file_list) == 0 and not allow_zero:
        raise ValueError(f"No files found for: {message}")

    while True:
        print(f"\n{message}")
        if allow_zero:
            print("0 No OFF transient")

        for i, name in enumerate(file_list, start=1):
            print(i, name)

        try:
            n = int(input("Select file by number: "))
            if allow_zero and n == 0:
                return None
            if 1 <= n <= len(file_list):
                return n - 1
            else:
                if allow_zero:
                    print(f"Please enter 0 or a number between 1 and {len(file_list)}.")
                else:
                    print(f"Please enter a number between 1 and {len(file_list)}.")
        except ValueError:
            print("Please enter a valid integer.")


def build_off_profile(current_off):
    """
    Convierte el apagado real en un perfil normalizado que parte en 1
    y tiende hacia 0, conservando su forma relativa.
    """
    current_off = np.asarray(current_off, dtype=float)

    if len(current_off) < 2:
        return np.array([1.0, 0.0])

    # valor final estimado como promedio de las últimas muestras
    tail_len = min(20, len(current_off))
    end_val = np.mean(current_off[-tail_len:])

    start_val = current_off[0]
    denom = start_val - end_val

    if abs(denom) < 1e-12:
        profile = np.linspace(1.0, 0.0, len(current_off))
    else:
        profile = (current_off - end_val) / denom

    return profile


def generate_adaptive_off(current_off, start_value, threshold=0.01, max_repeats=20):
    """
    Genera un transiente de apagado adaptado al último valor del estacionario.

    - Si start_value > 0, baja hacia cero
    - Si start_value < 0, sube hacia cero
    - Mantiene la forma relativa del apagado base
    - Repite el patrón si no llega al umbral
    """
    start_value = float(start_value)

    if abs(start_value) <= threshold:
        return np.array([0.0])

    profile = build_off_profile(current_off)

    segments = []
    current_start = start_value

    for rep in range(max_repeats):
        block = current_start * profile

        if rep == 0:
            segments.append(block)
        else:
            # evitar repetir el primer punto del siguiente bloque
            segments.append(block[1:])

        current_end = block[-1]

        if abs(current_end) <= threshold:
            break

        current_start = current_end

    off_signal = np.concatenate(segments)

    # forzar a cero cuando ya esté suficientemente cerca
    idx_zero = None
    for i, x in enumerate(off_signal):
        if abs(x) <= threshold:
            idx_zero = i
            break

    if idx_zero is not None:
        off_signal[idx_zero:] = 0.0

    return off_signal


print("Steady files:")
for i, name in enumerate(read_files, start=1):
    print(i, name)

file_path = os.path.join(folder, read_files[0])
df = pd.read_excel(file_path)

time = df["Tiempo (s)"].to_numpy()
voltage = df["Voltaje (V)"].to_numpy()

time = time - time[0]
dt = time[1] - time[0]

question_1 = int(input("How many devices do you want to simulate?: "))

selected_files = []
for i in range(question_1):
    while True:
        try:
            n = int(input(f"Select steady file {i+1} by number: "))
            if 1 <= n <= len(read_files):
                selected_files.append(read_files[n - 1])
                break
            else:
                print(f"Please enter a number between 1 and {len(read_files)}.")
        except ValueError:
            print("Please enter a valid integer.")

print("\nWhat do you want to plot?")
print("1 - Steady-state")
print("2 - Transient + steady-state + adaptive off transient")
print("3 - Transient only")
mode = int(input("Select an option: "))

simulation_time = float(input("How many seconds do you want to simulate?: "))
samples = int(simulation_time / dt)

n = len(voltage)
repeat = int(samples / n) + 1

voltage_sim = np.tile(voltage, repeat)
voltage_sim = voltage_sim[:samples]

time_sim = np.arange(samples) * dt

plt.figure(figsize=(12, 5))
plt.plot(time_sim, voltage_sim)
plt.title("Mains voltage")
plt.xlabel("Time [s]")
plt.ylabel("Voltage [V]")
plt.grid(True)
plt.tight_layout()
plt.show()

current_total = np.zeros(samples)

plt.figure(figsize=(12, 5))

for name in selected_files:
    file_path = os.path.join(folder, name)
    df = pd.read_excel(file_path)

    current = df["Corriente (A)"].to_numpy()

    t = select_file_from_list(transient_files, f"Transient ON files for {name}:")
    transient_path = os.path.join(transient_folder, transient_files[t])

    df_trans = pd.read_excel(transient_path)
    current_trans = df_trans["Corriente (A)"].to_numpy()

    if mode == 2:
        t_off = select_file_from_list(
            off_files,
            f"Transient OFF files for {name}:",
            allow_zero=True
        )

        if t_off is None:
            current_off = np.array([])
        else:
            off_path = os.path.join(off_folder, off_files[t_off])
            df_off = pd.read_excel(off_path)
            current_off = df_off["Corriente (A)"].to_numpy()
    else:
        current_off = np.array([])

    time_on = float(input(f"At what second does {name} turn on?: "))
    time_off = float(input(f"At what second does {name} turn off?: "))

    on_sample = int(time_on / dt)
    off_sample = int(time_off / dt)

    current_sim = np.zeros(samples)

    active_samples = off_sample - on_sample
    n_trans = len(current_trans)

    if active_samples > 0:

        if mode == 1:
            repeat_current = int(active_samples / len(current)) + 1
            current_steady = np.tile(current, repeat_current)
            current_sim[on_sample:off_sample] = current_steady[:active_samples]

        elif mode == 2:
            # Caso extremo: solo alcanza el encendido
            if active_samples <= n_trans:
                current_sim[on_sample:off_sample] = current_trans[:active_samples]

            else:
                # 1) Encendido
                on_end = min(on_sample + n_trans, samples)
                n_use_on = on_end - on_sample
                current_sim[on_sample:on_end] = current_trans[:n_use_on]

                # 2) Estacionario hasta el instante donde empieza el apagado
                steady_start = on_end
                steady_end = min(off_sample, samples)

                if steady_end > steady_start:
                    rest = steady_end - steady_start
                    repeat_current = int(rest / len(current)) + 1
                    current_steady = np.tile(current, repeat_current)
                    current_steady = current_steady[:rest]
                    current_sim[steady_start:steady_end] = current_steady

                # 3) Apagado adaptativo desde el último valor del estacionario
                if off_sample < samples and len(current_off) > 0:
                    if off_sample > 0:
                        start_value = current_sim[off_sample - 1]
                    else:
                        start_value = 0.0

                    adaptive_off = generate_adaptive_off(
                        current_off=current_off,
                        start_value=start_value,
                        threshold=0.01,
                        max_repeats=20
                    )

                    off_end = min(off_sample + len(adaptive_off), samples)
                    n_use_off = off_end - off_sample

                    if n_use_off > 0:
                        current_sim[off_sample:off_end] = adaptive_off[:n_use_off]

        elif mode == 3:
            n_use = min(active_samples, n_trans)
            current_sim[on_sample:on_sample + n_use] = current_trans[:n_use]

    current_total = current_total + current_sim

    plt.plot(time_sim, current_sim, label=name)

plt.title("Current per device")
plt.xlabel("Time [s]")
plt.ylabel("Current [A]")
plt.grid(True)
plt.legend()
plt.tight_layout()
plt.show()

plt.figure(figsize=(12, 5))
plt.plot(time_sim, current_total)
plt.title("Total current")
plt.xlabel("Time [s]")
plt.ylabel("Current [A]")
plt.grid(True)
plt.tight_layout()
plt.show()