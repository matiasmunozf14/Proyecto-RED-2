import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import os

# =========================
# RUTAS
# =========================

folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Estacionario"
transient_folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Transitorio"
off_folder = r"C:\Users\matia\Desktop\Proyecto_Red\Datos_ciclo\Apagado"

read_files = sorted(os.listdir(folder))
transient_files = sorted(os.listdir(transient_folder))
off_files = sorted(os.listdir(off_folder))


# =========================
# FUNCIONES
# =========================

def clean_name(filename):
    """
    Elimina extensión y pasa a minúsculas.
    """
    return os.path.splitext(filename)[0].lower()


def find_matching_file(base_file, file_list, keywords=None, optional=False):
    """
    Busca automáticamente un archivo relacionado.

    base_file: archivo estacionario, por ejemplo 'refrigerador.xlsx'
    file_list: lista de archivos ON u OFF
    keywords: palabras que debe contener el archivo, por ejemplo ['on'] o ['off']
    optional: si True, puede retornar None sin error

    Ejemplo:
    refrigerador.xlsx -> refrigerador_on.xlsx
    refrigerador.xlsx -> refrigerador_off.xlsx
    """

    if keywords is None:
        keywords = []

    base = clean_name(base_file)

    matches = []

    for file in file_list:
        file_lower = clean_name(file)

        same_base = base in file_lower
        has_keywords = all(keyword.lower() in file_lower for keyword in keywords)

        if same_base and has_keywords:
            matches.append(file)

    if len(matches) == 1:
        return matches[0]

    if len(matches) == 0:
        if optional:
            return None
        else:
            raise FileNotFoundError(
                f"No se encontró archivo asociado a '{base_file}' con keywords {keywords}"
            )

    raise ValueError(
        f"Se encontraron múltiples coincidencias para '{base_file}' con keywords {keywords}: {matches}"
    )


def build_off_profile(current_off):
    """
    Convierte el apagado real en un perfil normalizado que parte en 1
    y tiende hacia 0, conservando su forma relativa.
    """

    current_off = np.asarray(current_off, dtype=float)

    if len(current_off) < 2:
        return np.array([1.0, 0.0])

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
            segments.append(block[1:])

        current_end = block[-1]

        if abs(current_end) <= threshold:
            break

        current_start = current_end

    off_signal = np.concatenate(segments)

    idx_zero = None
    for i, x in enumerate(off_signal):
        if abs(x) <= threshold:
            idx_zero = i
            break

    if idx_zero is not None:
        off_signal[idx_zero:] = 0.0

    return off_signal


# =========================
# CARGAR VOLTAJE BASE
# =========================

file_path = os.path.join(folder, read_files[0])
df = pd.read_excel(file_path)

time = df["Tiempo (s)"].to_numpy()
voltage = df["Voltaje (V)"].to_numpy()

time = time - time[0]
dt = time[1] - time[0]


# =========================
# SELECCIÓN DE CARGAS
# =========================

print("\nArchivos estacionarios disponibles:")
for i, name in enumerate(read_files, start=1):
    print(i, name)

question_1 = int(input("\nHow many devices do you want to simulate?: "))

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


# =========================
# MODO DE SIMULACIÓN
# =========================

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


# =========================
# GRAFICAR VOLTAJE
# =========================

plt.figure(figsize=(12, 5))
plt.plot(time_sim, voltage_sim)
plt.title("Mains voltage")
plt.xlabel("Time [s]")
plt.ylabel("Voltage [V]")
plt.grid(True)
plt.tight_layout()
plt.show()


# =========================
# SIMULACIÓN DE CARGAS
# =========================

current_total = np.zeros(samples)

plt.figure(figsize=(12, 5))

for name in selected_files:

    print("\n==============================")
    print(f"Simulando carga: {name}")

    # -------------------------
    # Archivo estacionario
    # -------------------------

    steady_path = os.path.join(folder, name)
    df = pd.read_excel(steady_path)
    current = df["Corriente (A)"].to_numpy()

    # -------------------------
    # Transiente ON automático
    # -------------------------

    if mode in [2, 3]:

        on_file = find_matching_file(
            base_file=name,
            file_list=transient_files,
            keywords=["on"],
            optional=False
        )

        transient_path = os.path.join(transient_folder, on_file)
        df_trans = pd.read_excel(transient_path)
        current_trans = df_trans["Corriente (A)"].to_numpy()

        print(f"Transiente ON encontrado: {on_file}")

    else:
        current_trans = np.array([])

    # -------------------------
    # Transiente OFF automático, opcional
    # -------------------------

    if mode == 2:

        off_file = find_matching_file(
            base_file=name,
            file_list=off_files,
            keywords=["off"],
            optional=True
        )

        if off_file is None:
            current_off = np.array([])
            print("No se encontró transiente OFF. Se usará apagado instantáneo.")

        else:
            off_path = os.path.join(off_folder, off_file)
            df_off = pd.read_excel(off_path)
            current_off = df_off["Corriente (A)"].to_numpy()

            print(f"Transiente OFF encontrado: {off_file}")

    else:
        current_off = np.array([])

    # -------------------------
    # Tiempos ON/OFF
    # -------------------------

    time_on = float(input(f"At what second does {name} turn on?: "))
    time_off = float(input(f"At what second does {name} turn off?: "))

    on_sample = int(time_on / dt)
    off_sample = int(time_off / dt)

    current_sim = np.zeros(samples)

    active_samples = off_sample - on_sample

    if active_samples <= 0:
        print(f"Advertencia: {name} tiene tiempo OFF menor o igual al tiempo ON. Se omite.")
        continue

    # -------------------------
    # Modo 1: solo estacionario
    # -------------------------

    if mode == 1:

        repeat_current = int(active_samples / len(current)) + 1
        current_steady = np.tile(current, repeat_current)

        current_sim[on_sample:off_sample] = current_steady[:active_samples]

    # -------------------------
    # Modo 2: ON + estacionario + OFF
    # -------------------------

    elif mode == 2:

        n_trans = len(current_trans)

        if active_samples <= n_trans:
            current_sim[on_sample:off_sample] = current_trans[:active_samples]

        else:
            # 1) Encendido
            on_end = min(on_sample + n_trans, samples)
            n_use_on = on_end - on_sample

            current_sim[on_sample:on_end] = current_trans[:n_use_on]

            # 2) Estacionario
            steady_start = on_end
            steady_end = min(off_sample, samples)

            if steady_end > steady_start:
                rest = steady_end - steady_start
                repeat_current = int(rest / len(current)) + 1
                current_steady = np.tile(current, repeat_current)
                current_steady = current_steady[:rest]

                current_sim[steady_start:steady_end] = current_steady

            # 3) Apagado adaptativo, solo si existe OFF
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

    # -------------------------
    # Modo 3: solo transiente ON
    # -------------------------

    elif mode == 3:

        n_trans = len(current_trans)
        n_use = min(active_samples, n_trans)

        current_sim[on_sample:on_sample + n_use] = current_trans[:n_use]

    else:
        raise ValueError("Modo inválido.")

    # -------------------------
    # Sumar al total
    # -------------------------

    current_total = current_total + current_sim

    plt.plot(time_sim, current_sim, label=name)


# =========================
# GRÁFICOS FINALES
# =========================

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