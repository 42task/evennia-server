"""
This reroutes from an URL to a python view-function/class.

The main web/urls.py includes these routes for all urls starting with `webclient/`
(the `webclient/` part should not be included again here).

"""

from django.http import HttpResponse
from django.urls import path

from evennia.web.webclient.urls import urlpatterns as evennia_webclient_urlpatterns

def browser_session(request):
    """Run the existing session middleware on the private WebSocket hop."""
    return HttpResponse(status=204)


# add patterns here
urlpatterns = [
    path("session/", browser_session),
    path("session/", browser_session),
]

# read by Django
urlpatterns = urlpatterns + evennia_webclient_urlpatterns
