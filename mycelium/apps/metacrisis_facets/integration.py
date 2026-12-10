from apps.core.activation import is_metacrisis_facets_active


class MetacrisisFacetFieldsMixin:
    facet_fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_metacrisis_facets_active():
            for field in self.facet_fields:
                self.fields.pop(field, None)
