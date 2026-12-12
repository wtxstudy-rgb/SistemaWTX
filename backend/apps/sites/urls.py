from django.urls import path

from . import views

urlpatterns = [
    path("site/", views.SiteView.as_view(), name="site"),
    path("site/subdomain/", views.SubdomainCheckView.as_view(), name="site-subdomain"),
    path("site/preview/", views.PreviewView.as_view(), name="site-preview"),
    path("site/generate/", views.GenerateView.as_view(), name="site-generate"),
    path("site/from-chat/", views.FromChatView.as_view(), name="site-from-chat"),
    path("site/publish/", views.PublishView.as_view(), name="site-publish"),
    path("site/unpublish/", views.UnpublishView.as_view(), name="site-unpublish"),
]
