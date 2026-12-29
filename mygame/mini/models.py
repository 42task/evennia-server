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


class GlassesIdentity(models.Model):
    """Last glasses login for a player. Device hints never confer ownership."""

    player = models.OneToOneField(MiniPlayer, primary_key=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=8)
    # One shared headset may have several independent players. Neither value
    # is a raw hardware ID, a Rokid account ID or a reusable credential.
    navigator_hash = models.CharField(max_length=64, db_index=True)
    rokid_hash = models.CharField(max_length=64, blank=True)
