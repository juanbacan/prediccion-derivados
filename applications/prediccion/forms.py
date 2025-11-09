from django import forms
from .models import Entrenamiento
from core.forms import BaseForm


class SubirYEntrenarForm(BaseForm):
    # 1) Dataset
    nombre = forms.CharField(label="Nombre del conjunto", max_length=150)
    archivo = forms.FileField(
        label="Archivo de entrenamiento (Excel .xlsx/.xls o CSV)",
        help_text="Se usará la primera hoja del archivo."
    )

    # 2) Hiperparámetros RNA (aplican para Y1 y Y2)
    tamano_test   = forms.FloatField(label="Tamaño de test", initial=0.20, min_value=0.05, max_value=0.5)
    usar_escalado = forms.BooleanField(label="Usar escalado (StandardScaler)", required=False, initial=True)

    capas_ocultas = forms.CharField(
        label="Capas ocultas",
        initial="128,64",
        help_text="Ej.: 128,64"
    )
    activacion = forms.ChoiceField(
        label="Activación",
        choices=[("relu","relu"),("tanh","tanh")],
        initial="relu"
    )
    optimizador = forms.ChoiceField(
        label="Optimizador",
        choices=[("adam","adam"),("sgd","sgd")],
        initial="adam"
    )
    learning_rate = forms.FloatField(
        label="Learning rate",
        initial=0.001, min_value=1e-5, max_value=1.0
    )
    epocas_max = forms.IntegerField(
        label="Épocas / Máx. iter",
        initial=500, min_value=50, max_value=5000
    )
    early_stopping = forms.BooleanField(
        label="Early stopping",
        required=False, initial=True
    )
    paciencia = forms.IntegerField(
        label="Paciencia (early stopping)",
        initial=15, min_value=1, max_value=200
    )
    semilla = forms.IntegerField(
        label="Semilla aleatoria",
        initial=42
    )

    # 3) Formato de salida
    decimales = forms.IntegerField(
        label="Decimales en salida",
        initial=2, min_value=0, max_value=6
    )
    forzar_no_negativo = forms.BooleanField(
        label="Forzar no negativo en precios",
        required=False, initial=True
    )

    # Validación mínima
    def clean(self):
        cleaned = super().clean()
        f = cleaned.get("archivo")
        if f:
            name = f.name.lower()
            if not (name.endswith(".xlsx") or name.endswith(".xls") or name.endswith(".csv")):
                self.add_error("archivo", "Formato no permitido. Usa .xlsx, .xls o .csv")
        return cleaned

    # Helper: "128,64" → (128, 64)
    def get_capas_tuple(self):
        txt = (self.cleaned_data.get("capas_ocultas") or "").strip()
        try:
            return tuple(int(x.strip()) for x in txt.split(",") if x.strip())
        except ValueError:
            raise forms.ValidationError("Formato inválido en 'Capas ocultas'. Ej.: 128,64")


class PrediccionNuevaForm(BaseForm):
    nombre = forms.CharField(label="Nombre de la predicción", max_length=160)

    entrenamiento = forms.ModelChoiceField(
        label="Modelo (Entrenamiento)",
        queryset=Entrenamiento.objects.filter(estado="DONE").order_by("-finalizado_en", "-id")
    )

    archivo = forms.FileField(
        label="Archivo de entrada (Excel .xlsx/.xls o CSV)",
        help_text="Se usará la primera hoja si es Excel."
    )

    # Opciones de salida
    decimales = forms.IntegerField(label="Decimales", initial=2, min_value=0, max_value=6)
    forzar_no_negativo = forms.BooleanField(label="Forzar no negativo", required=False, initial=True)

    # Validación mínima
    def clean(self):
        cleaned = super().clean()
        f = cleaned.get("archivo")
        if f:
            name = f.name.lower()
            if not (name.endswith(".xlsx") or name.endswith(".xls") or name.endswith(".csv")):
                self.add_error("archivo", "Formato no permitido. Usa .xlsx, .xls o .csv")
        return cleaned
    

