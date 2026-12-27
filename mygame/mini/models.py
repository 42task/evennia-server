"""A private, one-to-one link to a verified platform identity."""

from django.conf import settings
from django.db import models


class MiniPlayer(models.Model):
    subject = models.CharField(max_length=64, primary_key=True)
    # Reserve the subject first. If a moderator later deletes the account,
    # keep the reservation so the next request cannot silently recreate it.
    account = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
