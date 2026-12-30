# Home Assistant Zone Lighting

Enables easier management of scenes and controls for groups of lights.

A zone combines a group of lights into one light entity with a list of scenes. Turning the zone on activates its selected scene, and turning it off turns off all of its lights.

## Installation

Requires Home Assistant 2025.7 or newer.

**HACS:** Add `https://github.com/stephentuso/zone-lighting` as a custom repository with the type "Integration", download Zone Lighting, then restart Home Assistant.

**Manual:** Extract `zone_lighting.zip` from the [latest release](https://github.com/stephentuso/zone-lighting/releases/latest) into `config/custom_components/zone_lighting`, then restart Home Assistant.

## Setup

1. Go to **Settings > Devices & services > Add integration**, choose **Zone Lighting** and name the zone.
2. Open the zone's options (the gear icon) to configure it:

| Option | Description |
| --- | --- |
| `lights` | Lights in the zone |
| `scenes` | Scenes that save and restore the state of the lights |
| `event_scenes` | Scenes that are handled by your own automations |
| `controllers` | Names for the controller dropdown, for use in your automations |
| `turn_off_grace_period` | Seconds to wait after the zone is turned off before a light turning on can select [Manual](#scenes). Defaults to 0. Increase this if the zone briefly turns back on because its lights report being on while they turn off. |

Drag scenes and controllers to change the order they are listed in.

Zones can also be set up in `configuration.yaml`, using the same option names. These zones can't be edited in the UI, restart Home Assistant to apply changes.

```yaml
zone_lighting:
  - name: Den
    lights:
      - light.den_ceiling
      - light.den_lamp
    scenes:
      - Bright
      - Dim
    event_scenes:
      - Party
    controllers:
      - Remote
```

## Entities

| Entity | Description |
| --- | --- |
| Zone light | Turns the zone on and off. Scenes and controllers can also be selected as effects. |
| Scene select | The active scene. If the zone is off, the scene is activated when it is next turned on. |
| Controller select | The active controller. Zone Lighting only stores the selection. |
| Save scene button | Saves the current state of the lights to the active scene |
| Scenes | One entity for each of the `scenes`, hidden by default |

## Scenes

A new zone has no scene selected, so select one before turning it on.

**Saved scenes** (`scenes`) have no effect until you save them:

1. Select the scene and turn on the zone.
2. Adjust the individual lights.
3. Press the save scene button.

**Event scenes** (`event_scenes`) don't change the lights when activated. Instead, the zone's device has "activated" and "deactivated" triggers for each one that you can use in automations.

**Manual** is always available. While it's selected, the zone works like a normal light group, so you can set the brightness and color of all the lights together.

If the zone is off and one of its lights is turned on some other way, the zone switches to Manual and shows as on. The scene that was selected before is restored when the lights are turned off. If you select Manual yourself, it stays selected.

## Actions

`zone_lighting.rollback_select` changes a scene or controller select back to its previous value:

```yaml
action: zone_lighting.rollback_select
target:
  entity_id: select.den_zone_lighting_den_scene
```
