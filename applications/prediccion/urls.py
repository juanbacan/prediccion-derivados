
from .views import *

prediccion_urls = (
    {
        "nombre": "Entrenamientos",
        "url": 'entrenamientos/',
        "vista": EntrenamientosAppView.as_view(),
        "namespace": 'admin_entrenamientos',
    },
    {
        "nombre": "Predicción",
        "url": 'predecir/',
        "vista": PrediccionAppView.as_view(),
        "namespace": 'admin_prediccion',
    }
)
