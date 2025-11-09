# prediccion/services/entrenamiento_service.py
# -*- coding: utf-8 -*-
"""
Servicio de entrenamiento para Y1 (Call) y Y2 (Put) con un único Excel.
- Lee SIEMPRE la primera hoja del archivo subido en ConjuntoDatos.
- Entrena dos RNAs separadas (una por objetivo), calcula métricas y guarda artefactos.
- Rellena campos del modelo Entrenamiento (métricas, archivos, estado, timestamps).

Requisitos:
    pandas, numpy, scikit-learn, matplotlib, tensorflow (keras), joblib
"""
import os
import json
import io
import math
import tempfile
import joblib
import random
import traceback
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # backend no interactivo para guardar PNG
import matplotlib.pyplot as plt

from django.core.files import File
from django.conf import settings
from django.utils import timezone
from django.db import transaction

from keras import Sequential
from keras.layers import Dense, Input
from keras.optimizers import Adam, SGD
from keras.callbacks import EarlyStopping

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_squared_error, r2_score

from ..models import Entrenamiento


# Nombres de columnas esperados EXACTOS según el Excel del cliente
COLS = {
    "ps":  "Precio del producto (PS)",
    "k1":  "Precio Strike (K1)",
    "k2":  "Precio Strike (K2)",
    "r1":  "Tasa libre de riesgo (r1)",
    "r2":  "Tasa libre de riesgo (r2)",
    "t1":  "Tiempo de vencimiento (T1)",
    "t2":  "Tiempo de vencimiento (T2)",
    "sigma": "Volatilidad (σ)",
    "y1":  'Precio opción "call" (Y1)',
    "y2":  'Precio opción "put" (Y2)',
}


def _normalize_columns(df: pd.DataFrame, columnas_necesarias: list) -> pd.DataFrame:
    """Normaliza encabezados y convierte columnas esperadas a numérico.
    Soporta formatos como "2.299,39" (punto de miles, coma decimal) y
    otros casos donde los valores lleguen como texto.
    """
    df = df.copy()
    # Normalizar nombres de columnas
    df.columns = df.columns.astype(str).str.strip()

    for c in columnas_necesarias:
        if c not in df.columns:
            continue
        ser = df[c]
        # Si ya es numérico, forzar a numeric para uniformidad
        if pd.api.types.is_numeric_dtype(ser):
            df[c] = pd.to_numeric(ser, errors="coerce")
            continue

        s = ser.astype(str).str.strip()

        # Detectar y convertir formatos con punto de miles y coma decimal
        # Ej: '2.299,39' -> '2299.39'
        if s.str.contains(r"\d+\.\d+,[0-9]+", regex=True).any() or (s.str.contains(r"\.").any() and s.str.contains(r",").any()):
            s = s.str.replace('.', '', regex=True).str.replace(',', '.', regex=False)
        elif s.str.contains(',').any() and not s.str.contains('\.').any():
            # '2299,39' -> '2299.39'
            s = s.str.replace(',', '.', regex=False)

        # Eliminar caracteres no numéricos residuales (excepto - y .)
        s = s.str.replace(r"[^0-9\-\.]", '', regex=True)

        df[c] = pd.to_numeric(s, errors="coerce")

    return df


def _asegurar_dir(path_dir: str):
    os.makedirs(path_dir, exist_ok=True)


def _set_seed(semilla: int = 42):
    random.seed(semilla)
    np.random.seed(semilla)
    try:
        import tensorflow as tf
        tf.random.set_seed(semilla)
    except Exception:
        pass


def _construir_modelo(input_dim: int, capas: tuple, activacion: str, optimizador: str, lr: float) -> Sequential:
    model = Sequential()
    model.add(Input(shape=(input_dim,)))
    if not capas:
        capas = (128, 64)
    for units in capas:
        model.add(Dense(int(units), activation=activacion))
    model.add(Dense(1, activation="linear"))

    if optimizador == "adam":
        opt = Adam(learning_rate=lr)
    elif optimizador == "sgd":
        opt = SGD(learning_rate=lr, momentum=0.0, nesterov=False)
    else:
        # por si llega algo raro
        opt = Adam(learning_rate=lr)

    model.compile(optimizer=opt, loss="mse")
    return model


