from django.db import models


class CapabilityState(models.Model):
    capability_id = models.CharField(max_length=100, unique=True)
    active = models.BooleanField(default=True)
