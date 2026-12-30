"""DataUpdateCoordinator for Zone Lighting."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_DEVICE_ID,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry, entity_registry
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
)
from homeassistant.util import slugify

from .const import (
    ACTION_ACTIVATE,
    ACTION_DEACTIVATE,
    CONF_EVENT_ACTION,
    CONF_EVENT_SCENE,
    CONF_LIGHTS,
    CONF_NAME,
    CONF_SCENES,
    CONF_SCENES_EVENT,
    DOMAIN,
    ZONE_LIGHTING_EVENT,
)
from .util import (
    MANUAL,
    ListType,
    async_get_scene_entity_id,
    get_conf_list,
    get_conf_list_plain,
)

_LOGGER = logging.getLogger(__name__)

MODEL_SCENE = "scene"
MODEL_CONTROLLER = "controller"
MODEL_STATE = "on_state"
MODEL_SCENE_STATES = "scene_states"


class ZoneLightingCoordinator(DataUpdateCoordinator):
    """Class to manage data"""

    config_entry: ConfigEntry
    zone_name: str

    _model: dict[str, Any]
    _device_id = None
    _light_entity_ids = None

    def __init__(
        self,
        hass: HomeAssistant,
        config_data: dict[str, Any],
    ) -> None:
        """Initialize."""
        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=DOMAIN,
            always_update=False,
        )
        self.config_data = config_data
        self.device_identifiers = {(DOMAIN, self.config_entry.entry_id)}
        self.zone_name = self.config_data[CONF_NAME]

        self._simple_scenes = get_conf_list_plain(self.config_data, CONF_SCENES)
        self._event_scenes = get_conf_list_plain(self.config_data, CONF_SCENES_EVENT)

        self._scene_restored = False
        # Set only while Manual is selected because a light was turned on directly
        self._scene_before_manual: dict[str, str | None] | None = None

        scenes = get_conf_list(self.config_data, ListType.SCENE)
        controllers = get_conf_list(self.config_data, ListType.CONTROLLER)
        self._model = {
            MODEL_STATE: False,
            MODEL_SCENE: dict(values=scenes, current=None, previous=None),
            MODEL_CONTROLLER: dict(values=controllers, current=None, previous=None),
            MODEL_SCENE_STATES: dict(),
        }

        self._save_current_scene_debouncer = Debouncer(
            hass,
            _LOGGER,
            cooldown=1,
            immediate=True,
            function=self._async_save_current_scene,
        )

    @property
    def light_entity_ids(self):
        if not self._light_entity_ids:
            registry = entity_registry.async_get(self.hass)
            self._light_entity_ids = entity_registry.async_validate_entity_ids(
                registry, self.config_data[CONF_LIGHTS]
            )
        return self._light_entity_ids

    @property
    def device_id(self):
        if not self._device_id:
            devices = device_registry.async_entries_for_config_entry(
                device_registry.async_get(self.hass), self.config_entry.entry_id
            )
            for device in devices:
                if self.device_identifiers & device.identifiers:
                    self._device_id = device.id
                    break
        return self._device_id

    def _async_data_changed(self):
        self.async_set_updated_data(self._model)

    async def _async_update_data(self):
        return self._model

    def _is_simple_scene(self, scene: str):
        if not scene or scene == MANUAL:
            return False

        return scene in self._simple_scenes

    @property
    def simple_scenes(self):
        return self._simple_scenes

    def _async_handle_scene_action(self, action: str, scene: str):
        if not scene or scene == MANUAL:
            return

        if scene in self._event_scenes:
            self._async_fire_scene_event(action, scene)
            return

        if action == ACTION_ACTIVATE:
            self.hass.add_job(self._async_restore_scene_state, scene)

    def _async_fire_scene_event(self, action: str, scene: str):
        if not self.device_id:
            return
        self.hass.bus.async_fire(
            ZONE_LIGHTING_EVENT,
            {
                CONF_DEVICE_ID: self.device_id,
                CONF_EVENT_ACTION: action,
                CONF_EVENT_SCENE: scene,
            },
        )

    def _get_saved_scene_id(self, scene):
        return f"zone_lighting_{slugify(self.zone_name)}_{slugify(scene)}"

    def async_save_current_scene(self):
        if not self._model[MODEL_STATE]:
            return
        self.hass.add_job(self._save_current_scene_debouncer.async_call)

    @callback
    def _async_save_current_scene(self):
        if not self._model[MODEL_STATE]:
            return

        scene = self._model[MODEL_SCENE]["current"]
        if self._is_simple_scene(scene):
            entity_states = dict()
            for entity_id in self.light_entity_ids:
                state = self.hass.states.get(entity_id)
                entity_states[entity_id] = {
                    "state": state.state,
                    **state.attributes,
                }
            self._model[MODEL_SCENE_STATES][scene] = entity_states
            self._async_data_changed()

            # self.hass.add_job(self._async_save_scene_state, scene)

    async def _async_save_scene_state(self, scene):
        if not self._model[MODEL_STATE]:
            return

        if not self._scene_restored:
            _LOGGER.debug("Not saving scene state, scene not restored yet")
            return

        _LOGGER.debug(f"Saving scene state: {scene}")
        data = {
            "scene_id": self._get_saved_scene_id(scene),
            "snapshot_entities": self.light_entity_ids,
        }
        (await self.hass.services.async_call("scene", "create", data),)

    async def _async_restore_scene_state(self, scene):
        _LOGGER.debug(f"Restoring scene state: {scene}")
        # target = dict(entity_id=f"scene.{self._get_saved_scene_id(scene)}")
        # await self.hass.services.async_call("scene", "turn_on", target=target)
        entity_id = async_get_scene_entity_id(
            self.hass, self.config_entry.entry_id, scene
        )
        _LOGGER.debug(entity_id)
        if not entity_id:
            _LOGGER.debug("Can't save, no entity id")
            return
        target = dict(entity_id=entity_id)
        await self.hass.services.async_call("scene", "turn_on", target=target)
        self._scene_restored = True

    def async_set_on_state(self, on: bool):
        self._model[MODEL_STATE] = on
        self._async_handle_scene_action(
            ACTION_ACTIVATE if on else ACTION_DEACTIVATE,
            self._model[MODEL_SCENE]["current"],
        )
        self._async_data_changed()

    @property
    def scene_before_manual(self) -> dict[str, str | None] | None:
        """The scene to go back to, if Manual was selected automatically."""
        return self._scene_before_manual

    def async_set_scene_before_manual(self, scene: dict[str, str | None]) -> None:
        """Set the scene to go back to, used to restore it after a restart."""
        scene_model = self._model[MODEL_SCENE]
        if (
            scene_model["current"] != MANUAL
            or scene["current"] not in scene_model["values"]
        ):
            return
        self._scene_before_manual = scene
        self._async_data_changed()

    def async_select_manual_automatically(self) -> None:
        """Select Manual because a light was turned on while the zone was off."""
        scene_model = self._model[MODEL_SCENE]
        if self._model[MODEL_STATE] or scene_model["current"] == MANUAL:
            return

        # Without a selected scene there is nothing to go back to, Manual is kept
        if scene_model["current"]:
            self._scene_before_manual = {
                "current": scene_model["current"],
                "previous": scene_model["previous"],
            }
        scene_model["previous"] = scene_model["current"]
        scene_model["current"] = MANUAL
        self._model[MODEL_STATE] = True
        self._async_data_changed()

    def async_restore_scene_before_manual(self, *, on: bool) -> None:
        """Go back to the scene that was replaced by Manual."""
        if self._scene_before_manual is None:
            return
        self._model[MODEL_SCENE].update(self._scene_before_manual)
        self._scene_before_manual = None
        self._model[MODEL_STATE] = on
        if on:
            self._async_handle_scene_action(
                ACTION_ACTIVATE, self._model[MODEL_SCENE]["current"]
            )
        self._async_data_changed()

    def async_scene_activated(self, scene: str) -> None:
        """Turn the zone on with a scene that is applied by its own entity."""
        scene_model = self._model[MODEL_SCENE]
        if scene != scene_model["current"]:
            self._save_current_scene_debouncer.async_cancel()
            if self._model[MODEL_STATE]:
                self._async_handle_scene_action(
                    ACTION_DEACTIVATE, scene_model["current"]
                )
            scene_model["previous"] = scene_model["current"]
            scene_model["current"] = scene
        self._scene_before_manual = None
        self._model[MODEL_STATE] = True
        self._async_data_changed()

    def async_set_current_list_val(self, type: str, value: str):
        list_model = self._model[type]
        if value not in list_model["values"]:
            return

        if type == MODEL_SCENE:
            # The scene was chosen, so keep it even if it's Manual
            self._scene_before_manual = None

        if value == list_model["current"]:
            return

        list_model["previous"] = list_model["current"]
        list_model["current"] = value

        if type == MODEL_SCENE and self._model[MODEL_STATE]:
            self._save_current_scene_debouncer.async_cancel()
            self._async_handle_scene_action(ACTION_DEACTIVATE, list_model["previous"])
            self._async_handle_scene_action(ACTION_ACTIVATE, list_model["current"])
        self._async_data_changed()

    def async_set_previous_list_val(self, type: str, value: str):
        list_model = self._model[type]
        if value not in list_model["values"]:
            return
        list_model["previous"] = value
        self._async_data_changed()

    def async_rollback_list_val(self, type: str):
        list_model = self._model[type]
        self.async_set_current_list_val(type, list_model["previous"])

    def get_scene_states(self, scene: str):
        if not self.data:
            return None
        if scene not in self.data[MODEL_SCENE_STATES]:
            return None
        return self.data[MODEL_SCENE_STATES][scene]

    def async_set_scene_states(self, scene: str, states: dict[str, any]):
        self._model[MODEL_SCENE_STATES][scene] = states
        self._async_data_changed()
        if self._model[MODEL_STATE] and self._model[MODEL_SCENE]["current"] == scene:
            self.hass.add_job(self._async_restore_scene_state, scene)

    async def async_shutdown(self) -> None:
        """Cancel any scheduled call, and ignore new runs."""
        await super().async_shutdown()
        self._save_current_scene_debouncer.async_shutdown()
