# prediccion/services/prediccion_service.py
# -*- coding: utf-8 -*-
"""
Servicio de predicción: carga modelos/scalers de un Entrenamiento DONE,
lee archivo de entrada (Excel/CSV), genera predicciones Y1/Y2 y guarda Excel.

Requisitos:
    pandas, numpy, tensorflow (keras), joblib, openpyxl
"""
import os
import io
import traceback
import numpy as np
import pandas as pd

from django.core.files import File
from django.conf import settings
from django.utils import timezone
from django.db import transaction

from keras.models import load_model
import joblib

from ..models import Prediccion


# Nombres de columnas esperados (igual que en entrenamiento_service.py)
COLS = {
    "ps":  "Precio del producto (PS)",
    "k1":  "Precio Strike (K1)",
    "k2":  "Precio Strike (K2)",
    "r1":  "Tasa libre de riesgo (r1)",
    "r2":  "Tasa libre de riesgo (r2)",
    "t1":  "Tiempo de vencimiento (T1)",
    "t2":  "Tiempo de vencimiento (T2)",
    "sigma": "Volatilidad (σ)",
}


def _normalize_columns_pred(df: pd.DataFrame, columnas_necesarias: list) -> pd.DataFrame:
    """Normaliza encabezados y convierte columnas a numérico (igual que en entrenamiento_service)."""
    df = df.copy()
    df.columns = df.columns.astype(str).str.strip()

    for c in columnas_necesarias:
        if c not in df.columns:
            continue
        ser = df[c]
        if pd.api.types.is_numeric_dtype(ser):
            df[c] = pd.to_numeric(ser, errors="coerce")
            continue

        s = ser.astype(str).str.strip()

        if s.str.contains(r"\d+\.\d+,[0-9]+", regex=True).any() or (s.str.contains(r"\.").any() and s.str.contains(r",").any()):
            s = s.str.replace(r"\.", '', regex=True).str.replace(',', '.', regex=False)
        elif s.str.contains(',').any() and not s.str.contains(r"\.").any():
            s = s.str.replace(',', '.', regex=False)

        s = s.str.replace(r"[^0-9\-\.]", '', regex=True)
        df[c] = pd.to_numeric(s, errors="coerce")

    return df


