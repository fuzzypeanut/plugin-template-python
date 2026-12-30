"""This plugin's identity. These values must match plugin.json exactly: the Registry
binds routes, permissions and delegations to them."""

# Plugin ID: the publisher namespace plus the plugin slug.
PLUGIN = "{{ cookiecutter.plugin_id }}"
# The one route registration in plugin.json (`registrations.routes[].id`).
ROUTE = "api"
{%- if cookiecutter.example == "provides-service" %}
# The route on which other applications reach this plugin (`capabilities.provided[].route` in plugin.json).
RECEIVER_ROUTE = "mail-receiver"
{%- endif %}
# The permission that route requires (`registrations.routes[].permission`).
PERMISSION = "{{ cookiecutter.plugin_id }}.use"
# Every request path this plugin serves starts with this prefix.
PREFIX = "/api/v1/plugins/{{ cookiecutter.plugin_id }}"
