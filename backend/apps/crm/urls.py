from rest_framework.routers import DefaultRouter

from .views import ContactViewSet, InteractionViewSet, TaskViewSet

router = DefaultRouter()
router.register("contacts", ContactViewSet, basename="contact")
router.register("interactions", InteractionViewSet, basename="interaction")
router.register("tasks", TaskViewSet, basename="task")

urlpatterns = router.urls
