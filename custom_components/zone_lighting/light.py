"""Light platform for Zone Lighting"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components import light
from homeassistant.components.group.light import LightGroup
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_FLASH,
    ATTR_HS_COLOR,
    ATTR_RGB_COLOR,
    ATTR_RGBW_COLOR,
    ATTR_RGBWW_COLOR,
    ATTR_TRANSITION,
    ATTR_WHITE,
    ATTR_XY_COLOR,
    ColorMode,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_TURN_OFF_GRACE_PERIOD,
    MANUAL,
)
from .coordinator import (
    MODEL_CONTROLLER,
    MODEL_SCENE,
    MODEL_STATE,
    ZoneLightingCoordinator,
)
from .entity import ZoneLightingEntity
from .util import (
    get_coordinator,
    initialize_with_config,
)

if TYPE_CHECKING:
    from datetime import datetime

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    config_data = await initialize_with_config(hass, config_entry)
    coordinator = get_coordinator(hass, config_entry)

    async_add_entities(
        [
            LightZone(
                coordinator,
                config_entry.entry_id,
            )
        ],
        update_before_add=True,
    )


FORWARDED_ATTRIBUTES = frozenset(
    {
        ATTR_BRIGHTNESS,
        ATTR_COLOR_TEMP_KELVIN,
        ATTR_FLASH,
        ATTR_HS_COLOR,
        ATTR_RGB_COLOR,
        ATTR_RGBW_COLOR,
        ATTR_RGBWW_COLOR,
        ATTR_TRANSITION,
        ATTR_WHITE,
        ATTR_XY_COLOR,
    }
)

SCENE_PREFIX = "Scene"
CONTROL_PREFIX = "Control"
SELECTED_SUFFIX = " ✅"


def add_prefix(prefix: str):
    return lambda val: f"{prefix}: {val}"


def show_selected(current_val: str):
    return lambda val: f"{val}{SELECTED_SUFFIX}" if val == current_val else val


class LightZone(ZoneLightingEntity, LightGroup, RestoreEntity):
    """Representation of a light zone"""

    coordinator: ZoneLightingCoordinator

    _cancel_grace_period: CALLBACK_TYPE | None = None

    def __init__(
        self,
        coordinator: ZoneLightingCoordinator,
        unique_id: str,
    ) -> None:
        ZoneLightingEntity.__init__(self, coordinator)
        LightGroup.__init__(
            self, unique_id, coordinator.zone_name, coordinator.light_entity_ids, None
        )
        self._turned_on_in_grace_period: set[str] = set()

    @property
    def is_manual(self):
        if not self.coordinator.data:
            return False
        return self.coordinator.data[MODEL_SCENE]["current"] == MANUAL

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, self._entity_ids, self._async_member_changed
            )
        )
        self.async_on_remove(self._async_stop_grace_period)
        await super().async_added_to_hass()

        last_state = await self.async_get_last_state()
        _LOGGER.debug("%s: last state is %s", self.name, last_state)
        if last_state is not None and last_state.state == STATE_ON:
            self.coordinator.async_set_on_state(True)

    @callback
    def _async_member_changed(self, event: Event[EventStateChangedData]) -> None:
        """Select Manual if a light is turned on while the zone is off."""
        old_state = event.data["old_state"]
        new_state = event.data["new_state"]
        # Lights that become available again weren't necessarily just turned on
        if (
            not self.hass.is_running
            or old_state is None
            or old_state.state != STATE_OFF
            or new_state is None
            or new_state.state != STATE_ON
        ):
            return

        if self._cancel_grace_period:
            self._turned_on_in_grace_period.add(new_state.entity_id)
            return

        self.coordinator.async_select_manual_automatically()

    @callback
    def _async_start_grace_period(self) -> None:
        """
        Wait for the lights to turn off before checking if one is turned on.

        Some lights briefly report being on again while they turn off.
        """
        self._async_stop_grace_period()
        grace_period = self.coordinator.config_data[CONF_TURN_OFF_GRACE_PERIOD]
        if grace_period > 0:
            self._cancel_grace_period = async_call_later(
                self.hass, grace_period, self._async_grace_period_ended
            )

    @callback
    def _async_stop_grace_period(self) -> None:
        if self._cancel_grace_period:
            self._cancel_grace_period()
            self._cancel_grace_period = None
        self._turned_on_in_grace_period.clear()

    @callback
    def _async_grace_period_ended(self, _now: datetime) -> None:
        """Handle lights that were turned on just after the zone was turned off."""
        self._cancel_grace_period = None
        still_on = any(
            self.hass.states.is_state(entity_id, STATE_ON)
            for entity_id in self._turned_on_in_grace_period
        )
        self._turned_on_in_grace_period.clear()
        if still_on:
            self.coordinator.async_select_manual_automatically()

    @property
    def _all_members_off(self) -> bool:
        """Whether every light is known to be off, and not just unavailable."""
        return all(
            self.hass.states.is_state(entity_id, STATE_OFF)
            for entity_id in self._entity_ids
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        effect = None
        effect_type = None
        if ATTR_EFFECT in kwargs:
            pattern = r"^(.*?): "
            type_match = re.match(pattern, kwargs[ATTR_EFFECT])
            if type_match:
                effect = re.sub(pattern, "", kwargs[ATTR_EFFECT])
                effect = effect.removesuffix(SELECTED_SUFFIX)
                if type_match.group(1) == SCENE_PREFIX:
                    effect_type = MODEL_SCENE
                elif type_match.group(1) == CONTROL_PREFIX:
                    effect_type = MODEL_CONTROLLER

        if effect_type and effect:
            self.coordinator.async_set_current_list_val(effect_type, effect)

        if (
            self.coordinator.scene_before_manual
            and not self.coordinator.data[MODEL_STATE]
        ):
            # An unavailable light kept the scene from being restored earlier
            self.coordinator.async_restore_scene_before_manual(on=True)
            return

        self.coordinator.async_set_on_state(True)

        if self.is_manual or (effect_type == SCENE_PREFIX and effect == MANUAL):
            await self.async_proxy_turn_on(**kwargs)
            return

    async def async_proxy_turn_on(self, **kwargs: Any) -> None:
        """Forward the turn_on command to all lights in the light group if all off, or only currently the currently on lights."""
        data = {
            key: value for key, value in kwargs.items() if key in FORWARDED_ATTRIBUTES
        }
        if self.state == STATE_ON:
            on_ids = [
                entity_id
                for entity_id in self._entity_ids
                if (state := self.hass.states.get(entity_id)) is not None
                and state.state == STATE_ON
            ]
            data[ATTR_ENTITY_ID] = on_ids
        else:
            data[ATTR_ENTITY_ID] = self._entity_ids

        _LOGGER.debug("Forwarded turn_on command: %s", data)

        await self.hass.services.async_call(
            light.DOMAIN,
            SERVICE_TURN_ON,
            data,
            blocking=True,
            context=self._context,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._async_start_grace_period()
        if self.coordinator.scene_before_manual:
            self.coordinator.async_restore_scene_before_manual(on=False)
        else:
            self.coordinator.async_set_on_state(False)
        await LightGroup.async_turn_off(self, **kwargs)
        # if self.is_manual:
        # return

        # self.async_update_group_state()
        # self.async_schedule_update_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self.async_update_group_state()
        self.schedule_update_ha_state()

    @callback
    def async_update_group_state(self) -> None:
        LightGroup.async_update_group_state(self)
        self._attr_supported_features |= LightEntityFeature.EFFECT

        if not self.coordinator.data:
            return

        scene_model = self.coordinator.data[MODEL_SCENE]
        scenes = list(
            map(
                add_prefix(SCENE_PREFIX),
                map(show_selected(scene_model["current"]), scene_model["values"]),
            )
        )

        controller_model = self.coordinator.data[MODEL_CONTROLLER]
        controllers = list(
            map(
                add_prefix(CONTROL_PREFIX),
                map(
                    show_selected(controller_model["current"]),
                    controller_model["values"],
                ),
            )
        )

        self._attr_effect_list = scenes + controllers
        self._attr_effect = None

        if self.is_manual:
            if self.coordinator.data[MODEL_STATE] != self._attr_is_on:
                self.coordinator.async_set_on_state(self._attr_is_on)
            if self.coordinator.scene_before_manual and self._all_members_off:
                self.coordinator.async_restore_scene_before_manual(on=False)
            return

        self._attr_is_on = self.coordinator.data[MODEL_STATE]
        # Replace both values set by the group, HA rejects a mode that isn't supported
        self._attr_supported_color_modes = {ColorMode.ONOFF}
        self._attr_color_mode = ColorMode.ONOFF
