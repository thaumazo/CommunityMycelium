from apps.core.activation import is_bioregions_active


class BioregionFieldsMixin:
    bioregion_fields = ("bioregions",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_bioregions_active():
            for field in self.bioregion_fields:
                self.fields.pop(field, None)
