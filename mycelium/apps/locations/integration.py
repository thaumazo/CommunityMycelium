from apps.core.activation import is_locations_active


class LocationFieldsMixin:
    locations_field = "locations"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_locations_active():
            self.fields.pop("primary_location", None)
            self.fields.pop(self.locations_field, None)
