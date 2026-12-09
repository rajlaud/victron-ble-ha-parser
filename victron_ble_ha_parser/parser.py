"""Data class for Victron BLE suitable for Home Assistant integration."""

import logging

from enum import Enum
from struct import error as struct_error

from bluetooth_sensor_state_data import BluetoothData

from home_assistant_bluetooth import BluetoothServiceInfo

from victron_ble.devices import (
    AcCharger,
    AcChargerData,
    BatteryMonitor,
    BatteryMonitorData,
    BatterySense,
    BatterySenseData,
    DcDcConverter,
    DcDcConverterData,
    DcEnergyMeter,
    DcEnergyMeterData,
    Inverter,
    InverterData,
    LynxSmartBMS,
    LynxSmartBMSData,
    MultiRS,
    MultiRSData,
    OrionXS,
    OrionXSData,
    SolarCharger,
    SolarChargerData,
    SolarSense,
    SolarSenseData,
    SmartBatteryProtect,
    SmartBatteryProtectData,
    SmartLithium,
    SmartLithiumData,
    VEBus,
    VEBusData,
    detect_device_type,
)

from .custom_state_data import Keys, SensorDeviceClass, Units

_LOGGER = logging.getLogger(__name__)

VICTRON_IDENTIFIER = 0x02E1


