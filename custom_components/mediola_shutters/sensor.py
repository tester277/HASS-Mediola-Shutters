"""Sensor platform for Mediola Shutters integration."""
import logging
from typing import Optional

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEVICE_TYPE_RT, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Mediola sensor entities from a config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    known_sids: set = set()

    @callback
    def _async_add_new_shutters() -> None:
        """Add entities for shutters that are new on the gateway."""
        new_entities = []
        for shutter in coordinator.data or []:
            sid = shutter.get("sid")
            if sid in known_sids:
                continue
            known_sids.add(sid)
            new_entities.append(MediolaPositionSensor(coordinator, shutter, entry))
        if new_entities:
            async_add_entities(new_entities)

    _async_add_new_shutters()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_shutters))


class MediolaPositionSensor(CoordinatorEntity, SensorEntity):
    """Sensor showing the current position percentage of a Mediola shutter."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:window-shutter"

    def __init__(self, coordinator, shutter_data, entry):
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._shutter_data = shutter_data
        self._entry = entry

        self._sid = shutter_data.get("sid")
        self._adr = shutter_data.get("adr")
        self._device_type = shutter_data.get("type")

        self._attr_unique_id = f"{entry.entry_id}_position_{self._sid}"
        self._attr_name = "Position"

    @property
    def device_info(self):
        """Return device information about this shutter."""
        manufacturer = self.coordinator.api.get_manufacturer(self._device_type)
        model = f"{self._device_type} Shutter"

        # Look up the gateway device's registry ID for via_device_id
        device_registry = dr.async_get(self.hass)
        gateway_device = device_registry.async_get_device_by_identifier(
            (DOMAIN, self._entry.entry_id),
            self._entry.entry_id
        )
        gateway_id = gateway_device.id if gateway_device else None

        info = {
            "identifiers": {(DOMAIN, f"{self._entry.entry_id}_{self._sid}")},
            "name": f"Shutter {self._sid}",
            "manufacturer": manufacturer,
            "model": model,
        }
        if gateway_id:
            info["via_device_id"] = gateway_id

        return info

    @property
    def native_value(self) -> Optional[int]:
        """Return the current position percentage (0% = open, 100% = closed)."""
        # RT: pseudo position from coordinator memory (persisted)
        if self._device_type == DEVICE_TYPE_RT:
            return self.coordinator.rt_positions.get(self._sid)

        for shutter in self.coordinator.data:
            if shutter.get("sid") == self._sid:
                state = shutter.get("state", "")
                device_type = shutter.get("type")
                position = self.coordinator.api.parse_position(device_type, state)
                return position
        return None
