from django.shortcuts import render
from django.http import JsonResponse
from core.views import ViewAdministracionBase, ModelCRUDView
from .models import Entrenamiento, ConjuntoDatos, Prediccion
from .forms import SubirYEntrenarForm, PrediccionNuevaForm
from core.utils import success_json, error_json, get_redirect_url
from django.utils import timezone

from .services.entrenamiento_service import ejecutar_entrenamiento
from .services.prediccion_service import ejecutar_prediccion


class EntrenamientosAppView(ModelCRUDView):
    model = Entrenamiento
    form_class = SubirYEntrenarForm
    list_display = ["id", "nombre", "tipo", "dataset", "estado", "iniciado_en", "finalizado_en"]

    # Personalizar acciones por fila: eliminar editar, añadir ver detalle
    row_actions = [
        {
            "name": "ver_detalle",
            "label": "Ver detalle",
            "icon": "fa-eye",
            "url": lambda o: f"?action=ver_detalle&id={o.id}",
            'attrs': {
                'data-bs-toggle': 'tooltip',
                'title': 'Ver resultados del entrenamiento',
            },
        },
        {
            "name": "delete",
            "label": "Eliminar",
            "icon": "fa-trash",
            "url": lambda o: f"?action=delete&id={o.id}",
            "modal": True,
            'attrs': {
                'data-bs-toggle': 'tooltip',
                'title': 'Eliminar',
            },
        },
    ]

    def get(self, request, *args, **kwargs):
        """Intercepta acción 'ver_detalle' antes de ejecutar el GET por defecto."""
        action = request.GET.get('action', '')
        if action == 'ver_detalle':
            return self.get_detalle(request, *args, **kwargs)
        return super().get(request, *args, **kwargs)

    def get_detalle(self, request, *args, **kwargs):
        """Renderiza el template de detalle con el objeto Entrenamiento."""
        entrenamiento_id = request.GET.get('id')
        if not entrenamiento_id:
            return JsonResponse({'error': 'ID no proporcionado'}, status=400)
        
        try:
            entrenamiento = Entrenamiento.objects.get(id=entrenamiento_id)
        except Entrenamiento.DoesNotExist:
            return JsonResponse({'error': 'Entrenamiento no encontrado'}, status=404)
        
        context = self.get_context_data(**kwargs)
        context['entrenamiento'] = entrenamiento
        return render(request, 'prediccion/entrenamiento_detalle.html', context)

    def post_add(self, request, context, *args, **kwargs):
        form = self.form_class(request.POST, request.FILES or None)
        if form.is_valid():
            ds = ConjuntoDatos.objects.create(
                nombre=form.cleaned_data["nombre"],
                archivo=form.cleaned_data["archivo"]
            )

            run = Entrenamiento.objects.create(
                nombre=f'Entrenamiento · {ds.nombre} · {timezone.localtime().strftime("%Y-%m-%d %H:%M")}',
                dataset=ds,
                estado="RUNNING",
                iniciado_en=timezone.now()
            )

            params = {
                "excel_path": ds.archivo.path,  # se usará la PRIMERA hoja
                "tamano_test": form.cleaned_data["tamano_test"],
                "usar_escalado": form.cleaned_data["usar_escalado"],
                "capas": form.get_capas_tuple(),
                "activacion": form.cleaned_data["activacion"],
                "optimizador": form.cleaned_data["optimizador"],
                "learning_rate": form.cleaned_data["learning_rate"],
                "epocas_max": form.cleaned_data["epocas_max"],
                "early_stopping": form.cleaned_data["early_stopping"],
                "paciencia": form.cleaned_data["paciencia"],
                "semilla": form.cleaned_data["semilla"],
                "decimales": form.cleaned_data["decimales"],
                "forzar_no_negativo": form.cleaned_data["forzar_no_negativo"],
            }

            ejecutar_entrenamiento(run_id=run.id, params=params)

            return success_json(url=get_redirect_url(request))
        return error_json(mensaje="Error al guardar el objeto", forms=[form])
    


class PrediccionAppView(ModelCRUDView):
    form_class = PrediccionNuevaForm
    model = Prediccion
    list_display = ["id", "nombre", "entrenamiento", "estado", "filas_in", "filas_out", "iniciado_en", "finalizado_en"]

    # Personalizar acciones por fila
    row_actions = [
        {
            "name": "ver_detalle",
            "label": "Ver detalle",
            "icon": "fa-eye",
            "url": lambda o: f"?action=ver_detalle&id={o.id}",
            'attrs': {
                'data-bs-toggle': 'tooltip',
                'title': 'Ver detalles de la predicción',
            },
        },
        {
            "name": "descargar",
            "label": "Descargar",
            "icon": "fa-download",
            "url": lambda o: o.output_file.url if o.output_file else "#",
            "visible_if": lambda o: o.estado == "DONE" and o.output_file,
            'attrs': {
                'data-bs-toggle': 'tooltip',
                'title': 'Descargar archivo de predicciones',
                'download': '',
            },
        },
        {
            "name": "delete",
            "label": "Eliminar",
            "icon": "fa-trash",
            "url": lambda o: f"?action=delete&id={o.id}",
            "modal": True,
            'attrs': {
                'data-bs-toggle': 'tooltip',
                'title': 'Eliminar',
            },
        },
    ]

    def get(self, request, *args, **kwargs):
        """Intercepta acción 'ver_detalle' antes de ejecutar el GET por defecto."""
        action = request.GET.get('action', '')
        if action == 'ver_detalle':
            return self.get_detalle(request, *args, **kwargs)
        return super().get(request, *args, **kwargs)

    def get_detalle(self, request, *args, **kwargs):
        """Renderiza el template de detalle con el objeto Prediccion."""
        pred_id = request.GET.get('id')
        if not pred_id:
            return JsonResponse({'error': 'ID no proporcionado'}, status=400)
        
        try:
            prediccion = Prediccion.objects.select_related('entrenamiento').get(id=pred_id)
        except Prediccion.DoesNotExist:
            return JsonResponse({'error': 'Predicción no encontrada'}, status=404)
        
        context = self.get_context_data(**kwargs)
        context['prediccion'] = prediccion
        return render(request, 'prediccion/prediccion_detalle.html', context)

    def post_add(self, request, context, *args, **kwargs):
        form = self.form_class(request.POST, request.FILES or None)
        if form.is_valid():
            # Crear objeto Prediccion
            pred = Prediccion.objects.create(
                nombre=form.cleaned_data["nombre"],
                entrenamiento=form.cleaned_data["entrenamiento"],
                input_file=form.cleaned_data["archivo"],
                estado="RUNNING",
                iniciado_en=timezone.now()
            )

            params = {
                "decimales": form.cleaned_data["decimales"],
                "forzar_no_negativo": form.cleaned_data["forzar_no_negativo"],
            }

            ejecutar_prediccion(pred_id=pred.id, params=params)

            return success_json(url=get_redirect_url(request))
        return error_json(mensaje="Error al guardar la predicción", forms=[form])

    