def _plot_real_vs_pred(y_true: np.ndarray, y_pred: np.ndarray, titulo: str) -> bytes:
    """Devuelve un PNG en bytes con el scatter real vs pred."""
    fig, ax = plt.subplots(figsize=(6, 6), dpi=120)
    ax.scatter(y_true, y_pred, alpha=0.6)
    # línea y=x
    min_v = min(np.min(y_true), np.min(y_pred))
    max_v = max(np.max(y_true), np.max(y_pred))
    ax.plot([min_v, max_v], [min_v, max_v])
    ax.set_xlabel("Real")
    ax.set_ylabel("Estimado")
    ax.set_title(titulo)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _entrenar_objetivo(
    df: pd.DataFrame,
    feature_cols: list,
    y_col: str,
    params: dict,
    etiqueta: str,
):
    """
    Entrena y evalúa un objetivo (Y1 o Y2).
    Devuelve: metrics(dict), modelo_bytes, scaler_bytes, grafico_png_bytes
    """
    # Limpieza básica: quitar columnas Unnamed
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
    # Filtrar solo columnas relevantes
    columnas_necesarias = feature_cols + [y_col]
    faltantes = [c for c in columnas_necesarias if c not in df.columns]
    if faltantes:
        raise ValueError(f"Faltan columnas requeridas para {etiqueta}: {faltantes}")

    # Normalizar/convertir columnas (manejo de formatos con comas/puntos)
    df = _normalize_columns(df, columnas_necesarias)

    data = df[columnas_necesarias].dropna(axis=0, how="any").copy()
    if data.empty:
        raise ValueError(f"Después de limpiar NaN, no hay filas para {etiqueta}")

    X = data[feature_cols].values.astype("float32")
    y = data[y_col].values.astype("float32")

    # Split
    test_size = float(params.get("tamano_test", 0.2))
    random_state = int(params.get("semilla", 42))
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state
    )

    # Escalado opcional (solo features)
    usar_escalado = bool(params.get("usar_escalado", True))
    scaler = None
    if usar_escalado:
        scaler = StandardScaler()
        X_train = scaler.fit_transform(X_train)
        X_test = scaler.transform(X_test)

    # Modelo
    capas = tuple(params.get("capas") or (128, 64))
    activacion = params.get("activacion", "relu")
    optimizador = params.get("optimizador", "adam")
    lr = float(params.get("learning_rate", 1e-3))
    model = _construir_modelo(input_dim=X_train.shape[1], capas=capas, activacion=activacion, optimizador=optimizador, lr=lr)

    # Callbacks
    early_stopping = bool(params.get("early_stopping", True))
    paciencia = int(params.get("paciencia", 15))
    callbacks = []
    if early_stopping:
        callbacks.append(EarlyStopping(monitor="val_loss", patience=paciencia, restore_best_weights=True, verbose=0))

    # Entrenar
    epocas = int(params.get("epocas_max", 500))
    model.fit(
        X_train, y_train,
        validation_split=0.2,
        epochs=epocas,
        batch_size=64,
        verbose=0,
        callbacks=callbacks or None,
    )

    # Predicción y métricas
    y_pred = model.predict(X_test, verbose=0).reshape(-1)

    # Post-proceso (clip + redondeo)
    if bool(params.get("forzar_no_negativo", True)):
        y_pred = np.clip(y_pred, 0, None)
    decimales = int(params.get("decimales", 2))
    y_pred_rounded = np.round(y_pred, decimals=decimales)

    mse = float(mean_squared_error(y_test, y_pred_rounded))
    rmse = float(math.sqrt(mse))
    r2 = float(r2_score(y_test, y_pred_rounded))

    metrics = {"MSE": mse, "RMSE": rmse, "R2": r2}

    # Serializar artefactos a bytes (modelo h5 y scaler pkl).
    # TensorFlow/Keras y joblib funcionan mejor con ficheros en disco,
    # así que guardamos en ficheros temporales y luego leemos a BytesIO.
    modelo_bytes = io.BytesIO()
    with tempfile.NamedTemporaryFile(suffix=".h5", delete=True) as tmp_model:
        # model.save acepta ruta de fichero
        model.save(tmp_model.name)
        tmp_model.flush()
        tmp_model.seek(0)
        modelo_bytes.write(tmp_model.read())
    modelo_bytes.seek(0)

    scaler_bytes = None
    if scaler is not None:
        scaler_bytes = io.BytesIO()
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=True) as tmp_scaler:
            # joblib.dump acepta ruta de fichero
            joblib.dump(scaler, tmp_scaler.name)
            tmp_scaler.flush()
            tmp_scaler.seek(0)
            scaler_bytes.write(tmp_scaler.read())
        scaler_bytes.seek(0)

    # Gráfico
    graf_png = _plot_real_vs_pred(y_test, y_pred_rounded, titulo=f"Real vs Estimado · {etiqueta}")

    return metrics, modelo_bytes, scaler_bytes, graf_png


