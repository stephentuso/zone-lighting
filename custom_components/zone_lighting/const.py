"""Constants for Zone Lighting."""

from __future__ import annotations

from typing import Any, TypedDict

import homeassistant.helpers.config_validation as cv
import homeassistant.helpers.selector as select
import voluptuous as vol

NAME = "Zone Lighting"
DOMAIN = "zone_lighting"
DEVICE_VERSION = "v1"

DOCS = {}

CONF_NAME, DEFAULT_NAME = "name", "default"
DOCS[CONF_NAME] = "Display name for this zone"

CONF_LIGHTS, DEFAULT_LIGHTS = "lights", []
DOCS[CONF_LIGHTS] = "Light entity ids this zone will control"

CONF_SCENES, DEFAULT_SCENES = "scenes", [""]
DOCS[CONF_SCENES] = "Simple scenes for this zone, state will be saved in HA scenes"

CONF_SCENES_EVENT, DEFAULT_SCENES_EVENT = "event_scenes", [""]
DOCS[CONF_SCENES_EVENT] = "Scenes that will be handled by automations"

CONF_CONTROLLERS, DEFAULT_CONTROLLERS = "controllers", [""]
DOCS[CONF_CONTROLLERS] = "Controllers for this zone"

CONF_TURN_OFF_GRACE_PERIOD, DEFAULT_TURN_OFF_GRACE_PERIOD = "turn_off_grace_period", 0
DOCS[CONF_TURN_OFF_GRACE_PERIOD] = (
    "Seconds to wait after the zone is turned off before a light turning on can "
    "select Manual. Increase this if the zone briefly turns back on because its "
    "lights report being on while they turn off."
)


class OptionParams(TypedDict):
    name: str
    default: Any
    validator: Any
    ui: Any
    required: bool
    schema_key: Any


def opt(name, default, validator, ui=None, required=False):
    ui = validator if ui is None else ui
    return OptionParams(
        name=name,
        default=default,
        validator=validator,
        ui=ui,
        required=required,
        schema_key=vol.Required(name, default=default)
        if required
        else vol.Optional(name, default=default),
    )


def name_list_selector() -> select.ObjectSelector:
    """
    Get a selector for a list of names that can be reordered with drag and drop.

    Text selectors can't be reordered. The value of this selector is a list of
    objects, the options flow converts it from and to the list of names we store.
    """
    return select.ObjectSelector(
        select.ObjectSelectorConfig(
            multiple=True,
            label_field=CONF_NAME,
            fields={
                CONF_NAME: {
                    "label": "Name",
                    "required": True,
                    "selector": {"text": {}},
                }
            },
        )
    )


OPTIONS_LIST = [
    opt(
        CONF_LIGHTS,
        DEFAULT_LIGHTS,
        cv.entity_ids,
        select.EntitySelector(
            select.EntitySelectorConfig(
                domain="light",
                multiple=True,
            )
        ),
        True,
    ),
    opt(
        CONF_SCENES,
        DEFAULT_SCENES,
        cv.ensure_list,
        name_list_selector(),
        True,
    ),
    opt(
        CONF_SCENES_EVENT,
        DEFAULT_SCENES_EVENT,
        cv.ensure_list,
        name_list_selector(),
        False,
    ),
    opt(
        CONF_CONTROLLERS,
        DEFAULT_CONTROLLERS,
        cv.ensure_list,
        name_list_selector(),
        True,
    ),
    opt(
        CONF_TURN_OFF_GRACE_PERIOD,
        DEFAULT_TURN_OFF_GRACE_PERIOD,
        vol.All(vol.Coerce(float), vol.Range(min=0)),
        select.NumberSelector(
            select.NumberSelectorConfig(
                min=0,
                max=60,
                step=1,
                unit_of_measurement="s",
                mode=select.NumberSelectorMode.BOX,
            )
        ),
        True,
    ),
]

ACTIVATION_SWITCH = "activation_switch"
UNDO_UPDATE_LISTENER = "undo_update_listener"
COORDINATOR = "coordinator"

SELECT_SCENE = "select_scene"
SELECT_CONTROLLER = "select_controller"

ATTR_PREVIOUS_STATE = "previous_state"
ATTR_ENTITIES = "entities"
ATTR_SCENE_BEFORE_MANUAL = "scene_before_manual"

MANUAL = "Manual"

ZONE_LIGHTING_EVENT = "zone_lighting_event"
CONF_EVENT_ACTION = "action"
CONF_EVENT_SCENE = "scene"
ACTION_ACTIVATE = "activate_scene"
ACTION_DEACTIVATE = "deactivate_scene"

SERVICE_ROLLBACK_SELECT = "rollback_select"

_DOMAIN_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): cv.string,
        **{entry["schema_key"]: entry["validator"] for entry in OPTIONS_LIST},
    },
)