@transaction.atomic
def ejecutar_prediccion(pred_id: int, params: dict):
    """
    Carga modelos del entrenamiento, lee Excel de entrada, predice Y1/Y2 y guarda Excel de salida.
    
    params:
        - decimales (int)
        - forzar_no_negativo (bool)
    """
    pred = Prediccion.objects.select_for_update().get(id=pred_id)
    pred.estado = "RUNNING"
    pred.iniciado_en = timezone.now()
    pred.save(update_fields=["estado", "iniciado_en"])

    resumen_lines = []
    try:
        entrenamiento = pred.entrenamiento
        if entrenamiento.estado != "DONE":
            raise ValueError(f"El entrenamiento #{entrenamiento.id} no está completo (estado={entrenamiento.estado})")

        # Cargar modelos y scalers
        if not entrenamiento.modelo_y1_file or not entrenamiento.modelo_y2_file:
            raise ValueError("El entrenamiento no tiene modelos guardados")

        modelo_y1_path = entrenamiento.modelo_y1_file.path
        modelo_y2_path = entrenamiento.modelo_y2_file.path

        # compile=False evita errores de deserialización de métricas
        modelo_y1 = load_model(modelo_y1_path, compile=False)
        modelo_y2 = load_model(modelo_y2_path, compile=False)

        scaler_y1 = None
        scaler_y2 = None
        if entrenamiento.scaler_y1_file:
            scaler_y1 = joblib.load(entrenamiento.scaler_y1_file.path)
        if entrenamiento.scaler_y2_file:
            scaler_y2 = joblib.load(entrenamiento.scaler_y2_file.path)

        # Leer archivo de entrada
        input_path = pred.input_file.path
        if input_path.endswith(".csv"):
            df = pd.read_csv(input_path)
        else:
            df = pd.read_excel(input_path, sheet_name=0)

        # Normalizar columnas
        feats_y1 = [COLS["ps"], COLS["k1"], COLS["r1"], COLS["sigma"], COLS["t1"]]
        feats_y2 = [COLS["ps"], COLS["k2"], COLS["r2"], COLS["sigma"], COLS["t2"]]
        all_feats = list(set(feats_y1 + feats_y2))

        df = _normalize_columns_pred(df, all_feats)

        # Validar columnas
        faltantes_y1 = [c for c in feats_y1 if c not in df.columns]
        faltantes_y2 = [c for c in feats_y2 if c not in df.columns]
        if faltantes_y1:
            raise ValueError(f"Faltan columnas para Y1: {faltantes_y1}")
        if faltantes_y2:
            raise ValueError(f"Faltan columnas para Y2: {faltantes_y2}")

        # Filtrar filas con NaN en features necesarios
        df_y1 = df[feats_y1].dropna(axis=0, how="any")
        df_y2 = df[feats_y2].dropna(axis=0, how="any")

        if df_y1.empty:
            raise ValueError("No hay filas válidas para predecir Y1 tras limpiar NaN")
        if df_y2.empty:
            raise ValueError("No hay filas válidas para predecir Y2 tras limpiar NaN")

        # Predicción Y1
        X_y1 = df_y1[feats_y1].values.astype("float32")
        if scaler_y1:
            X_y1 = scaler_y1.transform(X_y1)
        pred_y1_raw = modelo_y1.predict(X_y1, verbose=0).reshape(-1)

        # Predicción Y2
        X_y2 = df_y2[feats_y2].values.astype("float32")
        if scaler_y2:
            X_y2 = scaler_y2.transform(X_y2)
        pred_y2_raw = modelo_y2.predict(X_y2, verbose=0).reshape(-1)

        # Post-proceso
        decimales = int(params.get("decimales", 2))
        forzar_no_neg = bool(params.get("forzar_no_negativo", True))

        if forzar_no_neg:
            pred_y1_raw = np.clip(pred_y1_raw, 0, None)
            pred_y2_raw = np.clip(pred_y2_raw, 0, None)

        pred_y1 = np.round(pred_y1_raw, decimals=decimales)
        pred_y2 = np.round(pred_y2_raw, decimals=decimales)

        # Crear DataFrame de salida
        df_out = df.copy()
        df_out['Precio opción "call" predicho (Y1)'] = np.nan
        df_out['Precio opción "put" predicho (Y2)']  = np.nan

        # Asignar predicciones (alineadas por índices que no tenían NaN)
        df_out.loc[df_y1.index, 'Precio opción "call" predicho (Y1)'] = pred_y1
        df_out.loc[df_y2.index, 'Precio opción "put" predicho (Y2)']  = pred_y2

        # Guardar Excel de salida
        output_buffer = io.BytesIO()
        with pd.ExcelWriter(output_buffer, engine="openpyxl") as writer:
            df_out.to_excel(writer, sheet_name="Predicciones", index=False)
        output_buffer.seek(0)

        ts_str = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        output_filename = f"prediccion_{pred.id}_{ts_str}.xlsx"
        pred.output_file.save(output_filename, File(output_buffer), save=False)

        # Actualizar contadores
        pred.filas_in = len(df)
        pred.filas_out = len(df_out)

        resumen_lines.append(f"Predicción completada: {pred.filas_out} filas procesadas.")
        resumen_lines.append(f"Y1 (Call): {len(df_y1)} predicciones generadas.")
        resumen_lines.append(f"Y2 (Put): {len(df_y2)} predicciones generadas.")

        pred.estado = "DONE"
        pred.finalizado_en = timezone.now()
        if pred.resumen:
            pred.resumen += "\n"
        pred.resumen += "\n".join(resumen_lines)
        pred.save()

    except Exception as e:
        pred.estado = "FAILED"
        pred.finalizado_en = timezone.now()
        err_text = f"[{timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')}] {type(e).__name__}: {e}"
        tb = traceback.format_exc(limit=3)
        if pred.resumen:
            pred.resumen += "\n"
        pred.resumen += err_text + "\n" + tb
        pred.save(update_fields=["estado", "finalizado_en", "resumen"])
