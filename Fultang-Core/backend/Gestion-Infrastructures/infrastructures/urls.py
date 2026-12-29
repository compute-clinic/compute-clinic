from rest_framework.routers import DefaultRouter
from django.urls import path
from .views import ArborescenceView, TypeBatimentViewSet, TypeSalleViewSet, BatimentViewSet, EtageViewSet, SalleViewSet, LitViewSet

router = DefaultRouter()
router.register(r'types-batiment', TypeBatimentViewSet)
router.register(r'types-salle', TypeSalleViewSet)
router.register(r'batiments', BatimentViewSet)
router.register(r'etages', EtageViewSet)
router.register(r'salles', SalleViewSet)
router.register(r'lits', LitViewSet)

urlpatterns = [
    path('arborescence/', ArborescenceView.as_view(), name='arborescence'),
] + router.urls