class VictronBluetoothDeviceData(BluetoothData):
    """Class to hold Victron BLE device data."""

    def __init__(self, advertisement_key: str | None = None) -> None:
        """Initialize the Victron Bluetooth device data with an encryption key."""
        super().__init__()
        self._advertisement_key: str | None = advertisement_key

    def validate_advertisement_key(self, data: bytes) -> bool:
        """Validate the advertisement key."""
        if not self._advertisement_key:
            _LOGGER.debug("Advertisement key not set")
            return False

        try:
            parser = detect_device_type(data)
        except (struct_error, IndexError):
            _LOGGER.error("Unable to detect device type from malformed data")
            return False
        if parser is None:
            _LOGGER.error("Unable to detect device type")
            return False

        try:
            parsed_data = parser(self._advertisement_key).parse_container(data)
        except (struct_error, IndexError):
            _LOGGER.error("Unable to parse container from malformed data")
            return False
        if parsed_data is None:
            _LOGGER.error("Unable to parse data")
            return False

        encrypted_data = parsed_data.encrypted_data
        if not encrypted_data:
            _LOGGER.error("No encrypted data in advertisement")
            return False

        try:
            key_first_byte = bytes.fromhex(self._advertisement_key)[0]
        except (ValueError, IndexError):
            _LOGGER.error("Invalid advertisement key")
            return False

        if issubclass(parser, SolarSense):
            # SolarSense advertisements are not encrypted, so there is no
            # key check byte to compare against.
            return True

        if encrypted_data[0] != key_first_byte:
            # only possible check is whether the first byte matches
            _LOGGER.error("Advertisement key does not match")
            return False

        return True

    def _start_update(self, data: BluetoothServiceInfo) -> None:
        # Clear per-update state to prevent stale data from a previous
        # successful parse leaking into the current SensorUpdate when
        # this update returns early (e.g. unsupported device, bad key).
        self._sensor_values_updates.clear()
        self._sensor_descriptions_updates.clear()
        self._binary_sensor_values_updates.clear()
        self._binary_sensor_descriptions_updates.clear()

        try:
            raw_data = data.manufacturer_data[VICTRON_IDENTIFIER]
        except (KeyError, IndexError):
            # not a Victron device
            return

        if not raw_data.startswith(b"\x10"):
            # not an instant-update advertisement
            return

        try:
            parser = detect_device_type(raw_data)
        except struct_error:
            parser = None

        if parser is None:
            _LOGGER.debug("Ignoring unsupported advertisement %s", raw_data.hex())
            return
        if not issubclass(
            parser,
            (
                AcCharger,
                BatteryMonitor,
                BatterySense,
                DcDcConverter,
                DcEnergyMeter,
                Inverter,
                LynxSmartBMS,
                MultiRS,
                OrionXS,
                SmartBatteryProtect,
                SmartLithium,
                SolarCharger,
                SolarSense,
                VEBus,
            ),
        ):
            _LOGGER.debug("Unsupported device type")
            return
        self.set_device_manufacturer(data.manufacturer or "Victron")
        self.set_device_name(data.name)
        self.set_device_type(parser.__name__)
        if not self.validate_advertisement_key(raw_data):
            return
        assert self._advertisement_key is not None

        try:
            parsed_data = parser(self._advertisement_key).parse(raw_data)
        except ValueError:
            parsed_data = None
        if parsed_data is None:
            _LOGGER.debug("Unable to parse data")
            return
        if isinstance(parsed_data, AcChargerData):
            self._update_ac_charger(parsed_data)
        elif isinstance(parsed_data, BatteryMonitorData):
            self._update_battery_monitor(parsed_data)
        elif isinstance(parsed_data, BatterySenseData):
            self._update_battery_sense(parsed_data)
        elif isinstance(parsed_data, DcDcConverterData):
            self._update_dc_dc_converter(parsed_data)
        elif isinstance(parsed_data, DcEnergyMeterData):
            self._update_dc_energy_meter(parsed_data)
        elif isinstance(parsed_data, InverterData):
            self._update_inverter(parsed_data)
        elif isinstance(parsed_data, LynxSmartBMSData):
            self._update_lynx_smart_bms(parsed_data)
        elif isinstance(parsed_data, MultiRSData):
            self._update_multi_rs(parsed_data)
        elif isinstance(parsed_data, OrionXSData):
            self._update_orion_xs(parsed_data)
        elif isinstance(parsed_data, SolarChargerData):
            self._update_solar_charger(parsed_data)
        elif isinstance(parsed_data, SolarSenseData):
            self._update_solar_sense(parsed_data)
        elif isinstance(parsed_data, SmartBatteryProtectData):
            self._update_smart_battery_protect(parsed_data)
        elif isinstance(parsed_data, SmartLithiumData):
            self._update_smart_lithium(parsed_data)
        elif isinstance(parsed_data, VEBusData):
            self._update_vebus(parsed_data)

    def _update_ac_charger(self, data: AcChargerData) -> None:
        self.update_sensor(
            Keys.CHARGE_STATE,
            None,
            _enum_to_lowercase(data.get_charge_state()),
        )
        self.update_sensor(
            Keys.CHARGER_ERROR,
            None,
            _enum_to_lowercase(data.get_charger_error()),
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE_1,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage1(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_CURRENT_1,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_output_current1(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE_2,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage2(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_CURRENT_2,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_output_current2(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE_3,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage3(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_CURRENT_3,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_output_current3(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_ac_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )

    def _update_battery_monitor(self, data: BatteryMonitorData) -> None:
        self.update_sensor(
            Keys.REMAINING_MINUTES,
            Units.TIME_MINUTES,  # type: ignore [arg-type]
            data.get_remaining_mins(),
            SensorDeviceClass.DURATION,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.STATE_OF_CHARGE,
            Units.PERCENTAGE,  # type: ignore [arg-type]
            data.get_soc(),
            SensorDeviceClass.BATTERY,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.CONSUMED_AMPERE_HOURS,
            Units.ELECTRIC_CURRENT_FLOW_AMPERE_HOUR,  # type: ignore [arg-type]
            data.get_consumed_ah(),
            SensorDeviceClass.CURRENT_FLOW,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.ALARM,
            None,
            _enum_to_lowercase(data.get_alarm()),
        )
        self.update_sensor(
            Keys.AUX_MODE,
            None,
            _enum_to_lowercase(data.get_aux_mode()),
        )
        self.update_sensor(
            Keys.TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.STARTER_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_starter_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.MIDPOINT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_midpoint_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )

    def _update_battery_sense(self, data: BatterySenseData) -> None:
        self.update_sensor(
            Keys.VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )

    def _update_dc_dc_converter(self, data: DcDcConverterData) -> None:
        self.update_sensor(
            Keys.CHARGE_STATE,
            None,
            _enum_to_lowercase(data.get_charge_state()),
        )
        self.update_sensor(
            Keys.CHARGER_ERROR,
            None,
            _enum_to_lowercase(data.get_charger_error()),
        )
        self.update_sensor(
            Keys.INPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_input_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OFF_REASON,
            None,
            _enum_to_lowercase(data.get_off_reason()),
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )

    def _update_dc_energy_meter(self, data: DcEnergyMeterData) -> None:
        self.update_sensor(
            Keys.METER_TYPE,
            None,
            _enum_to_lowercase(data.get_meter_type()),
        )
        self.update_sensor(
            Keys.CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.ALARM,
            None,
            _enum_to_lowercase(data.get_alarm()),
        )
        self.update_sensor(
            Keys.TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AUX_MODE,
            None,
            _enum_to_lowercase(data.get_aux_mode()),
        )
        self.update_sensor(
            Keys.TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.STARTER_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_starter_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )

    def _update_smart_battery_protect(self, data: SmartBatteryProtectData) -> None:
        self.update_sensor(
            Keys.DEVICE_STATE,
            None,
            _enum_to_lowercase(data.get_device_state()),
        )
        self.update_sensor(
            Keys.OUTPUT_STATE,
            None,
            _enum_to_lowercase(data.get_output_state()),
        )
        self.update_sensor(
            Keys.ERROR_CODE,
            None,
            _enum_to_lowercase(data.get_error_code()),
        )
        self.update_sensor(
            Keys.ALARM,
            None,
            _enum_to_lowercase(data.get_alarm_reason()),
        )
        self.update_sensor(
            Keys.WARNING,
            None,
            _enum_to_lowercase(data.get_warning_reason()),
        )
        self.update_sensor(
            Keys.OFF_REASON,
            None,
            _enum_to_lowercase(data.get_off_reason()),
        )
        self.update_sensor(
            Keys.INPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_input_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )

    def _update_inverter(self, data: InverterData) -> None:
        self.update_sensor(
            Keys.DEVICE_STATE,
            None,
            _enum_to_lowercase(data.get_device_state()),
        )
        self.update_sensor(
            Keys.ALARM,
            None,
            _enum_to_lowercase(data.get_alarm()),
        )
        self.update_sensor(
            Keys.BATTERY_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_battery_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_ac_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_ac_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_APPARENT_POWER,
            Units.POWER_VOLT_AMPERE,  # type: ignore [arg-type]
            data.get_ac_apparent_power(),
            SensorDeviceClass.APPARENT_POWER,  # type: ignore [arg-type]
        )

    def _update_lynx_smart_bms(self, data: LynxSmartBMSData) -> None:
        self.update_sensor(
            Keys.REMAINING_MINUTES,
            Units.TIME_MINUTES,  # type: ignore [arg-type]
            data.get_remaining_mins(),
            SensorDeviceClass.DURATION,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.STATE_OF_CHARGE,
            Units.PERCENTAGE,  # type: ignore [arg-type]
            data.get_soc(),
            SensorDeviceClass.BATTERY,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.CONSUMED_AMPERE_HOURS,
            Units.ELECTRIC_CURRENT_FLOW_AMPERE_HOUR,  # type: ignore [arg-type]
            data.get_consumed_ah(),
            SensorDeviceClass.CURRENT_FLOW,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_battery_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )

    def _update_multi_rs(self, data: MultiRSData) -> None:
        self.update_sensor(
            Keys.DEVICE_STATE,
            None,
            _enum_to_lowercase(data.get_device_state()),
        )
        self.update_sensor(
            Keys.CHARGER_ERROR,
            None,
            _enum_to_lowercase(data.get_charger_error()),
        )
        self.update_sensor(
            Keys.BATTERY_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_battery_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_battery_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_IN_STATE,
            None,
            _enum_to_lowercase(data.get_active_ac_in()),
        )
        self.update_sensor(
            Keys.AC_IN_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_active_ac_in_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_OUT_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_active_ac_out_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.SOLAR_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_pv_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        # victron-ble reports the MultiRS yield in kWh, but Home Assistant
        # displays yield_today in Wh regardless of the unit set here
        yield_today = data.get_yield_today()
        self.update_sensor(
            Keys.YIELD_TODAY,
            Units.ENERGY_WATT_HOUR,  # type: ignore [arg-type]
            round(yield_today * 1000) if yield_today is not None else None,
            SensorDeviceClass.ENERGY,  # type: ignore [arg-type]
        )

    def _update_orion_xs(self, data: OrionXSData) -> None:
        self.update_sensor(
            Keys.CHARGE_STATE,
            None,
            _enum_to_lowercase(data.get_charge_state()),
        )
        self.update_sensor(
            Keys.CHARGER_ERROR,
            None,
            _enum_to_lowercase(data.get_charger_error()),
        )
        self.update_sensor(
            Keys.INPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_input_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.INPUT_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_input_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_output_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OUTPUT_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_output_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.OFF_REASON,
            None,
            _enum_to_lowercase(data.get_off_reason()),
        )

    def _update_smart_lithium(self, data: SmartLithiumData) -> None:
        self.update_sensor(
            Keys.BATTERY_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_battery_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_battery_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BALANCER_STATUS,
            None,
            _enum_to_lowercase(data.get_balancer_status()),
        )
        for i in range(8):
            self.update_sensor(
                getattr(Keys, f"CELL_{i+1}_VOLTAGE"),
                Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
                data.get_cell_voltages()[i],
                SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
            )

    def _update_solar_charger(self, data: SolarChargerData) -> None:
        self.update_sensor(
            Keys.CHARGE_STATE,
            None,
            _enum_to_lowercase(data.get_charge_state()),
        )
        self.update_sensor(
            Keys.CHARGER_ERROR,
            None,
            _enum_to_lowercase(data.get_charger_error()),
        )
        self.update_sensor(
            Keys.BATTERY_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_battery_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_battery_charging_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.YIELD_TODAY,
            Units.ENERGY_WATT_HOUR,  # type: ignore [arg-type]
            data.get_yield_today(),
            SensorDeviceClass.ENERGY,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.SOLAR_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_solar_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.EXTERNAL_DEVICE_LOAD,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_external_device_load(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )

    def _update_solar_sense(self, data: SolarSenseData) -> None:
        self.update_sensor(
            Keys.SOLAR_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_installation_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.YIELD_TODAY,
            Units.ENERGY_WATT_HOUR,  # type: ignore [arg-type]
            data.get_yield_today(),
            SensorDeviceClass.ENERGY,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.IRRADIANCE,
            Units.IRRADIATION_WATTS_PER_SQUARE_METER,  # type: ignore [arg-type]
            data.get_irradiance(),
            SensorDeviceClass.IRRADIANCE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.PANEL_TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_cell_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )

    def _update_vebus(self, data: VEBusData) -> None:
        self.update_sensor(
            Keys.DEVICE_STATE,
            None,
            _enum_to_lowercase(data.get_device_state()),
        )
        self.update_sensor(
            Keys.AC_IN_STATE,
            None,
            _enum_to_lowercase(data.get_ac_in_state()),
        )
        self.update_sensor(
            Keys.AC_IN_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_ac_in_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.AC_OUT_POWER,
            Units.POWER_WATT,  # type: ignore [arg-type]
            data.get_ac_out_power(),
            SensorDeviceClass.POWER,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_CURRENT,
            Units.ELECTRIC_CURRENT_AMPERE,  # type: ignore [arg-type]
            data.get_battery_current(),
            SensorDeviceClass.CURRENT,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_VOLTAGE,
            Units.ELECTRIC_POTENTIAL_VOLT,  # type: ignore [arg-type]
            data.get_battery_voltage(),
            SensorDeviceClass.VOLTAGE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.BATTERY_TEMPERATURE,
            Units.TEMP_CELSIUS,  # type: ignore [arg-type]
            data.get_battery_temperature(),
            SensorDeviceClass.TEMPERATURE,  # type: ignore [arg-type]
        )
        self.update_sensor(
            Keys.STATE_OF_CHARGE,
            Units.PERCENTAGE,  # type: ignore [arg-type]
            data.get_soc(),
            SensorDeviceClass.BATTERY,  # type: ignore [arg-type]
        )


def _enum_to_lowercase(enum_value: Enum | None) -> str | None:
    """Convert an enum value to a lowercase string."""
    if enum_value is None or enum_value == "unknown":
        return None
    # victron-ble returns synthetic members (e.g. OffReason.UNKNOWN_512) for
    # values it does not recognize; these are not valid enum sensor options.
    if enum_value.name not in type(enum_value).__members__:
        _LOGGER.debug("Unrecognized %r", enum_value)
        return None
    return enum_value.name.lower()