@transaction.atomic
def ejecutar_entrenamiento(run_id: int, params: dict):
    """
    Orquesta el entrenamiento para Y1 (Call) y Y2 (Put) leyendo SIEMPRE la primera hoja del Excel.
    Actualiza el objeto Entrenamiento con métricas, archivos y estado.
    """
    run = Entrenamiento.objects.select_for_update().get(id=run_id)
    run.estado = "RUNNING"
    run.iniciado_en = timezone.now()
    run.save(update_fields=["estado", "iniciado_en"])

    resumen_lines = []
    try:
        _set_seed(int(params.get("semilla", 42)))

        # Cargar Excel (primera hoja)
        excel_path = run.dataset.archivo.path
        df = pd.read_excel(excel_path, sheet_name=0)

        # Features por objetivo
        feats_y1 = [COLS["ps"], COLS["k1"], COLS["r1"], COLS["sigma"], COLS["t1"]]
        feats_y2 = [COLS["ps"], COLS["k2"], COLS["r2"], COLS["sigma"], COLS["t2"]]

        # === Y1 (CALL) ===
        m1, modelo1, scaler1, graf1 = _entrenar_objetivo(
            df=df,
            feature_cols=feats_y1,
            y_col=COLS["y1"],
            params=params,
            etiqueta="Y1 (Call)",
        )
        run.y1_mse, run.y1_rmse, run.y1_r2 = m1["MSE"], m1["RMSE"], m1["R2"]
        resumen_lines.append(f"Y1 -> MSE={m1['MSE']:.6f}, RMSE={m1['RMSE']:.6f}, R²={m1['R2']:.6f}")

        # Guardar artefactos Y1
        media_root = getattr(settings, "MEDIA_ROOT", "")
        modelos_dir = os.path.join(media_root, "modelos")
        _asegurar_dir(modelos_dir)

        ts_str = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        fname_m1 = f"modelo_y1_{run.id}_{ts_str}.h5"
        fname_s1 = f"scaler_y1_{run.id}_{ts_str}.pkl"
        fname_g1 = f"grafico_y1_{run.id}_{ts_str}.png"

        run.modelo_y1_file.save(fname_m1, File(modelo1), save=False)
        if scaler1 is not None:
            run.scaler_y1_file.save(fname_s1, File(scaler1), save=False)
        run.grafico_y1.save(fname_g1, File(io.BytesIO(graf1)), save=False)

        # === Y2 (PUT) ===
        m2, modelo2, scaler2, graf2 = _entrenar_objetivo(
            df=df,
            feature_cols=feats_y2,
            y_col=COLS["y2"],
            params=params,
            etiqueta="Y2 (Put)",
        )
        run.y2_mse, run.y2_rmse, run.y2_r2 = m2["MSE"], m2["RMSE"], m2["R2"]
        resumen_lines.append(f"Y2 -> MSE={m2['MSE']:.6f}, RMSE={m2['RMSE']:.6f}, R²={m2['R2']:.6f}")

        # Guardar artefactos Y2
        fname_m2 = f"modelo_y2_{run.id}_{ts_str}.h5"
        fname_s2 = f"scaler_y2_{run.id}_{ts_str}.pkl"
        fname_g2 = f"grafico_y2_{run.id}_{ts_str}.png"

        run.modelo_y2_file.save(fname_m2, File(modelo2), save=False)
        if scaler2 is not None:
            run.scaler_y2_file.save(fname_s2, File(scaler2), save=False)
        run.grafico_y2.save(fname_g2, File(io.BytesIO(graf2)), save=False)

        # Finalizar
        run.estado = "DONE"
        run.finalizado_en = timezone.now()
        if run.resumen:
            run.resumen += "\n"
        run.resumen += "\n".join(resumen_lines)
        run.save()

    except Exception as e:
        run.estado = "FAILED"
        run.finalizado_en = timezone.now()
        err_text = f"[{timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')}] {type(e).__name__}: {e}"
        tb = traceback.format_exc(limit=3)
        if run.resumen:
            run.resumen += "\n"
        run.resumen += err_text + "\n" + tb
        run.save(update_fields=["estado", "finalizado_en", "resumen"])
