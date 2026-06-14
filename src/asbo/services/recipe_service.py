"""Recipe business-logic service surface.

Recipe read/update logic is implemented in :mod:`asbo.features.recipe_detail`
and re-exported here unchanged. Recipe-cost calculation logic that currently
lives inline in the recipe/cost pages is left in place to avoid behavior
changes and can be migrated here incrementally.
"""
from asbo.features.recipe_detail import (  # noqa: F401
    add_recipe_ingredient,
    delete_recipe_ingredient,
    load_ingredient_master,
    load_recipe,
    load_recipe_ingredients,
    update_recipe,
    update_recipe_ingredient,
)
