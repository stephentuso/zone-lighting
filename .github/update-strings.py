"""Update strings.json and en.json from const.py."""

import json
import sys
from pathlib import Path

import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.selector import ObjectSelector

sys.path.append(str(Path(__file__).parent.parent))

from custom_components.zone_lighting import const

folder = Path("custom_components") / "zone_lighting"
strings_fname = folder / "strings.json"
en_fname = folder / "translations" / "en.json"
with strings_fname.open() as f:
    strings = json.load(f)

# Set "options"
data = {}
data_description = {}
for k, typ, ui in map(
    lambda entry: (entry["name"], entry["validator"], entry["ui"]), const.OPTIONS_LIST
):
    desc = const.DOCS[k]
    # HA doesn't show descriptions for object selectors, so keep them in the label
    has_description = typ != bool and typ != cv.entity_ids
    if len(desc) > 40 and has_description and not isinstance(ui, ObjectSelector):
        data[k] = k
        data_description[k] = desc
    else:
        data[k] = f"{k}: {desc}"
strings["options"]["step"]["init"]["data"] = data
strings["options"]["step"]["init"]["data_description"] = data_description

# Set "services"
# services_filename = Path("custom_components") / "zone_lighting" / "services.yaml"
# with open(services_filename) as f:
#     services = yaml.safe_load(f)
# services_json = {}
# for service_name, dct in services.items():
#     services_json[service_name] = {
#         "name": service_name,
#         "description": dct["description"],
#         "fields": {},
#     }
#     for field_name, field in dct["fields"].items():
#         services_json[service_name]["fields"][field_name] = {
#             "description": field["description"],
#             "name": field_name,
#         }
# strings["services"] = services_json

# Write changes to strings.json
with strings_fname.open("w") as f:
    json.dump(strings, f, indent=2, ensure_ascii=False)
    f.write("\n")

# Sync changes from strings.json to en.json
with en_fname.open() as f:
    en = json.load(f)

en["config"]["step"]["user"] = strings["config"]["step"]["user"]
en["options"]["step"]["init"]["data"] = data
en["options"]["step"]["init"]["data_description"] = data_description
# en["services"] = services_json

with en_fname.open("w") as f:
    json.dump(en, f, indent=2, ensure_ascii=False)
    f.write("\n")
